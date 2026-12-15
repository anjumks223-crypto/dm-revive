import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dm_revive

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
ME = "Sample Owner"


def message(sender, days_ago, text="hi"):
    stamp = int((NOW - timedelta(days=days_ago)).timestamp() * 1000)
    return {"sender_name": sender, "timestamp_ms": stamp, "content": text}


def thread(other, messages, extra=()):
    people = [ME, other, *extra]
    return {"participants": [{"name": n} for n in people],
            "title": other, "messages": messages}


SAMPLE = {
    "owes_1": thread("Asha", [message(ME, 40), message("Asha", 30, "price?")]),
    "quiet_2": thread("Ben", [message("Ben", 50), message(ME, 45)]),
    "cold_3": thread("Cara", [message(ME, 60),
                              message("Cara", 59, "Liked a message")]),
    "fresh_4": thread("Dev", [message("Dev", 2)]),
    "group_5": thread("Eli", [message("Eli", 90)], extra=["Fay"]),
}


def make_zip(folder, threads):
    path = Path(folder) / "export.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for key, data in threads.items():
            archive.writestr(
                f"your_instagram_activity/messages/inbox/{key}/message_1.json",
                json.dumps(data))
    return path


class DmReviveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def rows(self, path):
        threads = dm_revive.load_threads([path])
        return dm_revive.analyse(
            threads, dm_revive.guess_owner(threads), 14, NOW)

    def test_statuses_and_order(self):
        rows = self.rows(make_zip(self.tmp, SAMPLE))
        self.assertEqual(
            [(r.name, r.status) for r in rows],
            [("Asha", "waiting_on_you"), ("Ben", "went_quiet"),
             ("Cara", "never_replied")])

    def test_folder_export_matches_zip(self):
        zipped = make_zip(self.tmp, SAMPLE)
        with zipfile.ZipFile(zipped) as archive:
            archive.extractall(self.tmp / "folder")
        self.assertEqual(self.rows(self.tmp / "folder"), self.rows(zipped))

    def test_overlapping_exports_are_not_double_counted(self):
        path = make_zip(self.tmp, SAMPLE)
        threads = dm_revive.load_threads([path, path])
        self.assertEqual(sum(len(t["messages"]) for t in threads), 8)

    def test_repairs_instagram_encoding(self):
        broken = "José 👍".encode("utf-8").decode("latin-1")
        self.assertEqual(dm_revive.fix_text(broken), "José 👍")
        self.assertEqual(dm_revive.fix_text("José 👍"), "José 👍")

    def test_formula_text_is_neutralised_in_csv(self):
        data = {"a": thread("=cmd", [message("=cmd", 30, "+1")]),
                "b": thread("Ben", [message("Ben", 30)])}
        rows = self.rows(make_zip(self.tmp, data))
        out = self.tmp / "out.csv"
        dm_revive.write_csv(rows, out, preview=True)
        with out.open(encoding="utf-8-sig", newline="") as handle:
            cells = [c for row in csv.reader(handle) for c in row]
        self.assertIn("'=cmd", cells)
        self.assertIn("'+1", cells)

    def test_html_export_gives_clear_error(self):
        path = self.tmp / "html.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("messages/inbox/a/message_1.html", "<p></p>")
        with self.assertRaisesRegex(dm_revive.ExportError, "choose JSON"):
            dm_revive.load_threads([path])

    def test_command_line(self):
        out = self.tmp / "out.csv"
        code = dm_revive.main(
            [str(make_zip(self.tmp, SAMPLE)), "--out", str(out)])
        self.assertEqual(code, 0)
        self.assertNotIn("price?", out.read_text(encoding="utf-8-sig"))

    def test_emoji_name_with_piped_windows_output(self):
        owner = "Owner \U0001F525"
        data = {key: thread(other, [message(owner, 40)])
                for key, other in (("a", "Asha"), ("b", "Ben"))}
        for item, other in zip(data.values(), ("Asha", "Ben")):
            item["participants"] = [{"name": owner}, {"name": other}]
        result = subprocess.run(
            [sys.executable, dm_revive.__file__,
             str(make_zip(self.tmp, data)), "--out", str(self.tmp / "o.csv")],
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_message_requests_are_opt_in(self):
        path = self.tmp / "requests.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for folder, other in (("inbox", "Asha"), ("message_requests", "Ben")):
                archive.writestr(
                    f"messages/{folder}/{other}/message_1.json",
                    json.dumps(thread(other, [message(other, 30)])))
        self.assertEqual(len(dm_revive.load_threads([path])), 1)
        self.assertEqual(len(dm_revive.load_threads([path], requests=True)), 2)

    def test_demo_runs_without_an_export(self):
        out = self.tmp / "demo.csv"
        self.assertEqual(dm_revive.main(["--demo", "--out", str(out)]), 0)
        self.assertEqual(len(out.read_text("utf-8-sig").splitlines()), 4)


if __name__ == "__main__":
    unittest.main()
