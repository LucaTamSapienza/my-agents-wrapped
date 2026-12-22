#!/usr/bin/env python3
"""ok-wrapped: your year with coding agents, from the logs already on this computer.

Reads what Claude Code, Codex and Grok keep locally: tokens, models, tool calls and
prompt history. Writes a report and a shareable card. Standard library only, no network.
"""
import argparse, base64, collections, concurrent.futures, datetime as dt, json, os, re, shutil, statistics, subprocess, sys, tempfile, webbrowser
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
            try:
                ts = dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", r["timestamp"]).replace("Z", "+00:00")).timestamp()
            except (KeyError, TypeError, ValueError):
                continue
            yield ts, r.get("session_id"), r.get("prompt")


def _claude_usage(path):
    """One entry per response. Claude Code repeats a response on several lines, each with its full usage."""
    seen, tools = {}, {}
    with open(path, "rb") as fh:
        for line in fh:
            if b'"usage"' not in line:
                continue
            try:
                e = json.loads(line)
                m = e["message"]
                u, rid, ts = m["usage"], m["id"], e["timestamp"]
            except (ValueError, KeyError, TypeError):
                continue
            if e.get("type") != "assistant" or not u:
                continue
            out = u.get("output_tokens") or 0
            if rid not in seen or out >= seen[rid][4]:
                fresh = (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                seen[rid] = (ts, m.get("model") or "", fresh, u.get("cache_read_input_tokens") or 0, out)
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    tools[b.get("id")] = (ts, b.get("name") or "")
    return str(path), seen, tools


def _codex_usage(path):
    """token_count events carry the last request and a running total; an unchanged total is a repeat."""
    seen, tools, model, prev = {}, {}, "", None
    with open(path, "rb") as fh:
        for line in fh:
            count, call = b'"token_count"' in line, b'_call"' in line[:220]
            if not (count or call or b'"turn_context"' in line[:220]):
                continue
            try:
                e = json.loads(line)
                p, ts = e["payload"], e["timestamp"]
            except (ValueError, KeyError, TypeError):
                continue
            if e.get("type") == "turn_context":
                model = p.get("model") or model
            elif p.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
                tools[p.get("call_id")] = (ts, p.get("name") or "shell")
            elif p.get("type") == "token_count" and p.get("info"):
                total, last = p["info"].get("total_token_usage") or {}, p["info"].get("last_token_usage") or {}
                key = (total.get("total_tokens"), total.get("input_tokens"), total.get("output_tokens"), last.get("total_tokens"))
                if key != prev:
                    cached = last.get("cached_input_tokens") or 0
                    seen[key] = (ts, model, max(0, (last.get("input_tokens") or 0) - cached), cached, last.get("output_tokens") or 0)
                prev = key
    return str(path), seen, tools


def usage_files(year):
    codex = _env_dir("CODEX_HOME", ".codex")
    return {
        "Claude Code": (_claude_usage, list((_env_dir("CLAUDE_CONFIG_DIR", ".claude") / "projects").rglob("*.jsonl"))),
        # A session file sits under the day it started, so one opened in December can run into this year.
        "Codex": (_codex_usage, [p for y in (year - 1, year) for p in (codex / "sessions" / str(y)).rglob("*.jsonl")] + list((codex / "archived_sessions").rglob("*.jsonl"))),
    }


def tool_name(name):
    if name.startswith("mcp__"):
        return "MCP"  # server names can reveal clients and projects
    return {"Bash": "Shell", "exec_command": "Shell", "shell": "Shell", "shell_command": "Shell", "exec": "Shell", "js": "JavaScript", "apply_patch": "Edit", "MultiEdit": "Edit", "Task": "Agent", "spawn_agent": "Agent"}.get(name, name)


IDLE = {"wait", "wait_agent", "sleep"}  # an agent waiting is not an action


def model_name(m):
    m = re.sub(r"-\d{8}$", "", m)
    if m.startswith("claude-"):
        w = m[7:].split("-")
        return " ".join([x.capitalize() for x in w if not x.isdigit()] + [".".join(x for x in w if x.isdigit())]).strip()
    if m.startswith("gpt-"):
        v, *rest = m[4:].split("-")
        return " ".join([f"GPT-{v}"] + [x.capitalize() for x in rest])
    return m or "?"


def read_usage(year, only):
    """Merge every log file, then count each response and each tool call once."""
    jobs = [(agent, fn, p) for agent, (fn, files) in usage_files(year).items() if agent in only for p in files]
    if not jobs:
        return None
    print(f"Reading {len(jobs)} session logs...", file=sys.stderr)
    rows, calls = {}, {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, min(5, (os.cpu_count() or 2) - 2))) as pool:
        futures = {pool.submit(fn, p): agent for agent, fn, p in jobs}
        for f in concurrent.futures.as_completed(futures):
            try:
                path, seen, tools = f.result()
            except OSError:
                continue
            agent = futures[f]
            for k, r in seen.items():
                old = rows.get((agent, k))
                if old is None or r[4] > old[4]:
                    rows[agent, k] = (*r, path)
            for k, c in tools.items():
                calls.setdefault((agent, k), c)
    return summarize_usage(rows, calls, year)


def local(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()


SLOT = 5  # minutes


def summarize_usage(rows, calls, year):
    agents, models, days, slots = {}, collections.Counter(), collections.Counter(), collections.defaultdict(set)
    owner, sessions = {}, collections.Counter()
    for (agent, _), (ts, model, fresh, cached, out, path) in rows.items():
        total = fresh + cached + out
        when = local(ts)
        if not total or when.year != year:
            continue
        a = agents.setdefault(agent, {"fresh": 0, "cached": 0, "out": 0, "months": [0] * 12, "first": when.date().isoformat(), "calls": 0})
        a["fresh"] += fresh; a["cached"] += cached; a["out"] += out
        a["months"][when.month - 1] += total
        a["first"] = min(a["first"], when.date().isoformat())
        name = model_name(model)
        models[name] += total; owner[name] = agent
        days[when.date().isoformat()] += total
        sessions[path] += total
        slots[int(when.timestamp()) // (SLOT * 60)].add(path)
    if not agents:
        return None
    tools = collections.Counter()
    for (agent, _), (ts, name) in calls.items():
        if agent in agents and name not in IDLE and local(ts).year == year:
            tools[tool_name(name)] += 1
            agents[agent]["calls"] += 1
    crowd = max(slots, key=lambda s: (len(slots[s]), s))
    for a in agents.values():
        a["total"] = a["fresh"] + a["cached"] + a["out"]
    return {
        "agents": agents,
        "total": sum(a["total"] for a in agents.values()),
        **{k: sum(a[k] for a in agents.values()) for k in ("fresh", "cached", "out", "calls")},
        "models": [[m, v, owner[m]] for m, v in models.most_common()],
        "tools": tools.most_common(8),
        "peak_day": list(days.most_common(1)[0]),
        "sessions": len(sessions),
        "hours": round(sum(len(v) for v in slots.values()) * SLOT / 60),
        "crowd": [len(slots[crowd]), dt.datetime.fromtimestamp(crowd * SLOT * 60).date().isoformat()],
    }


SOURCES = {"Claude Code": read_claude, "Codex": read_codex, "Grok": read_grok}


def clean(rows, year, exclude=()):
    """Keep what a person typed: no slash or shell commands, no excluded patterns, no double entries."""
    last, out = {}, []
    for ts, session, text in sorted(((t, str(s), x) for t, s, x in rows if isinstance(x, str)), key=lambda r: r[0]):
        text = re.sub(r"\[(?:Pasted text|Image|\.\.\.Truncated text)[^\]]*\]", " ", text).strip()
        when = dt.datetime.fromtimestamp(ts)
        if not text or when.year != year or text[0] in "/!" or any(p.search(text) for p in exclude):
            continue
        prev = last.get(session)
        last[session] = (text, ts)
        if prev and prev[0] == text and ts - prev[1] < 5:
            continue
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
        "median_words": statistics.median(lengths) if lengths else 0,
        "length_hist": hist,
        "phrases": {k: sum(1 for _, t in typed if p.search(t)) for k, p in PHRASES.items()},
        "months": [sum(1 for w, _ in messages if w.month == m) for m in range(1, 13)],
        "month_median": [statistics.median(by_month[m]) if len(by_month[m]) >= 20 else None for m in range(1, 13)],
    }


def build(data, year, usage=None):
    everything = sorted((m for v in data.values() for m in v), key=lambda m: m[0])
    if not everything:
        return None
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


def render(template, stats, lang, name):
    font = base64.b64encode((ROOT / "web" / "bricolage.woff2").read_bytes()).decode()
    payload = json.dumps({**stats, "lang": lang, "name": name}, ensure_ascii=False).replace("<", "\\u003c")
    html = (ROOT / "web" / template).read_text(encoding="utf-8")
    shared = (ROOT / "web" / "shared.js").read_text(encoding="utf-8")
    base = (ROOT / "web" / "base.css").read_text(encoding="utf-8").replace("{{FONT}}", font)
    return html.replace("/*{{BASE}}*/", base).replace("/*{{SHARED}}*/", shared).replace("{{LANG}}", lang).replace('"{{DATA}}"', payload)


def find_chrome():
    paths = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    names = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"]
    return next((p for p in paths if os.path.exists(p)), None) or next((shutil.which(n) for n in names if shutil.which(n)), None)


def screenshot(page, png, width, height, scale=2):
    chrome = find_chrome()
    if not chrome:
        return False
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={profile}",
               f"--force-device-scale-factor={scale}", f"--window-size={width},{height}", "--virtual-time-budget=4000",
               f"--screenshot={png}", page.resolve().as_uri()]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
        except subprocess.TimeoutExpired:
            pass
    return png.exists()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=dt.date.today().year)
    ap.add_argument("--lang", choices=["en", "it"], default="en")
    ap.add_argument("--name", default="", help="name to print on the card")
    ap.add_argument("--only", default="claude,codex,grok", help="agents to include, comma separated: claude,codex,grok")
    ap.add_argument("--exclude", action="append", default=[], metavar="REGEX", help="drop matching messages, e.g. prompts sent by your own scripts")
    ap.add_argument("--out", type=Path, default=Path("wrapped"))
    ap.add_argument("--no-open", action="store_true")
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
    data = {k: clean(read(), a.year, exclude) for k, read in SOURCES.items() if k in only}
    stats = build(data, a.year, read_usage(a.year, only))
    if not stats:
        sys.exit(f"No prompts found for {a.year}. Looked for Claude Code, Codex and Grok history in your home folder.")
    a.out.mkdir(parents=True, exist_ok=True)
    report, card, png = a.out / "report.html", a.out / "card.html", a.out / "card.png"
    report.write_text(render("report.html", stats, a.lang, a.name), encoding="utf-8")
    card.write_text(render("card.html", stats, a.lang, a.name), encoding="utf-8")
    png.unlink(missing_ok=True)
    made = screenshot(card, png, 1080, 1350)
    for k, v in stats["agents"].items():
        u = ((stats["usage"] or {}).get("agents") or {}).get(k)
        print(f"{k:12} {v['messages']:>6} messages" + (f"  {u['total'] / 1e9:8.2f}B tokens since {u['first']}" if u else ""))
    print(f"\nReport: {report}")
    print(f"Card:   {png if made else str(card) + '  (install Chrome to get a PNG)'}")
    if not a.no_open:
        webbrowser.open(report.resolve().as_uri())


if __name__ == "__main__":
    main()
