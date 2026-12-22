# ok-wrapped

Your year with coding agents, told by how you talk to them: how often you say "ok", how often you say "thanks", how long your prompts are and when you write them.

It reads the prompt history that **Claude Code**, **Codex** and **Grok** (the terminal app) already keep on your computer, and makes:

- `report.html`, a private page with all the charts;
- `card.png`, a 4:5 card to share. Every dot is one message.

## Run it

Python 3.9 or later. No dependencies, no network, nothing leaves your computer. The PNG needs Chrome, Chromium or Edge; without them you get `card.html`.

```bash
python3 ok_wrapped.py --name Ada            # English
python3 ok_wrapped.py --name Ada --lang it  # Italian
```

| Option | What it does |
|---|---|
| `--year 2026` | the year to read (default: this one) |
| `--exclude REGEX` | leaves out matching messages, for example prompts your own scripts send. Repeatable |
| `--out DIR` | where to write (default: `wrapped/`, ignored by git) |
| `--no-open` | does not open the report |

## Before you share

The card only shows totals and a fixed list of words ("ok", "thanks"...). **The report also lists your most used words, which can include client or project names: keep it private.**

## How it counts

- Counts are messages that contain a word, not occurrences. The words are Italian and English.
- Slash commands and shell commands are left out. So is the same text sent twice within five seconds in one session.
- Messages over 1,500 characters are treated as pastes: they count as messages, but their words do not.
- Hours use your computer's current time zone.

## Limits

- It sees only what is in the history files on this computer. Other machines, cloud sessions and deleted history are missing.
- Prompts sent by scripts or other agents can end up in the same history. Use `--exclude`.
- Antigravity is not supported.

## Tests

```bash
python3 -m unittest discover tests
```

## License

MIT. The bundled font is Bricolage Grotesque, SIL Open Font License (`web/FONT-LICENSE.txt`).
