"""Read the developer logs from a terminal (for the people running the backend).

    python view_logs.py                  last 40 lines of every log
    python view_logs.py auth             only logs/auth.log      (auth, database or api)
    python view_logs.py api --level ERROR --lines 100
    python view_logs.py auth --find login_failed
    python view_logs.py api --request a1b2c3d4     everything about one request

--level shows that level and worse. --request takes the short id that a failed request
shows in its error message ("Reference: a1b2c3d4") and in api.log.
"""

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]


def entries(path):
    """The log as a list of entries (a traceback belongs to the line before it)."""
    entry = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line[:4].isdigit() and " | " in line:       # a new entry starts with a date
            if entry:
                yield "\n".join(entry)
            entry = [line]
        elif entry:
            entry.append(line)
    if entry:
        yield "\n".join(entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("channel", nargs="?", choices=["auth", "database", "api"])
    parser.add_argument("--lines", type=int, default=40, help="how many entries per file")
    parser.add_argument("--level", choices=LEVELS, help="this level and worse")
    parser.add_argument("--find", help="only entries containing this text")
    parser.add_argument("--request", help="only entries of this request id")
    args = parser.parse_args()

    folder = Path(os.environ.get("LOG_DIR") or HERE / "logs")
    channels = [args.channel] if args.channel else ["auth", "database", "api"]
    shown_any = False
    for channel in channels:
        path = folder / f"{channel}.log"
        if not path.exists():
            print(f"-- {channel}.log: nothing yet ({path})")
            continue
        found = list(entries(path))
        if args.level:
            wanted = LEVELS[LEVELS.index(args.level):]
            found = [e for e in found if any(f"| {name:<7s} |" in e.split("\n")[0] for name in wanted)]
        if args.find:
            found = [e for e in found if args.find in e]
        if args.request:
            found = [e for e in found if f"request_id={args.request}" in e]
        print(f"===== {channel}.log ({len(found)} matching entries, showing the last {min(len(found), args.lines)}) =====")
        for entry in found[-args.lines:]:
            print(entry)
        shown_any = shown_any or bool(found)
    return 0 if shown_any else 1


if __name__ == "__main__":
    sys.exit(main())
