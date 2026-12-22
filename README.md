# ok-wrapped

Your year with coding agents, from the logs already on your computer: tokens, models, actions, hours of agent work, and how you talk to them.

It reads **Claude Code**, **Codex** and **Grok** (the terminal app, messages only) and makes:

- `report.html`, a page with all the charts and your level from 1 to 10;
- `card.png`, a 4:5 card to share, with your token count written in dots.

<img src="docs/card.png" width="420" alt="Example card with invented numbers: 18.5 billion tokens, level Band">

The numbers in this picture are invented (`--demo`).

## Run it

Python 3.9 or later. No dependencies. The tool and its pages make no network requests: nothing leaves your computer. The PNG needs Chrome, Chromium or Edge; without them you get `card.html`.

```bash
git clone https://github.com/LucaTamSapienza/ok-wrapped
cd ok-wrapped
python3 ok_wrapped.py --name Ada            # English
python3 ok_wrapped.py --name Ada --lang it  # Italian
```

On Windows use `py` instead of `python3`. If your agents run inside WSL, run it inside WSL too: that is where their logs are (for the PNG, WSL needs a Linux browser).

| Option | What it does |
|---|---|
| `--year 2026` | the year to read (default: this one) |
| `--only claude,codex` | the agents to include (default: all) |
| `--exclude REGEX` | leaves out matching messages, for example prompts your own scripts send. Repeatable |
| `--out DIR` | where to write (default: `wrapped/`, ignored by git) |
| `--no-open` | does not open the report |
| `--demo` | invented numbers, to see the pages without any log |

## Compare with friends

Everyone runs it on their own computer and sends the card. There is no online ranking, no account and no upload.

Your level comes from the tokens of your best month:

| Level | Tokens in the month | Developers in the source |
|---|---|---|
| 10 Philharmonic | over 50 billion | |
| 9 Orchestra | 20 to 50 billion | |
| 8 Big band | 10 to 20 billion | levels 8 to 10: 4 of 37 (11%) |
| 7 Band | 5 to 10 billion | |
| 6 Sextet | 2 to 5 billion | |
| 5 Quintet | 1 to 2 billion | levels 5 to 7: 21 of 37 (57%) |
| 4 Quartet | 500 million to 1 billion | |
| 3 Trio | 200 to 500 million | |
| 2 Duo | 50 to 200 million | |
| 1 Solo | under 50 million | levels 1 to 4: 12 of 37 (32%) |

The shares are the October 2026 figures in [The State of AI Coding in 2026](https://tokenmaxxer.xyz/blog/state-of-ai-coding-2026) by Santiago Yeomans, TokenMaxxer (15 December 2026), which reports three bands (under 1, 1 to 10, over 10 billion) and a median of about 2 billion. Splitting them into ten steps, and the names, are our choice. The source describes developers who publish their usage and, in the author's words, "skew heavy": not the average developer. More tokens does not mean better work.

## What the pages contain

Totals, dates, model names, and counts of a fixed list of words ("ok", "thanks"...). No prompts, no project names, no other words you typed. Only the names of known public tools and models appear: MCP tools become "MCP", anything else "Other", because private names can reveal clients.

## How it counts

- **Tokens** are input, cache and output together. Most of them are context read again from cache before every step; the report shows the split.
- **Each response counts once.** Claude Code writes a response on several log lines and repeats its full usage on each: adding up the lines about doubled the total in the logs this was built on.
- **Copied and forked logs count once**, even when a file is in two folders. A session is one conversation, or one subagent.
- **Actions** are tool calls, each counted once. Waiting tools are left out. An agent with no token log shows no actions.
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

They also run on Linux, macOS and Windows with GitHub Actions.

## License

MIT. The bundled font is Bricolage Grotesque, SIL Open Font License (`web/FONT-LICENSE.txt`).
