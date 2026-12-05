#!/usr/bin/env python3
"""Read-only IMAP inbox checker.

It can list folders, count messages, and show recent headers, and it is structurally unable to change
mail: the connection wrapper only allows an allow-list of read commands, folders are opened with
EXAMINE (never SELECT), and message data is fetched with BODY.PEEK (never BODY[...], which sets \\Seen).

Settings come from environment variables (names only here; set values in your shell, never in code):
  IMAP_HOST       default imap.example.com
  IMAP_PORT       default 993
  IMAP_USER       the mailbox login
  IMAP_PASSWORD   an app password (never printed, and masked in any error text)

Usage:
  python3 imap_readonly.py folders
  python3 imap_readonly.py counts [--folder INBOX]
  python3 imap_readonly.py recent --folder INBOX --since 01-Dec-2026 [--limit 50] [--json]
"""
from __future__ import annotations

import argparse
import email.header
import email.utils
import imaplib
import json
import os
import re
import sys

# The only IMAP commands this tool will ever send. Anything else raises ReadOnlyViolation.
ALLOWED_COMMANDS = {"LOGIN", "LOGOUT", "NOOP", "CAPABILITY", "LIST", "EXAMINE", "SEARCH", "FETCH", "UID", "STATUS"}
# Within UID, only these subcommands are allowed.
ALLOWED_UID = {"SEARCH", "FETCH"}
# FETCH item names that would set \Seen or change data are refused. BODY.PEEK and BODY[...]-free items pass.
FORBIDDEN_FETCH = re.compile(r"(?<![A-Z.])BODY\[|RFC822(?!\.(?:SIZE|HEADER))|\bSTORE\b", re.I)


class ReadOnlyViolation(RuntimeError):
    """Raised when code tries to send a command that could change mailbox state."""


def check_command(command: str, args: tuple = ()) -> None:
    """Raise ReadOnlyViolation unless this command is on the read-only allow-list."""
    name = command.upper()
    if name not in ALLOWED_COMMANDS:
        raise ReadOnlyViolation(f"command {name} is not allowed")
    if name == "UID":
        sub = str(args[0]).upper() if args else ""
        if sub not in ALLOWED_UID:
            raise ReadOnlyViolation(f"UID {sub or '?'} is not allowed")
        fetch_args = " ".join(str(a) for a in args[1:])
        if sub == "FETCH" and FORBIDDEN_FETCH.search(fetch_args):
            raise ReadOnlyViolation("FETCH must use BODY.PEEK, not BODY[...] or RFC822")
    if name == "FETCH":
        if FORBIDDEN_FETCH.search(" ".join(str(a) for a in args)):
            raise ReadOnlyViolation("FETCH must use BODY.PEEK, not BODY[...] or RFC822")


class ReadOnlyIMAP:
    """Thin wrapper over imaplib.IMAP4_SSL that exposes only read operations."""

    def __init__(self, host: str, port: int, timeout: float = 30.0):
        self._c = imaplib.IMAP4_SSL(host, port, timeout=timeout)

    # every method funnels through _xatom/_uid so check_command sees each command
    def login(self, user: str, password: str):
        check_command("LOGIN")
        try:
            return self._c.login(user, password)
        except imaplib.IMAP4.error as e:  # mask the password if a server echoes it back
            raise RuntimeError(str(e).replace(password, "***")) from None

    def logout(self):
        check_command("LOGOUT")
        try:
            return self._c.logout()
        except Exception:
            return None

    def folders(self) -> list[str]:
        check_command("LIST")
        typ, data = self._c.list()
        out = []
        for raw in data or []:
            if not raw:
                continue
            text = raw.decode("utf-8", "replace")
            m = re.search(r'"([^"]*)"\s+(.+)$', text)
            name = (m.group(2) if m else text).strip().strip('"')
            out.append(name)
        return out

    def examine(self, folder: str) -> int:
        check_command("EXAMINE")
        typ, data = self._c.select(f'"{folder}"', readonly=True)  # imaplib maps readonly=True to EXAMINE
        if typ != "OK":
            raise RuntimeError(f"cannot examine {folder}")
        return int(data[0])

    def search(self, *criteria: str) -> list[bytes]:
        check_command("UID", ("SEARCH", *criteria))
        typ, data = self._c.uid("SEARCH", None, *criteria)
        return data[0].split() if data and data[0] else []

    def fetch_headers(self, uids: list[bytes]) -> list[dict]:
        if not uids:
            return []
        uid_set = b",".join(uids).decode()
        item = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"
        check_command("UID", ("FETCH", uid_set, item))
        typ, data = self._c.uid("FETCH", uid_set, item)
        rows = []
        for part in data or []:
            if isinstance(part, tuple):
                uid = re.search(rb"UID (\d+)", part[0])
                rows.append(parse_headers(part[1], uid.group(1).decode() if uid else "?"))
        return rows


def decode_header(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for text, charset in email.header.decode_header(value):
        parts.append(text.decode(charset or "utf-8", "replace") if isinstance(text, bytes) else text)
    return " ".join("".join(parts).split())


def parse_headers(raw: bytes, uid: str) -> dict:
    msg = email.message_from_bytes(raw)
    date = email.utils.parsedate_to_datetime(msg["Date"]).isoformat() if msg["Date"] else ""
    return {"uid": uid, "from": decode_header(msg["From"]), "subject": decode_header(msg["Subject"]), "date": date}


def connect() -> ReadOnlyIMAP:
    user, pw = os.environ.get("IMAP_USER"), os.environ.get("IMAP_PASSWORD")
    if not user or not pw:
        sys.exit("Set IMAP_USER and IMAP_PASSWORD in your environment (an app password, never your main password).")
    c = ReadOnlyIMAP(os.environ.get("IMAP_HOST", "imap.example.com"), int(os.environ.get("IMAP_PORT", "993")))
    c.login(user, pw)
    return c


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("folders")
    p = sub.add_parser("counts")
    p.add_argument("--folder")
    p = sub.add_parser("recent")
    p.add_argument("--folder", default="INBOX")
    p.add_argument("--since", help="DD-Mon-YYYY, for example 01-Dec-2026")
    p.add_argument("--unseen", action="store_true")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    c = connect()
    try:
        if a.cmd == "folders":
            print("\n".join(c.folders()))
        elif a.cmd == "counts":
            for f in ([a.folder] if a.folder else c.folders()):
                try:
                    total = c.examine(f)
                    unseen = len(c.search("UNSEEN"))
                    print(f"{f}\ttotal={total}\tunseen={unseen}")
                except RuntimeError as e:
                    print(f"{f}\t{e}")
        else:
            c.examine(a.folder)
            crit = ["UNSEEN"] if a.unseen else ["ALL"]
            if a.since:
                crit = ["SINCE", a.since] + (["UNSEEN"] if a.unseen else [])
            uids = c.search(*crit)[-a.limit:]
            rows = c.fetch_headers(uids)
            if a.json:
                print(json.dumps(rows, indent=2))
            else:
                for r in rows:
                    print(f"{r['date'][:16]}  {r['from'][:40]:40}  {r['subject'][:80]}")
    finally:
        c.logout()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
