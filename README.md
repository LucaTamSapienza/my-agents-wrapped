# ok-wrapped

Your year with coding agents, from the logs already on your computer: tokens, models, actions, hours of agent work, and how you talk to them.

It reads **Claude Code**, **Codex** and **Grok** (the terminal app, messages only) and makes:

- `report.html`, a page with all the charts;
- `card.png`, a 4:5 card to share, with your token count written in dots. Every dot is a round amount of tokens.

## Run it

Python 3.9 or later. No dependencies, no network, nothing leaves your computer. The PNG needs Chrome, Chromium or Edge; without them you get `card.html`.

```bash
python3 ok_wrapped.py --name Ada            # English
python3 ok_wrapped.py --name Ada --lang it  # Italian
```

| Option | What it does |
|---|---|
| `--year 2026` | the year to read (default: this one) |
| `--only claude,codex` | the agents to include (default: all) |
| `--exclude REGEX` | leaves out matching messages, for example prompts your own scripts send. Repeatable |
| `--out DIR` | where to write (default: `wrapped/`, ignored by git) |
| `--no-open` | does not open the report |

## What the pages contain

Totals, dates, model names, and counts of a fixed list of words ("ok", "thanks"...). No prompts, no project names, no other words you typed. MCP tools are grouped under "MCP" because server names can reveal clients.

## How it counts

- **Tokens** are input, cache and output together. Most of them are context read again from cache before every step; the report shows the split.
- **Each response counts once.** Claude Code writes a response on several log lines and repeats its full usage on each: adding up the lines about doubled the total in the logs this was built on.
- **Actions** are tool calls, each counted once. Waiting tools are left out.
- **Agent hours** are five-minute windows with at least one response, added up over all sessions. They are an estimate of activity, not billing.
- **Messages** come from the prompt history. Slash and shell commands are left out, and so is the same text sent twice within five seconds in one session. Word counts are messages that contain a word (Italian and English) and skip messages over 1,500 characters, which are usually pastes.
- Dates and hours use your computer's current time zone.

## Limits

- **Token totals are a minimum.** Claude Code deletes old sessions, by default after 30 days, so its tokens may cover only the last weeks. The card says when each log starts. To keep more from now on, raise `cleanupPeriodDays` in `~/.claude/settings.json`.
- Other machines, cloud sessions and deleted logs are missing.
- Prompts sent by scripts or other agents can end up in the message history. Use `--exclude`.
- Antigravity is not supported.

## Tests

```bash
python3 -m unittest discover tests
```

## License

MIT. The bundled font is Bricolage Grotesque, SIL Open Font License (`web/FONT-LICENSE.txt`).
