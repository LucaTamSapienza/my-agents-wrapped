#!/usr/bin/env python3
"""ok-wrapped: a year-in-review of how you talk to your coding agents.

Reads the prompt history that Claude Code, Codex and Grok keep on this computer
and writes a private report plus a shareable card. Standard library only, no network.
"""
import argparse, base64, collections, datetime as dt, json, os, re, shutil, statistics, subprocess, sys, tempfile, unicodedata, webbrowser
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

STOP = set("""a ad ai al alla alle allo anche ancora avere aver che chi ci cioè col come con così cosa cose cui da dai dal dalla dalle
dei del della delle dello di dopo dove due e ed era essere fa fai far fare fatto fino fra gli ha hai hanno ho i il in infatti io la le lei li lo
loro lui ma me meno mi mia mio molto ne nei nel nella nelle noi non nostro o ogni per perché perche però più po poi prima proprio può puoi qua qual
quale quali quando quanto quella quelle quelli quello questa queste questi questo qui quindi sara sarà se sei sempre senza si sia siamo sono sta
stai sto stato su sua sul sulla sulle suo te ti tra tu tua tuo tutta tutte tutti tutto un una uno va vai vi voglio vorrei adesso ora allora
già magari solo invece bene okay ok fosse abbiamo devi deve devo dobbiamo dato altro altri altra altre alcune alcuni stesso sotto sopra
the and for that this with you your are was were have has had not but can could would should will just from they them then than there here
what when where which who how why all any our out its it's i'm don't into about also like make want need use using get got let
been being does did doing done some more most other only over very same too each because after before now one two""".split())
STOP |= {"dell", "nell", "sull", "dall", "all", "quell", "quest", "tutt", "com", "http", "https", "www", "image", "pasted", "text", "lines", "is", "to", "of", "it", "on", "as", "an", "be", "we", "my", "so", "or", "if", "do", "at", "by", "no", "sì", "yes"}
STOP |= set("""qualcosa posso possiamo dentro fuori dici dire mai volta volte faccio secondo parte serve forse oltre quanti ogni circa
sembra vedi vedere andare avanti comunque praticamente quindi insomma diciamo cioe penso credo pensi abbia deve sapere capire
didn't doesn't isn't can't think know see one thing things way really still even something""".split())


def fold(word):
    """perché, perchè and perche are the same word."""
    return "".join(c for c in unicodedata.normalize("NFD", word.lower().replace("’", "'")) if not unicodedata.combining(c))


STOP = {fold(w) for w in STOP}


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


def words(text):
    text = re.sub(r"https?://\S+|\S*[/\\@_]\S*|`[^`]*`", " ", text)
    return re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text)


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


def build(data, year):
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
    vocab, spelling = collections.Counter(), collections.defaultdict(collections.Counter)
    for _, t in everything:
        if len(t) <= PASTE_CHARS:
            seen = {}
            for w in words(t):
                seen.setdefault(fold(w), w.lower())
            vocab.update(seen.keys())  # messages containing the word, not occurrences
            for k, w in seen.items():
                spelling[k][w] += 1
    top = [(spelling[w].most_common(1)[0][0], n) for w, n in vocab.most_common(600) if len(w) > 2 and w not in STOP and w.split("'")[0] not in STOP][:40]
    busiest = max(per_day, key=lambda d: (per_day[d], d))
    return {
        "year": year,
        "first": first.isoformat(), "last": last.isoformat(), "span": (last - first).days + 1,
        "total": summarize(everything),
        "agents": {k: summarize(v) for k, v in data.items() if v},
        "hours": [sum(1 for w, _ in everything if w.hour == h) for h in range(24)],
        "calendar": {d.isoformat(): n for d, n in sorted(per_day.items())},
        "streak": best,
        "busiest": [busiest.isoformat(), per_day[busiest]],
        "top_words": top,
    }


def render(template, stats, lang, name):
    font = base64.b64encode((ROOT / "web" / "bricolage.woff2").read_bytes()).decode()
    if template == "card.html":  # the card never receives your own words
        stats = {k: v for k, v in stats.items() if k != "top_words"}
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
    ap.add_argument("--exclude", action="append", default=[], metavar="REGEX", help="drop matching messages, e.g. prompts sent by your own scripts")
    ap.add_argument("--out", type=Path, default=Path("wrapped"))
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args(argv)
    try:
        exclude = [re.compile(x, re.I) for x in a.exclude]
    except re.error as e:
        ap.error(f"--exclude is not a valid regular expression: {e}")
    data = {k: clean(read(), a.year, exclude) for k, read in SOURCES.items()}
    stats = build(data, a.year)
    if not stats:
        sys.exit(f"No prompts found for {a.year}. Looked for Claude Code, Codex and Grok history in your home folder.")
    a.out.mkdir(parents=True, exist_ok=True)
    report, card, png = a.out / "report.html", a.out / "card.html", a.out / "card.png"
    report.write_text(render("report.html", stats, a.lang, a.name), encoding="utf-8")
    card.write_text(render("card.html", stats, a.lang, a.name), encoding="utf-8")
    png.unlink(missing_ok=True)
    made = screenshot(card, png, 1080, 1350)
    for k, v in stats["agents"].items():
        print(f"{k:12} {v['messages']:>6} messages")
    print(f"\nReport (private): {report}")
    print(f"Card (to share):  {png if made else str(card) + '  (install Chrome to get a PNG)'}")
    if not a.no_open:
        webbrowser.open(report.resolve().as_uri())


if __name__ == "__main__":
    main()
