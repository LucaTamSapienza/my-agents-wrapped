#!/usr/bin/env python3
"""my-agents-wrapped: your year with coding agents, from the logs already on this computer.

Reads what Claude Code, Codex and Grok keep locally: tokens, models, tool calls and
prompt history. Writes a report and a shareable card. Standard library only, no network.
"""
import argparse, base64, collections, concurrent.futures, concurrent.futures.process, datetime as dt, json, os, random, re, shutil, statistics, struct, subprocess, sys, tempfile, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PASTE_CHARS = 1500  # a longer message is almost certainly a paste: counted, but its words are not

# Fixed vocabulary, Italian and English. Only these can ever appear on the shareable card.
PHRASES = {
    "ok": r"\b(?:ok|okay|okey)\b",
    "why": r"\b(?:perch[eéè]|why)\b",
    "like": r"(?<!non )(?<!don't )(?<!dont )\b(?:mi piace|mi piacciono|i like|love it)\b",
    "dislike": r"\b(?:non mi piace|non mi piacciono|i don'?t like)\b",
    "no": r"^\W*no\b",
    "hmm": r"^\W*(?:mh+|h+m+|mah)\b",
    "thanks": r"\b(?:grazie|thanks|thank you|thx)\b",
    "please": r"\b(?:per favore|per piacere|please)\b",
    "sorry": r"\b(?:scusa|scusami|sorry)\b",
}
PHRASES = {k: re.compile(v, re.I) for k, v in PHRASES.items()}

def _jsonl(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except OSError:
        return


def _env_dir(var, default):
    return Path(os.environ.get(var) or Path.home() / default)


def local(ts):
    """Local time of an ISO timestamp, or None when it cannot be read. Python 3.9 only takes 3 or 6 decimals."""
    try:
        ts = re.sub(r"\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), ts).replace("Z", "+00:00")
        return dt.datetime.fromisoformat(ts).astimezone()
    except (AttributeError, TypeError, ValueError, OverflowError, OSError):
        return None


def count(d, key):
    """A token count, or 0 for anything that is not a sensible number."""
    v = d.get(key)
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e15 else 0


def read_claude():
    for r in _jsonl(_env_dir("CLAUDE_CONFIG_DIR", ".claude") / "history.jsonl"):
        if isinstance(r.get("timestamp"), (int, float)):
            yield r["timestamp"] / 1000, r.get("sessionId"), r.get("display")


def read_codex():
    for r in _jsonl(_env_dir("CODEX_HOME", ".codex") / "history.jsonl"):
        if isinstance(r.get("ts"), (int, float)):
            yield r["ts"], r.get("session_id"), r.get("text")


def read_grok():
    for path in sorted((Path.home() / ".grok" / "sessions").glob("*/prompt_history.jsonl")):
        for r in _jsonl(path):
            if r.get("is_bash"):
                continue
            when = local(r.get("timestamp"))
            if when:
                yield when.timestamp(), r.get("session_id"), r.get("prompt")


# US dollars per million tokens, standard API list prices read on 22 December 2026: input, cache read, output.
# https://platform.claude.com/docs/en/about-claude/pricing and https://developers.openai.com/api/docs/pricing
PRICES = {
    "Fable 5.2": (8, .2, 40), "Fable 5.1": (10, .25, 50), "Fable 5": (10, 1, 50),
    "Opus 5.6": (4, .2, 20), "Opus 5.5": (4, .2, 20), **dict.fromkeys(("Opus 5", "Opus 4.8", "Opus 4.7", "Opus 4.6", "Opus 4.5"), (5, .5, 25)),
    "Opus 4.1": (15, 1.5, 75), "Opus 4": (15, 1.5, 75),
    "Sonnet 5.6": (2, .1, 10), "Sonnet 5.5": (2, .1, 10), "Sonnet 5": (2, .2, 10), **dict.fromkeys(("Sonnet 4.6", "Sonnet 4.5", "Sonnet 4"), (3, .3, 15)),
    "Haiku 5.5": (.1, .01, .5), "Haiku 4.5": (1, .1, 5),
    "GPT-6.3 Astra": (8, .4, 40), "GPT-6.2 Astra": (8, .4, 40), "GPT-6 Astra": (10, 1, 50),
    "GPT-6.2 Sol": (2, .1, 10), "GPT-6.1 Sol": (2, .1, 10), "GPT-6 Sol": (2, .2, 10), "GPT-5.6 Sol": (5, .5, 30),
    "GPT-6.1 Terra": (1, .05, 5), "GPT-5.6 Terra": (2, .2, 12), "GPT-6 Luna": (.1, .01, .5), "GPT-5.6 Luna": (.2, .02, 1.2),
    "GPT-5.5": (5, .5, 30), "GPT-5.4": (2.5, .25, 15), "GPT-5.4 Mini": (.75, .075, 4.5), "GPT-5.4 Nano": (.2, .02, 1.25),
    "GPT-5.3 Codex": (1.75, .175, 14), "GPT-5.2": (1.75, .175, 14), "GPT-5.1": (1.25, .125, 10),
}
LONG = re.compile(r"GPT-(?:6|5\.[456])(?!.*(?:Mini|Nano))")  # above 272,000 input tokens: input twice, output one and a half times


def list_price(model, plain, cached, out, short_write=0, long_write=0, fast=False):
    """(dollars, dollars if nothing had come from cache), or None for a model without a public price."""
    name = model_name(model)
    if name not in PRICES:
        return None
    p_in, p_cached, p_out = PRICES[name]
    prompt = plain + cached + short_write + long_write
    if name == "Haiku 5.5" and prompt > 100_000:
        p_in, p_cached, p_out = p_in * 5, p_cached * 5, p_out * 5
    elif LONG.match(name) and prompt > 272_000:
        p_in, p_cached, p_out = p_in * 2, p_cached * 2, p_out * 1.5
    if fast:  # OpenAI Fast mode, once called priority
        p_in, p_cached, p_out = (x * (2.5 if name == "GPT-5.5" else 2) for x in (p_in, p_cached, p_out))
    fresh = plain * p_in + short_write * p_in * 1.25 + long_write * p_in * 2
    return (fresh + cached * p_cached + out * p_out) / 1e6, (prompt * p_in + out * p_out) / 1e6


def size(row):
    """The fuller of two copies of a response: more output first, then more of everything."""
    return row[4], row[2] + row[3]


def _claude_usage(path):
    """One entry per response. Claude Code repeats a response on several lines, each with its full usage."""
    seen, tools = {}, {}
    with open(path, "rb") as fh:
        for line in fh:
            if b'"usage"' not in line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get("type") != "assistant" or not isinstance(e.get("message"), dict):
                continue
            m, ts = e["message"], e.get("timestamp")
            u, rid = m.get("usage"), m.get("id")
            if not isinstance(u, dict) or not isinstance(rid, str) or not local(ts):
                continue
            session = f"{e.get('sessionId') or path}/{e.get('agentId') or ''}"
            fresh = count(u, "input_tokens") + count(u, "cache_creation_input_tokens")
            model, cached, out = str(m.get("model") or ""), count(u, "cache_read_input_tokens"), count(u, "output_tokens")
            hour = min(count(u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}, "ephemeral_1h_input_tokens"), count(u, "cache_creation_input_tokens"))
            usd = list_price(model, count(u, "input_tokens"), cached, out, count(u, "cache_creation_input_tokens") - hour, hour)
            row = (ts, model, fresh, cached, out, session, usd)
            if rid not in seen or size(row) >= size(seen[rid]):
                seen[rid] = row
            blocks = m.get("content")
            for j, b in enumerate(blocks if isinstance(blocks, list) else []):
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    tools[str(b.get("id") or f"{rid}:{ts}:{j}")] = (ts, tool_name(b.get("name")))
    return seen, tools


def _codex_usage(path):
    """token_count events carry the last request and a running total; an unchanged total is a repeat.

    A copied log keeps the time of each event, so time and totals together tell a copy from
    another response that happens to have the same size.
    """
    seen, tools, model, prev, session, parent, born, unnamed, fast = {}, {}, "", None, str(path), None, None, collections.Counter(), False
    with open(path, "rb") as fh:
        for line in fh:
            head = line[:260]
            if not (b'"token_count"' in line or b'"thread_settings"' in line or b'_call"' in head or b'"turn_context"' in head or b'"session_meta"' in head):
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            p = e.get("payload") if isinstance(e, dict) else None
            if not isinstance(p, dict):
                continue
            ts, kind = e.get("timestamp"), str(p.get("type") or "")
            if e.get("type") == "session_meta":
                if session == str(path) and p.get("id"):  # a fork lists its parent after itself
                    session, parent, born = str(p["id"]), p.get("forked_from_id"), local(ts)
            elif e.get("type") == "turn_context":
                model = str(p.get("model") or model)
            elif isinstance(p.get("thread_settings"), dict):
                fast = p["thread_settings"].get("service_tier") in ("priority", "fast")
            elif not local(ts):
                continue
            elif kind.endswith("_call"):
                name = p.get("name") or {"local_shell_call": "shell", "web_search_call": "WebSearch"}.get(kind)
                call = p.get("call_id") or p.get("id")
                if not call:  # same place in a copy of this log, so the copy adds nothing
                    unnamed[ts] += 1
                    call = f"{session}:{ts}:{unnamed[ts]}"
                tools[str(call)] = (ts, tool_name(name, p.get("namespace")))
            elif kind == "token_count" and isinstance(p.get("info"), dict):
                total, last = (p["info"].get(k) if isinstance(p["info"].get(k), dict) else {} for k in ("total_token_usage", "last_token_usage"))
                read, cached, out = (count(last, k) for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
                if not read + out:  # a status update, not a response
                    continue
                key = tuple(count(total, k) for k in ("total_tokens", "input_tokens", "output_tokens"))
                if key != prev:
                    # In a fork, whatever is older than the fork itself belongs to its parent.
                    owner = str(parent) if parent and born and local(ts) < born else session
                    fresh, write = max(0, read - cached), count(last, "cache_write_input_tokens")
                    usd = list_price(model, max(0, fresh - write), cached, out, min(write, fresh), fast=fast)
                    seen[(ts, *key, read, out)] = (ts, model, fresh, cached, out, owner, usd)
                prev = key
    return seen, tools


def usage_files():
    # Every folder, whatever the year: a session can be resumed long after the day it started.
    codex = _env_dir("CODEX_HOME", ".codex")
    return {
        "Claude Code": (_claude_usage, sorted((_env_dir("CLAUDE_CONFIG_DIR", ".claude") / "projects").rglob("*.jsonl"))),
        "Codex": (_codex_usage, sorted((codex / "sessions").rglob("*.jsonl")) + sorted((codex / "archived_sessions").rglob("*.jsonl"))),
    }


# Only these names can reach a page. Anything else becomes "MCP" or "Other": a private tool can carry a client's name.
TOOLS = {"Bash": "Shell", "bash": "Shell", "exec_command": "Shell", "shell": "Shell", "shell_command": "Shell", "exec": "Shell", "write_stdin": "Shell",
         "js": "JavaScript", "apply_patch": "Edit", "MultiEdit": "Edit", "NotebookEdit": "Edit", "Task": "Agent", "spawn_agent": "Agent",
         "send_message": "Agent messages", "followup_task": "Agent messages", "SendMessage": "Agent messages", "update_plan": "Plan", "TodoWrite": "Plan",
         "view_image": "Read", "web_search": "WebSearch",
         **{x: x for x in ("Read", "Edit", "Write", "Glob", "Grep", "LS", "WebFetch", "WebSearch", "Agent", "Skill", "ToolSearch", "Monitor", "Artifact")}}
IDLE = {"wait", "wait_agent", "sleep"}  # an agent waiting is not an action


def tool_name(name, namespace=None):
    name = str(name or "")
    if name.startswith("mcp__") or str(namespace or "").startswith("mcp__"):
        return "MCP"
    return None if name in IDLE else TOOLS.get(name, "Other")


CLAUDE = re.compile(r"claude-(?:(opus|sonnet|haiku|fable)-(\d{1,2})(?:-(\d{1,2}))?|(\d)(?:-(\d))?-(opus|sonnet|haiku))(?!\d)")
GPT = re.compile(r"\bgpt-(\d{1,2}(?:\.\d{1,2})?)((?:-(?:sol|terra|luna|astra|codex|mini|nano|max|pro|spark))*)(?![\w.])")
FAMILY = re.compile(r"\b(gemini|glm|qwen|kimi|deepseek|grok|llama|mistral|minimax)", re.I)


def model_name(m):
    """The public name of a known model. A custom name can be private, so it becomes "Other"."""
    c, g, f = CLAUDE.search(m), GPT.search(m), FAMILY.search(m)
    if c:
        return f"{(c[1] or c[6]).capitalize()} " + ".".join(x for x in ((c[2], c[3]) if c[1] else (c[4], c[5])) if x)
    if g:
        return " ".join([f"GPT-{g[1]}"] + [x.capitalize() for x in g[2].split("-") if x])
    return f[1].capitalize() if f else "Other"


def _parse(job):
    agent, fn, path = job
    try:
        return agent, fn(path)
    except OSError:  # deleted or locked while we read
        return agent, ({}, {})


def _parse_all(jobs):
    """Several processes when the system allows them, one otherwise."""
    if len(jobs) > 20:
        try:
            with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, min(5, (os.cpu_count() or 2) - 2))) as pool:
                return list(pool.map(_parse, jobs, chunksize=4))
        except (OSError, ImportError, NotImplementedError, concurrent.futures.process.BrokenProcessPool):
            pass
    return [_parse(j) for j in jobs]


def read_usage(year, only):
    """Merge every log file, then count each response and each tool call once."""
    jobs = [(agent, fn, p) for agent, (fn, files) in usage_files().items() if agent in only for p in files]
    if not jobs:
        return None
    print(f"Reading {len(jobs)} session logs...", file=sys.stderr)
    rows, calls = {}, {}
    for agent, (seen, tools) in _parse_all(jobs):
        for k, r in seen.items():
            old = rows.get((agent, k))
            if old is None or size(r) > size(old):
                rows[agent, k] = r
        for k, c in tools.items():
            calls.setdefault((agent, k), c)
    return summarize_usage(rows, calls, year)


SLOT = 5  # minutes


def summarize_usage(rows, calls, year):
    agents, models, days, slots = {}, collections.defaultdict(collections.Counter), collections.Counter(), collections.defaultdict(set)
    sessions, distinct = set(), set()
    bill, uncached, priced = collections.Counter(), 0, 0
    for (agent, _), (ts, model, fresh, cached, out, session, usd) in rows.items():
        total = fresh + cached + out
        when = local(ts)
        if not total or when is None or when.year != year:
            continue
        a = agents.setdefault(agent, {"fresh": 0, "cached": 0, "out": 0, "months": [0] * 12, "first": when.date().isoformat(), "calls": 0})
        a["fresh"] += fresh; a["cached"] += cached; a["out"] += out
        a["months"][when.month - 1] += total
        a["first"] = min(a["first"], when.date().isoformat())
        name = model_name(model)
        models[name][agent] += total
        if usd:
            bill[name] += usd[0]
            uncached += usd[1]
            priced += total
        distinct.add(name if re.search(r"\d", name) else model)  # private names are counted, never exported
        days[when.date().isoformat()] += total
        sessions.add((agent, session))
        slots[int(when.timestamp()) // (SLOT * 60)].add((agent, session))
    if not agents:
        return None
    tools = collections.Counter()
    for (agent, _), (ts, name) in calls.items():
        when = local(ts)
        if agent in agents and name and when and when.year == year:
            tools[name] += 1
            agents[agent]["calls"] += 1
    crowd = max(slots, key=lambda s: (len(slots[s]), s))
    for a in agents.values():
        a["total"] = a["fresh"] + a["cached"] + a["out"]
    return {
        "agents": agents,
        "total": sum(a["total"] for a in agents.values()),
        **{k: sum(a[k] for a in agents.values()) for k in ("fresh", "cached", "out", "calls")},
        "models": sorted(([m, sum(c.values()), dict(c)] for m, c in models.items()), key=lambda x: (x[0] == "Other", -x[1])),
        "bill": {"items": [[m, round(v, 2)] for m, v in bill.most_common()], "total": round(sum(bill.values()), 2), "uncached": round(uncached, 2), "priced": priced} if priced else None,
        "model_count": len(distinct),
        "tools": tools.most_common(8),
        "peak_day": list(days.most_common(1)[0]),
        "sessions": len(sessions),
        "minutes": sum(len(v) for v in slots.values()) * SLOT,
        "crowd": [len(slots[crowd]), dt.datetime.fromtimestamp(crowd * SLOT * 60).date().isoformat()],
    }


def fill_missing_months(usage, year, prompts):
    """Add to `usage` what Claude Code did before its oldest log. Returns the date of that log if something was added.

    Claude Code deletes old sessions but keeps a summary by model. The summary seems to add up repeated log lines, which
    about doubled the totals where both could be compared, so the truth is between half of it and all of it: we take
    the middle. The days come from the prompt history, which is never deleted. This is an estimate, not a count.
    """
    claude = usage["agents"].get("Claude Code")
    if not claude:
        return False
    first = claude["first"]
    try:
        s = json.loads((_env_dir("CLAUDE_CONFIG_DIR", ".claude") / "stats-cache.json").read_text(encoding="utf-8"))
        before, every, days = collections.Counter(), collections.Counter(), collections.Counter()
        for day in s.get("dailyModelTokens") or []:
            for m, v in day["tokensByModel"].items():
                every[m] += v
                if f"{year}-01-01" <= day["date"] < first:
                    before[m] += v
                    days[day["date"]] += v
        start = max(str(s.get("firstSessionDate"))[:10], f"{year}-01-01")
        dt.date.fromisoformat(start)
        # Models older than the daily list count only when the whole summary falls in the missing period.
        whole = str(s.get("firstSessionDate"))[:4] == str(year) and str(s.get("lastComputedDate")) <= first
        found = collections.defaultdict(lambda: [0, 0, 0, 0])  # fresh input, cache writes, cache reads, output
        for m, u in (s.get("modelUsage") or {}).items():
            share = .75 * (before[m] / every[m] if every[m] else float(whole))
            for i, k in enumerate(("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")):
                found[model_name(m)][i] += round(share * count(u, k))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    added = sum(map(sum, found.values()))
    if not added or start >= first:
        return False
    typed = collections.Counter(w.date().isoformat() for w, _ in prompts if start <= w.date().isoformat() < first)
    weights = typed or days or {start: 1}
    for day, w in weights.items():
        claude["months"][int(day[5:7]) - 1] += added * w / sum(weights.values())
    claude["months"] = [round(x) for x in claude["months"]]
    claude["first"] = start
    models = {m: [m, total, by] for m, total, by in usage["models"]}
    bill = usage["bill"] or {"items": [], "total": 0, "uncached": 0, "priced": 0}
    items = collections.Counter(dict(bill["items"]))
    for name, (plain, write, read, out) in found.items():
        total = plain + write + read + out
        if not total:
            continue
        for a in (usage, claude):
            a["fresh"] += plain + write; a["cached"] += read; a["out"] += out; a["total"] += total
        usage["model_count"] += name not in models
        row = models.setdefault(name, [name, 0, {}])
        row[1] += total
        row[2]["Claude Code"] = row[2].get("Claude Code", 0) + total
        if name in PRICES:  # a sum of many requests: the higher rates for long prompts do not apply
            p_in, p_cached, p_out = PRICES[name]
            items[name] += (plain * p_in + write * p_in * 1.25 + read * p_cached + out * p_out) / 1e6
            bill["uncached"] += ((plain + write + read) * p_in + out * p_out) / 1e6
            bill["priced"] += total
    bill["items"] = [[m, round(v, 2)] for m, v in items.most_common()]
    bill["total"], bill["uncached"] = round(sum(items.values()), 2), round(bill["uncached"], 2)
    usage["bill"] = bill if bill["priced"] else None
    usage["models"] = sorted(models.values(), key=lambda x: (x[0] == "Other", -x[1]))
    return first


SOURCES = {"Claude Code": read_claude, "Codex": read_codex, "Grok": read_grok}


def clean(rows, year, exclude=()):
    """Keep what a person typed: no slash or shell commands, no excluded patterns, no double entries."""
    last, out = {}, []
    for ts, session, text in sorted(((t, str(s), x) for t, s, x in rows if isinstance(x, str)), key=lambda r: r[0]):
        text = re.sub(r"\[(?:Pasted text|Image|\.\.\.Truncated text)[^\]]*\]", " ", text).strip()
        try:
            when = dt.datetime.fromtimestamp(ts)
        except (ValueError, OverflowError, OSError):
            continue
        if not text or when.year != year or text[0] in "/!" or any(p.search(text) for p in exclude):
            continue
        if ts - last.get((session, text), ts - 5) < 5:
            continue
        last[session, text] = ts
        out.append((when, text))
    return out


BINS = [(1, 1), (2, 5), (6, 10), (11, 20), (21, 50), (51, 100), (101, None)]


def summarize(messages):
    typed = [(w, t) for w, t in messages if len(t) <= PASTE_CHARS]
    lengths = [len(t.split()) for _, t in typed]
    hist = [sum(1 for n in lengths if lo <= n and (hi is None or n <= hi)) for lo, hi in BINS]
    by_month = collections.defaultdict(list)
    for (w, _), n in zip(typed, lengths):
        by_month[w.month].append(n)
    return {
        "messages": len(messages),
        "days": len({w.date() for w, _ in messages}),
        "median_words": statistics.median(lengths) if lengths else None,
        "length_hist": hist,
        "phrases": {k: sum(1 for _, t in typed if p.search(t)) for k, p in PHRASES.items()},
        "months": [sum(1 for w, _ in messages if w.month == m) for m in range(1, 13)],
        "month_median": [statistics.median(by_month[m]) if len(by_month[m]) >= 20 else None for m in range(1, 13)],
    }


def build(data, year, usage=None):
    everything = sorted((m for v in data.values() for m in v), key=lambda m: m[0])
    if not everything:  # some editors keep session logs but no prompt history
        if not usage:
            return None
        day = min(a["first"] for a in usage["agents"].values())
        return {"year": year, "usage": usage, "first": day, "last": day, "span": 1, "total": summarize([]), "agents": {},
                "hours": [0] * 24, "calendar": {}, "streak": 0, "busiest": [day, 0]}
    per_day = collections.Counter(w.date() for w, _ in everything)
    first, last = everything[0][0].date(), everything[-1][0].date()
    streak = best = 0
    day = first
    while day <= last:
        streak = streak + 1 if per_day[day] else 0
        best = max(best, streak)
        day += dt.timedelta(1)
    busiest = max(per_day, key=lambda d: (per_day[d], d))
    return {
        "year": year, "usage": usage,
        "first": first.isoformat(), "last": last.isoformat(), "span": (last - first).days + 1,
        "total": summarize(everything),
        "agents": {k: summarize(v) for k, v in data.items() if v},
        "hours": [sum(1 for w, _ in everything if w.hour == h) for h in range(24)],
        "calendar": {d.isoformat(): n for d, n in sorted(per_day.items())},
        "streak": best,
        "busiest": [busiest.isoformat(), per_day[busiest]],
    }


def card_data(s):
    """Only what the card prints: people may share the HTML too."""
    pick = lambda d, *keys: {k: d[k] for k in keys}
    u = s["usage"]
    return {**pick(s, "year"), "total": pick(s["total"], "messages"),
            "agents": {k: pick(a, "messages") for k, a in s["agents"].items()},
            "usage": u and {**pick(u, "calls", "minutes"), "filled": u.get("filled", False), "agents": {k: pick(a, "total", "first") for k, a in u["agents"].items()}}}


def render(template, stats, lang, name):
    if template == "card.html":
        stats = card_data(stats)
    font = base64.b64encode((ROOT / "web" / "bricolage.woff2").read_bytes()).decode()
    payload = json.dumps({**stats, "lang": lang, "name": name}, ensure_ascii=False).replace("<", "\\u003c")
    html = (ROOT / "web" / template).read_text(encoding="utf-8")
    shared = (ROOT / "web" / "shared.js").read_text(encoding="utf-8")
    base = (ROOT / "web" / "base.css").read_text(encoding="utf-8").replace("{{FONT}}", font)
    charts = [(ROOT / "web" / f"charts.{x}").read_text(encoding="utf-8") for x in ("css", "js")]
    html = html.replace("/*{{CHARTS_CSS}}*/", charts[0]).replace("/*{{CHARTS}}*/", charts[1])
    return html.replace("/*{{BASE}}*/", base).replace("/*{{SHARED}}*/", shared).replace("{{LANG}}", lang).replace('"{{DATA}}"', payload)


def find_chrome():
    paths = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if os.environ.get(var):
            paths += [os.path.join(os.environ[var], *p) for p in (("Google", "Chrome", "Application", "chrome.exe"), ("Chromium", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe"))]
    names = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge", "microsoft-edge", "microsoft-edge-stable"]
    return next((p for p in paths if os.path.exists(p)), None) or next((shutil.which(n) for n in names if shutil.which(n)), None)


def browse(out, args, page=None, html=None):
    """Open a page in a headless browser that writes one file, and return that file's bytes."""
    chrome = find_chrome()
    if not chrome:
        return b""
    profile = tempfile.mkdtemp(prefix="chrome-", dir=out.resolve().parent)  # a snap Chromium cannot see /tmp
    made = Path(profile) / out.name
    try:
        if html is not None:
            page = Path(profile) / "page.html"
            page.write_text(html, encoding="utf-8")
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={profile}",
               "--virtual-time-budget=4000", *(a.replace("OUT", str(made)) for a in args), page.resolve().as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")  # Chrome refuses to start as root otherwise, as in a container
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
        except (OSError, subprocess.TimeoutExpired):
            pass
        return made.read_bytes() if made.exists() else b""
    finally:
        shutil.rmtree(profile, ignore_errors=True)  # Windows may still hold a file for a moment


def screenshot(page, png, width, height, scale=2):
    data = browse(png, [f"--force-device-scale-factor={scale}", f"--window-size={width},{height}", "--screenshot=OUT"], page)
    whole = data[:8] == b"\x89PNG\r\n\x1a\n" and b"IDAT" in data and data[-8:-4] == b"IEND"
    if not whole or struct.unpack(">II", data[16:24]) != (width * scale, height * scale):
        return False
    png.write_bytes(data)
    return True


def print_pdf(html, pdf):
    data = browse(pdf, ["--no-pdf-header-footer", "--print-to-pdf=OUT"], html=html)
    if data[:5] != b"%PDF-" or b"%%EOF" not in data[-32:]:
        return False
    pdf.write_bytes(data)
    return True


def demo(year):
    """Invented numbers, to see the pages without any log."""
    R, start = random.Random(7), dt.datetime(year, 2, 2)
    words = ["ok", "ok go", "why did this fail?", "thanks", "no, keep the old layout", "I like it, ship it", "add a test for the empty case and run the suite again", "hmm", "sorry, wrong file"]
    data, rows, calls = {"Claude Code": [], "Codex": []}, {}, {}
    tools = ["Bash", "Read", "Edit", "Bash", "Grep", "Write", "mcp__demo__query", "Agent"]
    for d in range(300):
        when = start + dt.timedelta(d)
        if when.year != year or (when.weekday() > 4 and R.random() < .7):
            continue
        for agent, model, share in (("Claude Code", "claude-opus-5-6" if d > 200 else "claude-sonnet-5-6", 1), ("Codex", "gpt-6.2-sol", .45)):
            for i in range(int(R.randint(4, 30) * share)):
                at = when.replace(hour=min(23, max(0, int(R.gauss(15, 4)))), minute=R.randrange(60))
                data[agent].append((at, R.choice(words)))
                key, ts = (agent, f"{d}-{i}"), at.astimezone().isoformat()
                cached = int(R.randint(100_000, 2_400_000) * (1 + d / 100))
                rows[key] = (ts, model, cached // 28, cached, cached // 240, f"{d}-{i % 6}", list_price(model, cached // 28, cached, cached // 240))
                for c in range(R.randint(1, 9)):
                    calls[agent, f"{d}-{i}-{c}"] = (ts, tool_name(R.choice(tools)))
    return build({k: sorted(v) for k, v in data.items()}, year, summarize_usage(rows, calls, year))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not know every character of a path
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=dt.date.today().year)
    ap.add_argument("--lang", choices=["en", "it"], default="en")
    ap.add_argument("--name", default="", help="name to print on the card")
    ap.add_argument("--only", default="claude,codex,grok", help="agents to include, comma separated: claude,codex,grok")
    ap.add_argument("--exclude", action="append", default=[], metavar="REGEX", help="drop matching messages, e.g. prompts sent by your own scripts")
    ap.add_argument("--out", type=Path, default=Path("wrapped"))
    ap.add_argument("--no-open", action="store_true", help="do not open the report in the browser")
    ap.add_argument("--demo", action="store_true", help="use invented numbers instead of your logs")
    a = ap.parse_args(argv)
    try:
        exclude = [re.compile(x, re.I) for x in a.exclude]
    except re.error as e:
        ap.error(f"--exclude is not a valid regular expression: {e}")
    keys = {"claude": "Claude Code", "codex": "Codex", "grok": "Grok"}
    unknown = [x for x in a.only.split(",") if x.strip() not in keys]
    if unknown:
        ap.error(f"--only does not know {', '.join(unknown)}")
    only = {keys[x.strip()] for x in a.only.split(",")}
    if a.demo:
        stats = demo(a.year)
    else:
        data = {k: clean(read(), a.year, exclude) for k, read in SOURCES.items() if k in only}
        usage = read_usage(a.year, only)
        if usage:
            usage["filled"] = fill_missing_months(usage, a.year, data.get("Claude Code", []))
        stats = build(data, a.year, usage)
    if not stats:
        sys.exit(f"Nothing found for {a.year}. Looked for Claude Code, Codex and Grok history in your home folder.")
    a.out.mkdir(parents=True, exist_ok=True)
    report, card, png, pdf = (a.out / x for x in ("report.html", "card.html", "card.png", "carousel.pdf"))
    report.write_text(render("report.html", stats, a.lang, a.name), encoding="utf-8")
    card.write_text(render("card.html", stats, a.lang, a.name), encoding="utf-8")
    for old in (png, pdf):
        old.unlink(missing_ok=True)
    made = screenshot(card, png, 1080, 1350)
    slides = print_pdf(render("carousel.html", stats, a.lang, a.name), pdf)
    used = (stats["usage"] or {}).get("agents") or {}
    for k in {**stats["agents"], **used}:
        u, sent = used.get(k), stats["agents"].get(k, {}).get("messages", 0)
        print(f"{k:12} {sent:>6} messages" + (f"  {u['total'] / 1e9:8.2f}B tokens since {u['first']}" if u else ""))
    if used and stats["usage"].get("filled"):
        print(f"\nClaude Code tokens and costs before {stats['usage']['filled']} are an estimate, from the summary Claude Code keeps. The rest is counted from the logs.")
    print(f"\nReport: {report}")
    why = "the browser could not make the PNG" if find_chrome() else "install Chrome to get a PNG"
    print(f"Card:   {png}" if made else f"Card:   {card}  ({why})")
    if slides:
        print(f"Slides: {pdf}")
    if not a.no_open:
        webbrowser.open(report.resolve().as_uri())


if __name__ == "__main__":
    main()
