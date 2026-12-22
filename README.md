# my-agents-wrapped

Your year with coding agents, from the logs already on your computer: tokens, models, actions, hours of agent work, and how you talk to them.

It reads **Claude Code**, **Codex** and **Grok** (the terminal app, messages only) and makes:

- `report.html`, a page with all the charts, your level from 1 to 10, and what it would have cost at API prices;
- `carousel.pdf`, the same charts as 4:5 pages, to upload to LinkedIn as a document;
- `card.png`, a 4:5 card to share, with your token count written in dots.

<img src="docs/card.png" width="420" alt="Example card with invented numbers: 18.5 billion tokens, level 6, Sextet">

The numbers in this picture are invented (`--demo`).

## Run it

**Ask your agent.** Paste this into Claude Code or Codex:

> Clone https://github.com/LucaTamSapienza/my-agents-wrapped, run it on my logs and show me my card.

**Or install the Claude Code plugin.** In your terminal:

```bash
claude plugin marketplace add LucaTamSapienza/my-agents-wrapped
claude plugin install my-agents-wrapped@my-agents-wrapped
```

Then open Claude Code and type `/my-agents-wrapped:wrapped`, or just ask for your wrapped. The files go to `~/my-agents-wrapped`.

**Or run it yourself.** Python 3.9 or later. No dependencies. The tool and its pages make no network requests: nothing leaves your computer. The PNG and the PDF need Chrome, Chromium or Edge; without them you get `card.html` and the report.

```bash
git clone https://github.com/LucaTamSapienza/my-agents-wrapped
cd my-agents-wrapped
python3 wrapped.py --name Ada            # English
python3 wrapped.py --name Ada --lang it  # Italian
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

Your level comes from the tokens of the whole year:

| Level | Tokens in the year |
|---|---|
| 10 Philharmonic | 250 billion or more |
| 9 Orchestra | 100 to 250 billion |
| 8 Big band | 50 to 100 billion |
| 7 Band | 25 to 50 billion |
| 6 Sextet | 10 to 25 billion |
| 5 Quintet | 5 to 10 billion |
| 4 Quartet | 1 to 5 billion |
| 3 Trio | 500 million to 1 billion |
| 2 Duo | 100 to 500 million |
| 1 Solo | under 100 million |

The steps and the names are our choice. The reference on the page, about 33 billion, is an average we compute from [The State of AI Coding in 2026](https://tokenmaxxer.xyz/blog/state-of-ai-coding-2026) by Santiago Yeomans, TokenMaxxer (15 December 2026): 1.31 trillion tokens by 40 developers between 1 January and 13 December 2026. They publish their usage and, in the author's words, "skew heavy", so it is not the average developer, and a few very heavy users pull it up. More tokens does not mean better work.

## What the pages contain

Totals, dates, model names, and counts of a fixed list of words ("ok", "thanks"...). No prompts, no project names, no other words you typed. Only the names of known public tools and models appear: MCP tools become "MCP", anything else "Other", because private names can reveal clients.

## How it counts

- **Tokens** are input, cache and output together. Most of them are context read again from cache before every step; the receipt shows what that saves.
- **Each response counts once.** Claude Code writes a response on several log lines and repeats its full usage on each: adding up the lines about doubled the total in the logs this was built on.
- **Copied and forked logs count once**, even when a file is in two folders. A session is one conversation, or one subagent.
- **The receipt** prices every response at the standard list prices of [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) and [OpenAI](https://developers.openai.com/api/docs/pricing), read on 22 December 2026: input, cache writes, cache reads, output, the higher rates for long prompts and Codex Fast mode. It is not what you paid: subscriptions, Claude fast mode, discounts and older prices are not considered. Models without a public price are left out and the page says how many tokens that is.
- **Older Claude Code months are estimated.** Claude Code deletes old sessions but keeps a summary by model (`stats-cache.json`). For the time before the oldest log, tokens and costs come from there. The summary seems to count some responses twice, so the truth is between half of it and all of it: the tool takes the middle, 75%. The months follow the days you sent messages, so a month with neither logs nor summary gets a share of the same total. The page then says "about", and its counting notes say what is estimated. Actions and hours are never estimated.
- **Actions** are tool calls, each counted once. Waiting tools are left out. An agent with no token log shows no actions.
- **Agent hours** are five-minute windows with at least one response, added up over all sessions. They are an estimate of activity, not billing.
- **Messages** come from the prompt history. Slash and shell commands are left out, and so is the same text sent twice within five seconds in one session. Word counts are messages that contain a word (Italian and English) and skip messages over 1,500 characters, which are usually pastes.
- Dates and hours use your computer's current time zone.

## Limits

- Claude Code deletes old sessions, by default after 30 days. To keep more from now on, raise `cleanupPeriodDays` in `~/.claude/settings.json`. Without its summary, the totals cover only the logs still there, and the pages say so.
- Other machines and cloud sessions are missing, and so are deleted Codex logs.
- Prompts sent by scripts or other agents can end up in the message history. Use `--exclude`.
- Antigravity is not supported.

## Tests

```bash
python3 -m unittest discover tests
```

They also run on Linux, macOS and Windows with GitHub Actions.

## License

MIT. The bundled font is Bricolage Grotesque, SIL Open Font License (`web/FONT-LICENSE.txt`).
