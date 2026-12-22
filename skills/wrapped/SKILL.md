---
name: wrapped
description: Make the user's yearly Wrapped of their coding agents (Claude Code, Codex, Grok) from local logs, with a report page and a card to share. Use when they ask for their wrapped, their year with coding agents, or how many tokens they used this year.
---

# Wrapped

1. Run this from any folder. On Windows use `py` instead of `python3`.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/wrapped.py" --out "$HOME/my-agents-wrapped"
   ```

   Add `--lang it` if the user writes in Italian. Add `--name NAME` only if they told you the name to print. Pass on any option they ask for: `--year`, `--only claude,codex`, `--exclude REGEX`. It can take a few minutes with many logs, and it opens the report in the browser.

2. Show the user `card.png` from that folder if you can display images. Otherwise give the path it printed.

3. Reply in their language with the total tokens, the level and the paths it printed. `carousel.pdf` can be uploaded to LinkedIn as a document. If the script says that some tokens are an estimate, say so. Keep it short.

Do not open the log files yourself: the script reads them and makes no network requests. Do not upload or publish the card.
