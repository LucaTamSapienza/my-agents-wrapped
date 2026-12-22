---
name: wrapped
description: Make the user's yearly Wrapped of their coding agents (Claude Code, Codex, Grok) from local logs, with a report page, slides and a card to share. Use when they ask for their wrapped, their year with coding agents, or how many tokens they used this year.
---

# Wrapped

The script counts. You check whether the logs tell the whole year and, where they do not, reason about this user's data. Logs differ from one computer to the next: never assume the usual case.

`wrapped.py` is two folders above this file: `${CLAUDE_PLUGIN_ROOT}/wrapped.py` in the plugin, the root of the repository in a clone. On Windows use `py` instead of `python3`.

## 1. Read the facts

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/wrapped.py" --facts
```

If the user names more than one folder of logs, join them first: see the end of `LOGS.md`.

It prints JSON with dates and counts only. It can take a few minutes. Use the same `--year` and `--only` in every step if the user asks for them. For each agent and month:

- `tokens_in_logs`, `days_with_logs`: counted, exact.
- `days_worked`: days with a message or with activity in Claude Code's summary. `days_worked_without_logs`: how many of them have no log at all.
- `sessions_in_history`, `sessions_without_logs`: the sessions the user wrote in, and how many of them have no log left. It is the best sign of how much of a month is gone: a month can have a log for most days and still miss most sessions.
- `days_before_log_cleanup`: Claude Code deletes sessions idle for longer than its cleanup period. Before `claude_logs_deleted_if_idle_before`, even a day with logs may hold only the sessions resumed later.
- `messages_on_days_in_summary`: messages on the days the summary covers. `days_with_neither`: days worked with no log and no summary.
- `summary_tokens`: what Claude Code's own summary says for the month. `claude_summary` has its first and last day and the tokens by model since the first day, which can be in an earlier year: `daily_tokens_in_other_years` says how much to leave out.
- `complete: false`: work is known but some logs are gone.

If every month is `complete`, go to step 3 with no estimate.

The facts are usually enough. When they are not (a month looks wrong, the user does not recognise a number, two sources disagree, there may be logs in another folder), you can look at the logs yourself: read `LOGS.md`, next to this file, first. It explains where they are, how to read them, how to reason about them and what never to print.

## 2. Estimate what is missing, if the data allow it

Work out only the tokens that are **missing**: they are added to the ones in the logs. For each incomplete month use the best evidence there is:

1. **The summary covers those days.** Start from `summary_tokens`, minus what the summary has for the days with logs (`summary_tokens_on_days_with_logs`). Then:
   - **It can count a response more than once**, up to about double. If a month with complete logs also has `summary_tokens_on_days_with_logs`, divide `tokens_in_logs_on_those_days` by it: that ratio is how this summary counts, so use it for every month. With nothing to compare, the truth is between half and all of it: take 75%.
   - **Daily numbers can be missing**, or leave out the cache, for some periods: compare their sum with the totals by model. What is left over belongs to the days in the summary with low or no daily numbers: divide it among those months only, by `messages_on_days_in_summary`, and apply the same ratio.
   - **It can cover only part of a month** (`days_with_neither` above zero). Estimate the covered days and leave the others out. The script keeps the "?" on the month when they are many.
2. **Otherwise, do not estimate.** Not from the number of messages either: usage per message changes many times over in a year, and that guess gave results billions apart on the same data. The pages mark the month with "?".

Never spread the total of one period over other months, and never aim for a number the user hopes for. If the summary reaches into an earlier year, take only this year's part. A gap that is declared is better than a number nobody can defend.

Create the output folder and write `estimate.json` in it, one row for each month and model. Split the four kinds as in the summary, or as in the logs of the nearest month:

```json
{"method": "One sentence on how you got here",
 "months": [{"agent": "Claude Code", "month": "2026-10", "model": "claude-opus-5-5",
             "input": 0, "cache_write": 0, "cache_read": 0, "output": 0}],
 "partial": []}
```

The facts do not say which model was used in which month: for the days in the summary, place its models from the oldest to the newest and keep their totals.

`partial` is optional: months to keep marked with "?" even if you estimated something. The script refuses rows for months with complete logs or outside the summary, and an estimate larger than the whole summary.

## 3. Make the pages

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/wrapped.py" --out "$HOME/my-agents-wrapped" --estimate "$HOME/my-agents-wrapped/estimate.json"
```

Leave out `--estimate` if you made none. Add `--lang it` if the user writes in Italian. Add `--name NAME` only if they told you the name to print. Pass on `--exclude REGEX` for prompts sent by their own scripts (it changes the messages on the pages, not the facts). It opens the report in the browser.

## 4. Check, then answer

An asterisk in the table of the report marks an estimate.

Look at `card.png` and at the months in the report. A month near zero next to very full ones, or an empty month the user worked in, means the data are incomplete, not that they did nothing: go back to step 2.

Show the card if you can display images. Reply in the user's language, briefly: the total and the level, how much was **counted** and how much is **your estimate**, the range (half to all of the summary, if you had nothing to compare it with), the months that stay unknown, and the paths. `carousel.pdf` can be uploaded to LinkedIn as a document. If they remember a month differently, look at the facts again; change the estimate only if the facts support it.

The script makes no network requests. Do not upload or publish anything.
