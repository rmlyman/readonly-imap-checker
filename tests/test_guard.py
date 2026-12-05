import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import imap_readonly as ir  # noqa: E402


@pytest.mark.parametrize("cmd,args", [
    ("STORE", ()), ("COPY", ()), ("EXPUNGE", ()), ("APPEND", ()), ("DELETE", ()), ("SELECT", ()), ("MOVE", ()),
    ("UID", ("STORE", "1", "+FLAGS", "(\\Deleted)")),
    ("UID", ("COPY", "1", "Trash")),
    ("UID", ("FETCH", "1", "(BODY[])")),
    ("UID", ("FETCH", "1", "(RFC822)")),
    ("FETCH", ("1", "(BODY[TEXT])")),
])
def test_write_or_seen_commands_are_refused(cmd, args):
    with pytest.raises(ir.ReadOnlyViolation):
        ir.check_command(cmd, args)


@pytest.mark.parametrize("cmd,args", [
    ("LIST", ()), ("EXAMINE", ()), ("LOGOUT", ()),
    ("UID", ("SEARCH", "UNSEEN")),
    ("UID", ("FETCH", "1,2", "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")),
    ("UID", ("FETCH", "1", "(RFC822.SIZE)")),
])
def test_read_commands_pass(cmd, args):
    ir.check_command(cmd, args)


def test_header_parsing_decodes_mime():
    raw = (b"From: =?utf-8?q?Caf=C3=A9?= <a@example.com>\r\nSubject: =?utf-8?q?Hello_=E2=9C=93?=\r\n"
           b"Date: Sat, 05 Dec 2026 09:00:00 -0500\r\n\r\n")
    row = ir.parse_headers(raw, "7")
    assert row["from"].startswith("Café") and row["subject"] == "Hello ✓" and row["date"].startswith("2026-12-05")
