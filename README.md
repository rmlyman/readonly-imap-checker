# readonly-imap-checker

A small command-line inbox checker that cannot change your mail. Use it for inbox counts, "what arrived today" digests, and alerts from a script or an assistant, without ever risking a deleted, moved, flagged, or "marked as read" message.

## Why

I let an AI assistant check two personal mailboxes several times a day. I wanted that to be safe by construction, not by promise. So the tool does three things:

1. **Allow-list of commands.** Every command passes through `check_command()` first. Only `LOGIN`, `LOGOUT`, `LIST`, `EXAMINE`, `SEARCH`, `FETCH`, `UID SEARCH`, `UID FETCH`, and a few harmless others are allowed. `STORE`, `COPY`, `MOVE`, `APPEND`, `EXPUNGE`, `DELETE`, and `SELECT` raise an error.
2. **EXAMINE, not SELECT.** Folders open read-only, so the server itself refuses changes.
3. **BODY.PEEK, not BODY.** A plain `BODY[...]` fetch sets the `\Seen` flag. The tool only uses `BODY.PEEK`, and refuses `BODY[...]` and `RFC822` fetches.

Credentials come from environment variables, are never printed, and are masked in error text.

## Install and use

```bash
git clone https://github.com/rmlyman/readonly-imap-checker.git
cd readonly-imap-checker
export IMAP_HOST=imap.example.com          # your provider's IMAP server
export IMAP_USER=you@example.com
export IMAP_PASSWORD='your-app-password'   # use an app password, not your main password

python3 imap_readonly.py folders
python3 imap_readonly.py counts                         # every folder: total and unseen
python3 imap_readonly.py counts --folder INBOX
python3 imap_readonly.py recent --folder INBOX --since 01-Dec-2026 --limit 25
python3 imap_readonly.py recent --unseen --json
```

It uses only the Python standard library (3.9+).

A PowerShell version for Windows lives in `windows/imap_readonly.ps1`. It uses the same `EXAMINE` and `SEARCH` pattern and is handy where Python isn't installed.

## Test

```bash
pip install pytest
pytest
```

The tests prove that write commands are refused, that read commands pass, that MIME headers decode correctly, and, with a fake server, that a full `recent` run sends nothing but read operations.

## Limits

- The guard protects the tool's own API. It is not an operating-system sandbox: code that reaches into the wrapper's private connection object could bypass it. Review any code you add.
- Mail content is untrusted. This tool only shows headers, and you shouldn't let a script or assistant follow instructions found in a message.
- Some providers need an app password and IMAP turned on in account settings.

## Built with Grok Bot

I built this with Grok Bot (Grok Build) from a rule I set for my assistants: read-only means read-only. MIT license.

Author: Richard Lyman.
