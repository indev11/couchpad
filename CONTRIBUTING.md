# Contributing

Bug reports and small, focused pull requests are welcome. For anything large, open an issue first.

## Set up

Python 3.11+ and Node 20+.

```
python -m venv .venv
.venv\Scripts\pip install -r agent\requirements-dev.txt     # macOS/Linux: .venv/bin/pip install -r agent/requirements-dev.txt
.venv\Scripts\python -m pytest agent\tests
node --test web/*.test.mjs desktop/*.test.mjs
```

Run a development copy without touching your installed one:

```
$env:PCREMOTE_HOME = "$env:TEMP\couchpad-dev"
cd agent
..\.venv\Scripts\python -m pcremote --port 8790
```

## House rules

- No build step for the web code: plain modules, no framework.
- Add a test for logic you add or fix.
- Colours, sizes and fonts come from the tokens in `web/style.css` ([DESIGN.md](DESIGN.md)).
- Security rules that do not change without discussion: the phone never writes or receives command text, the PC
  answers only local peers, and nothing is sent to a server the user does not own.
- macOS and Linux need testers with real hardware more than anything else.
