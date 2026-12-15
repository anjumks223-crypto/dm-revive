# dm-revive

[![tests](https://github.com/anjumks223-crypto/dm-revive/actions/workflows/tests.yml/badge.svg)](https://github.com/anjumks223-crypto/dm-revive/actions/workflows/tests.yml)

Find the Instagram conversations you let go quiet.

`dm-revive` reads your own Instagram data export and writes a CSV of chats that
stopped, sorted by who needs a reply first. It runs on your computer and makes
no network requests. It never sends messages.

| Status | Meaning |
|---|---|
| `waiting_on_you` | They wrote last. You never answered. |
| `went_quiet` | You wrote last, and they had replied before. |
| `never_replied` | You wrote and they never answered. |

Group chats are skipped, and message requests are read only if you ask. Reactions such as "Liked a
message" don't count as replies (English wording only).

## Try it without your data

```
python dm_revive.py --demo
```

## Install

You need Python 3.10 or newer. No extra packages are needed. Download
`dm_revive.py`, or install the `dm-revive` command:

```
pip install git+https://github.com/anjumks223-crypto/dm-revive
```

## Use it

1. In Instagram's Accounts Center, request a download of your information.
   Choose **Messages** and the **JSON** format. Menu names change from time to
   time.
2. Download the zip when Instagram says it is ready.
3. Run:

```
python dm_revive.py path/to/export.zip
```

| Option | What it does |
|---|---|
| `--days 30` | Only chats silent for 30 days or more (default 14) |
| `--me "Name"` | Your name in the export, if it can't be worked out |
| `--out list.csv` | Where to save the CSV |
| `--preview` | Add the last message text to the CSV |
| `--include-requests` | Also read message requests |
| `--demo` | Run on made-up data |

If Instagram split your export into several zips, pass them all.

## Privacy

Your export and the CSV hold other people's private messages and names. Keep
them on your own machine. Never commit them or attach them to an issue. The
included `.gitignore` blocks zip and CSV files.

## Status

Early version. The tests use made-up data that follows the export's structure.
If your export fails to load, open an issue with the error message and the
folder names only.

## Contributing

Bug reports and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Tests

```
python -m unittest -v
```

## License

[MIT](LICENSE)
