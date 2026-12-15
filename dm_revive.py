#!/usr/bin/env python3
"""Find Instagram conversations that went quiet, from your own data export.

Runs entirely on your computer. It makes no network requests.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

__version__ = "0.2.0"

THREAD_FILE = re.compile(r"(?:^|/)messages/inbox/([^/]+)/message_\d+\.json$")
# Chats from people you don't follow land in message_requests.
REQUEST_FILE = re.compile(
    r"(?:^|/)messages/(?:inbox|message_requests)/([^/]+)/message_\d+\.json$")
HTML_THREAD_FILE = re.compile(r"(?:^|/)messages/inbox/[^/]+/message_\d+\.html$")
# Instagram stores reactions as messages. A heart is not a reply.
REACTION = re.compile(r"^(Reacted .+ to your message|Liked a message)\s*$", re.DOTALL)

# Lower number = more urgent.
PRIORITY = {"waiting_on_you": 0, "went_quiet": 1, "never_replied": 2}
FIELDS = ["status", "name", "days_quiet", "their_messages", "your_messages",
          "last_message_date"]


class ExportError(Exception):
    """The export could not be read."""


@dataclass
class Row:
    status: str
    name: str
    days_quiet: int
    their_messages: int
    your_messages: int
    last_message_date: str
    last_message: str


def fix_text(text: str) -> str:
    """Repair Instagram's export encoding (UTF-8 bytes written as Latin-1)."""
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def iter_files(path: Path):
    """Yield (relative_name, read_bytes) for a folder or a .zip export."""
    if path.is_dir():
        for file in sorted(path.rglob("message_*")):
            yield file.resolve().as_posix(), file.read_bytes
    elif path.is_file() and zipfile.is_zipfile(path):
        # Read from the archive in memory; nothing is extracted to disk.
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                yield name, lambda name=name: archive.read(name)
    else:
        raise ExportError(f"Not a folder or zip file: {path}")


def load_threads(paths: list[Path], requests: bool = False) -> list[dict]:
    """Merge message files into one record per conversation."""
    threads: dict[str, dict] = {}
    saw_html = False
    wanted = REQUEST_FILE if requests else THREAD_FILE
    for path in paths:
        for name, read in iter_files(path):
            if HTML_THREAD_FILE.search(name):
                saw_html = True
            match = wanted.search(name)
            if not match:
                continue
            try:
                data = json.loads(read().decode("utf-8"))
                messages = data["messages"]
                people = [fix_text(p["name"]) for p in data["participants"]]
            except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
                print(f"Skipped unreadable file: {name}", file=sys.stderr)
                continue
            thread = threads.setdefault(
                match.group(1),
                {"title": fix_text(data.get("title", "")), "people": set(),
                 "messages": {}},
            )
            thread["people"].update(people)
            for message in messages:
                sender = message.get("sender_name")
                stamp = message.get("timestamp_ms")
                if sender is None or stamp is None:
                    continue
                text = fix_text(message.get("content", ""))
                # Keyed so overlapping exports don't count a message twice.
                thread["messages"][(stamp, sender, text)] = (
                    stamp, fix_text(sender), text)
    if not threads:
        if saw_html:
            raise ExportError(
                "This is an HTML export. Request your data again and choose JSON.")
        raise ExportError("No messages/inbox/*/message_*.json files found.")
    return list(threads.values())


def guess_owner(threads: list[dict]) -> str:
    """You are the person who appears in the most conversations."""
    counts = Counter(name for t in threads for name in t["people"])
    top = counts.most_common(2)
    if not top or (len(top) > 1 and top[0][1] == top[1][1]):
        raise ExportError(
            'Cannot tell which name is yours. Pass --me "Your Instagram name".')
    return top[0][0]


def analyse(threads: list[dict], me: str, min_days: int,
            now: datetime) -> list[Row]:
    rows = []
    for thread in threads:
        others = thread["people"] - {me}
        if me not in thread["people"] or len(others) != 1:
            continue  # group chats and threads you are not in
        messages = sorted(
            (m for m in thread["messages"].values() if not REACTION.match(m[2])),
            key=lambda m: m[0])
        if not messages:
            continue
        stamp, sender, text = messages[-1]
        last = datetime.fromtimestamp(stamp / 1000, tz=timezone.utc)
        days = (now - last).days
        if days < min_days:
            continue
        theirs = sum(1 for m in messages if m[1] != me)
        yours = len(messages) - theirs
        if sender != me:
            status = "waiting_on_you"
        elif theirs:
            status = "went_quiet"
        else:
            status = "never_replied"
        name = thread["title"] or next(iter(others))
        rows.append(Row(status, name, days, theirs, yours,
                        last.date().isoformat(), text))
    # Most urgent first, then the people who talked most, then the most recent.
    rows.sort(key=lambda r: (PRIORITY[r.status], -r.their_messages, r.days_quiet))
    return rows


def safe_cell(value):
    """Stop spreadsheets from running a stranger's message as a formula."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(rows: list[Row], out: Path, preview: bool) -> None:
    fields = FIELDS + (["last_message"] if preview else [])
    # utf-8-sig so Excel shows non-English text correctly.
    with out.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for row in rows:
            values = [getattr(row, field) for field in fields]
            if preview:
                values[-1] = " ".join(values[-1].split())[:120]
            writer.writerow([safe_cell(v) for v in values])


def make_demo(folder: Path) -> Path:
    """Write a made-up export so the tool can be tried without real data."""
    now = datetime.now(timezone.utc)

    def message(sender, days_ago, text):
        stamp = int((now - timedelta(days=days_ago)).timestamp() * 1000)
        return {"sender_name": sender, "timestamp_ms": stamp, "content": text}

    chats = {
        "Asha (sample)": [message("Asha (sample)", 30, "How much is the course?")],
        "Ben (sample)": [message("Ben (sample)", 50, "Sounds good"),
                         message("You (sample)", 45, "Here is the link")],
        "Cara (sample)": [message("You (sample)", 60, "Thanks for the follow")],
    }
    path = folder / "demo.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for index, (name, messages) in enumerate(chats.items()):
            archive.writestr(
                f"your_instagram_activity/messages/inbox/{index}/message_1.json",
                json.dumps({"title": name, "messages": messages, "participants":
                            [{"name": "You (sample)"}, {"name": name}]}))
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dm-revive",
        description="Find Instagram conversations that went quiet.")
    parser.add_argument("export", nargs="*", type=Path,
                        help="export .zip file(s) or unzipped folder")
    parser.add_argument("--me", help="your name as shown in the export")
    parser.add_argument("--days", type=int, default=14,
                        help="days of silence before a chat counts (default: 14)")
    parser.add_argument("--out", type=Path, default=Path("quiet_conversations.csv"),
                        help="CSV to write (default: quiet_conversations.csv)")
    parser.add_argument("--preview", action="store_true",
                        help="add the last message text to the CSV")
    parser.add_argument("--include-requests", action="store_true",
                        help="also read message requests")
    parser.add_argument("--demo", action="store_true",
                        help="try it on made-up data, no export needed")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.demo == bool(args.export):
        parser.error("give your export file(s), or --demo on its own")
    # Piped Windows output can't encode emoji; replace them instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    try:
        if args.demo:
            with tempfile.TemporaryDirectory() as folder:
                threads = load_threads([make_demo(Path(folder))])
        else:
            threads = load_threads(args.export, args.include_requests)
        me = args.me or guess_owner(threads)
        if not any(me in t["people"] for t in threads):
            raise ExportError(f'No conversation includes "{me}".')
        rows = analyse(threads, me, args.days, datetime.now(timezone.utc))
        write_csv(rows, args.out, args.preview)
    except (ExportError, OSError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    counts = Counter(row.status for row in rows)
    print(f"Read {len(threads)} conversations as {me!r}.")
    print(f"Quiet for {args.days}+ days: {len(rows)}")
    for status in PRIORITY:
        print(f"  {status:<15} {counts[status]}")
    print(f"Saved to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
