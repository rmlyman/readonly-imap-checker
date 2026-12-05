import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import imap_readonly as ir  # noqa: E402


class FakeIMAP:
    """Records every call so the test can prove nothing but read operations happen."""
    calls = []

    def __init__(self, host, port, timeout=None):
        pass

    def login(self, u, p):
        self.calls.append(("login",)); return "OK", [b"ok"]

    def logout(self):
        self.calls.append(("logout",)); return "BYE", [b""]

    def list(self):
        self.calls.append(("list",)); return "OK", [b'(\\HasNoChildren) "/" "INBOX"']

    def select(self, mailbox, readonly=False):
        self.calls.append(("select", readonly)); return "OK", [b"3"]

    def uid(self, command, *args):
        self.calls.append(("uid", command))
        if command == "SEARCH":
            return "OK", [b"1 2"]
        raw = b"From: a@example.com\r\nSubject: Hi\r\nDate: Sat, 05 Dec 2026 09:00:00 -0500\r\n\r\n"
        return "OK", [(b"1 (UID 1 BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {10}", raw), b")"]


def test_only_read_operations_are_sent(monkeypatch, capsys):
    FakeIMAP.calls = []
    monkeypatch.setattr(ir.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setenv("IMAP_USER", "user@example.com")
    monkeypatch.setenv("IMAP_PASSWORD", "not-a-real-password")
    assert ir.main(["recent", "--folder", "INBOX", "--limit", "2", "--json"]) == 0
    assert '"subject": "Hi"' in capsys.readouterr().out
    kinds = {c[0] for c in FakeIMAP.calls}
    assert kinds <= {"login", "logout", "select", "uid", "list"}
    assert all(c[1] is True for c in FakeIMAP.calls if c[0] == "select")   # EXAMINE only
    assert {c[1] for c in FakeIMAP.calls if c[0] == "uid"} <= {"SEARCH", "FETCH"}
