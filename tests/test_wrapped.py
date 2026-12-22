import datetime as dt, html, json, os, re, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import wrapped as ok

T0 = dt.datetime(2026, 3, 1, 10).timestamp()


def msgs(*texts):
    return ok.clean([(T0 + i * 60, "s", t) for i, t in enumerate(texts)], 2026)


class Counting(unittest.TestCase):
    def phrases(self, *texts):
        return ok.summarize(msgs(*texts))["phrases"]

    def test_messages_not_occurrences(self):
        self.assertEqual(self.phrases("ok ok ok", "Okay, go", "token book")["ok"], 2)

    def test_dislike_is_not_like(self):
        p = self.phrases("non mi piace", "mi piace", "I don't like it", "i like it")
        self.assertEqual((p["like"], p["dislike"]), (2, 2))

    def test_no_and_hmm_only_open_a_message(self):
        p = self.phrases("no, rifai", "there is no file", "mh", "mh non so")
        self.assertEqual((p["no"], p["hmm"]), (1, 2))

    def test_pastes_count_as_messages_only(self):
        s = ok.summarize(msgs("ok " * 600, "ok"))
        self.assertEqual((s["messages"], s["phrases"]["ok"], sum(s["length_hist"])), (2, 1, 1))


class Cleaning(unittest.TestCase):
    def test_commands_placeholders_and_other_years(self):
        old = dt.datetime(2025, 3, 1).timestamp()
        rows = [(T0, "s", "/clear"), (T0, "s", "!ls"), (T0, "s", "[Pasted text #1 +20 lines]"), (T0, "s", "fix [Image #1]"), (old, "s", "ok"), (T0, "s", None)]
        self.assertEqual([t for _, t in ok.clean(rows, 2026)], ["fix"])

    def test_double_entry_dropped_but_repeats_kept(self):
        rows = [(T0, "s", "ok"), (T0 + 1, "s", "ok"), (T0 + 60, "s", "ok")]
        self.assertEqual(len(ok.clean(rows, 2026)), 2)

    def test_double_entry_is_per_text_and_from_the_last_kept(self):
        self.assertEqual(len(ok.clean([(T0, "s", "a"), (T0 + 1, "s", "b"), (T0 + 2, "s", "a")], 2026)), 2)
        self.assertEqual(len(ok.clean([(T0, "s", "a"), (T0 + 4, "s", "a"), (T0 + 8, "s", "a")], 2026)), 2)

    def test_exclude(self):
        self.assertEqual(ok.clean([(T0, "s", "[bot] go")], 2026, [re.compile(r"^\[bot\]")]), [])


class Output(unittest.TestCase):
    def test_pages_never_contain_your_words(self):
        s = ok.build({"Codex": msgs("secretclient ok", "secretclient </script><b>x")}, 2026)
        for page in ("card.html", "report.html", "carousel.html"):
            page_html = ok.render(page, s, "en", "</script><img>")
            self.assertNotIn("secretclient", page_html)
            self.assertNotIn("</script><img>", page_html)

    def test_pages_load_nothing_and_link_only_the_source(self):
        s = ok.demo(2026)
        for page in ("card.html", "report.html", "carousel.html"):
            page_html = ok.render(page, s, "en", "")
            self.assertEqual(set(re.findall(r"https?://[^\s\"'`<]+", page_html)), {"https://tokenmaxxer.xyz/blog/state-of-ai-coding-2026"} | (
                {"https://platform.claude.com/docs/en/about-claude/pricing", "https://developers.openai.com/api/docs/pricing"} if page != "card.html" else set()) | ({"https://github.com/LucaTamSapienza/my-agents-wrapped,"} if page == "carousel.html" else set()))
            self.assertIsNone(re.search(r"<(?:script|img|iframe|link)[^>]+(?:src|href)=|url\((?!data:)|\bfetch\(|XMLHttpRequest|sendBeacon", page_html))
        self.assertIn("default-src 'none'", ok.render("report.html", s, "en", ""))

    def test_demo_is_stable_and_complete(self):
        a = ok.demo(2026)
        self.assertEqual(a["usage"]["total"], ok.demo(2026)["usage"]["total"])
        self.assertEqual(sum(a["usage"]["agents"]["Codex"]["months"]), a["usage"]["agents"]["Codex"]["total"])

    def test_tokens_without_prompt_history(self):
        s = ok.build({"Claude Code": []}, 2026, ok.demo(2026)["usage"])
        self.assertEqual((s["total"]["messages"], s["agents"]), (0, {}))
        self.assertIsNone(ok.build({"Claude Code": []}, 2026))

    def test_demo_run_writes_pages(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ok, "find_chrome", return_value=None), mock.patch("builtins.print"):
            out = Path(d) / "with space è"
            ok.main(["--demo", "--no-open", "--out", str(out), "--name", "Zoë"])
            self.assertIn("Zoë", (out / "report.html").read_text(encoding="utf-8"))

    def test_readers(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); g = home / ".grok/sessions/x"; g.mkdir(parents=True)
            (home / "history.jsonl").write_text('broken\n' + json.dumps({"timestamp": T0 * 1000, "sessionId": "a", "display": "ok", "ts": T0, "text": "hi"}) + "\n", encoding="utf-8")
            (g / "prompt_history.jsonl").write_text(json.dumps({"timestamp": "2026-12-08T00:46:14.531064Z", "prompt": "yo", "is_bash": False}) + "\n")
            with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": d, "CODEX_HOME": d}), mock.patch.object(Path, "home", return_value=home):
                self.assertEqual([[r[2] for r in f()] for f in ok.SOURCES.values()], [["ok"], ["hi"], ["yo"]])


def lines(path, rows):
    path.write_text("not json\n" + "\n".join(json.dumps(r) for r in rows) + "\n")
    return path


class Usage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.dir = Path(d.name)

    def test_claude_response_on_many_lines_counts_once(self):
        def row(rid, out, tool):
            return {"type": "assistant", "timestamp": "2026-12-01T10:00:00Z", "message": {"id": rid, "model": "claude-opus-5-6",
                    "usage": {"input_tokens": 5, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": out},
                    "content": [{"type": "tool_use", "id": tool, "name": "mcp__client__query"}]}}
        seen, tools = ok._claude_usage(lines(self.dir / "a.jsonl", [row("m1", 1, "t1"), row("m1", 7, "t2"), row("m2", 3, "t2")]))
        u = ok.summarize_usage({("Claude Code", k): r for k, r in seen.items()}, {("Claude Code", k): c for k, c in tools.items()}, 2026)
        self.assertEqual((u["fresh"], u["cached"], u["out"], u["calls"]), (30, 200, 10, 2))
        self.assertEqual(u["tools"], [("MCP", 2)])  # server names stay out
        self.assertEqual(u["models"][0][:2], ["Opus 5.6", 240])

    def test_codex_repeated_totals_count_once_and_waits_are_not_actions(self):
        def count(total, inp, cached, out):
            return {"timestamp": "2026-12-01T10:00:00Z", "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"total_tokens": total}, "last_token_usage": {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}}
        def call(i, name):
            return {"timestamp": "2026-12-01T10:00:00Z", "type": "response_item", "payload": {"type": "function_call", "call_id": i, "name": name}}
        ctx = {"timestamp": "2026-12-01T10:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.2-sol"}}
        seen, tools = ok._codex_usage(lines(self.dir / "b.jsonl", [ctx, count(110, 100, 80, 10), count(110, 100, 80, 10), count(230, 115, 100, 5), call("c1", "exec"), call("c2", "wait")]))
        u = ok.summarize_usage({("Codex", k): r for k, r in seen.items()}, {("Codex", k): c for k, c in tools.items()}, 2026)
        self.assertEqual((u["fresh"], u["cached"], u["out"], u["calls"]), (35, 180, 15, 1))
        self.assertEqual(u["models"][0][0], "GPT-6.2 Sol")

    def test_unreadable_timestamps_are_skipped(self):
        good = ("2026-06-01T10:00:00.123456789Z", "gpt-5", 1, 1, 1, "f", None)
        u = ok.summarize_usage({("Codex", 1): good, ("Codex", 2): ("soon", *good[1:]), ("Codex", 3): (None, *good[1:])}, {("Codex", 1): ("?", "Shell")}, 2026)
        self.assertEqual((u["total"], u["calls"]), (3, 0))

    def test_one_process_when_the_system_refuses_more(self):
        jobs = [("Codex", ok._codex_usage, self.dir / "missing.jsonl")] * 30
        with mock.patch.object(ok.concurrent.futures, "ProcessPoolExecutor", side_effect=OSError):
            self.assertEqual(len(ok._parse_all(jobs)), 30)

    def test_timestamps_with_any_number_of_decimals(self):
        for d in range(10):
            self.assertIsNotNone(ok.local("2026-06-01T10:00:00" + ("." + "123456789"[:d] if d else "") + "Z"), d)

    def codex(self, name, sid, rows, model="gpt-6.2-sol", folder="sessions/2026/12/01"):
        """rows: (time, running total, input, output) or a payload."""
        d = self.dir / folder; d.mkdir(parents=True, exist_ok=True)
        out = [{"timestamp": "2026-12-01T10:00:00Z", "type": "session_meta", "payload": {"id": sid}},
               {"timestamp": "2026-12-01T10:00:00Z", "type": "turn_context", "payload": {"model": model}}]
        for r in rows:
            if isinstance(r, dict):
                out.append({"timestamp": "2026-12-01T10:00:00Z", "type": "response_item", "payload": r})
            else:
                t, total, i, o = r
                out.append({"timestamp": t, "type": "event_msg", "payload": {"type": "token_count", "info": {
                    "total_token_usage": {"total_tokens": total}, "last_token_usage": {"input_tokens": i, "output_tokens": o, "total_tokens": i + o}}}})
        return lines(d / name, out)

    def usage(self, year=2026):
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.dir), "CLAUDE_CONFIG_DIR": str(self.dir / "none")}), mock.patch("builtins.print"):
            return ok.read_usage(year, {"Codex"})

    def test_equal_sizes_in_two_sessions_are_two_responses(self):
        self.codex("a.jsonl", "A", [("2026-03-01T10:00:00Z", 110, 100, 10)])
        self.codex("b.jsonl", "B", [("2026-04-01T10:00:00Z", 110, 100, 10)], "gpt-6-astra")
        u = self.usage()
        self.assertEqual((u["total"], u["sessions"], len(u["models"])), (220, 2, 2))

    def test_copied_log_counts_once_in_any_order(self):
        first, second = ("2026-12-01T10:00:00.1Z", 110, 100, 10), ("2026-12-01T10:01:00Z", 230, 110, 10)
        for short, long in (("a", "b"), ("b", "a")):
            self.codex(short + ".jsonl", "S", [first]); self.codex(long + ".jsonl", "S", [first, second])
            u = self.usage()
            self.assertEqual((u["total"], u["sessions"], u["crowd"][0], u["minutes"]), (230, 1, 1, 5))

    def test_session_resumed_years_later(self):
        self.codex("a.jsonl", "A", [("2026-06-01T10:00:00Z", 110, 100, 10)], folder="sessions/2024/01/01")
        self.assertEqual(self.usage()["total"], 110)

    def test_private_names_never_reach_a_page(self):
        call = {"type": "function_call", "name": "CANARY_TOOL"}
        self.codex("a.jsonl", "A", [("2026-12-01T10:00:00Z", 110, 100, 10), {**call, "namespace": "mcp__CANARY", "call_id": "1"}, {**call, "call_id": "2"}], "local/CANARY_MODEL")
        s = ok.build({"Codex": msgs("ok")}, 2026, self.usage())
        self.assertEqual((sorted(s["usage"]["tools"]), s["usage"]["models"][0][0]), ([("MCP", 1), ("Other", 1)], "Other"))
        for page in ("card.html", "report.html", "carousel.html"):
            self.assertNotIn("CANARY", ok.render(page, s, "en", ""))
        self.assertNotIn("calendar\":", ok.render("card.html", s, "en", ""))

    def test_list_prices(self):
        M = 10 ** 6
        self.assertEqual(ok.list_price("claude-opus-5-6", M, M, M, M, M), (4 + .2 + 20 + 5 + 8, 16 + 20))
        self.assertAlmostEqual(ok.list_price("gpt-6.2-sol", 72_000, 200_000, 1000)[0], .144 + .02 + .01)
        self.assertAlmostEqual(ok.list_price("gpt-6.2-sol", 72_001, 200_000, 1000)[0], .288004 + .04 + .015)
        self.assertAlmostEqual(ok.list_price("claude-haiku-5-5", 100_001, 0, 0)[0], .0500005)
        self.assertIsNone(ok.list_price("gpt-5-codex", 1, 1, 1))
        self.assertEqual(ok.list_price("gpt-6.2-sol", 1000, 0, 0, fast=True)[0], .004)
        u = ok.summarize_usage({("Codex", i): ("2026-06-01T10:00:00Z", m, M, 0, 0, "s", ok.list_price(m, M, 0, 0)) for i, m in enumerate(("gpt-5.2", "acme"))}, {}, 2026)
        self.assertEqual(u["bill"], {"items": [["GPT-5.2", 1.75]], "total": 1.75, "uncached": 1.75, "priced": M})

    def check(self, logs, messages=(), summary=None, only=("Claude Code",), keep=None, today=dt.date(2026, 12, 22), sessions=None):
        """usage and coverage from {day: tokens} in the logs, days with a message, and Claude Code's own summary."""
        for name, content in (("stats-cache.json", summary), ("settings.json", keep and {"cleanupPeriodDays": keep})):
            (self.dir / name).write_text(content if isinstance(content, str) else json.dumps(content or {}), encoding="utf-8")
        rows = {("Claude Code", d): (d + "T12:00:00Z", "claude-opus-5", 0, 0, n, "s", (25, 25)) for d, n in logs.items()}
        usage = ok.summarize_usage(rows, {}, 2026)
        typed = {"Claude Code": [(dt.datetime.fromisoformat(d + "T12:00"), "hi") for d in messages]}
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)}):
            info = ok.read_summary(2026)
            cover, kept_from = ok.coverage(usage, typed, {"Claude Code": sessions or {}}, info, 2026, only, today)
        return usage, cover, ok.facts(usage, cover, kept_from, info, 2026)

    def gaps(self, usage, cover):
        ok.mark_gaps(usage, cover)
        return usage["gaps"]

    DECEMBER = {f"2026-12-{d:02}": 100 for d in range(1, 22)}

    def test_a_resumed_session_does_not_hide_the_months_after_it(self):
        # One line of September survived. October has messages and no log: it is a gap, not a zero.
        usage, cover, _ = self.check({"2026-09-28": 1, **self.DECEMBER}, ["2026-09-28", "2026-10-05", "2026-10-06", *self.DECEMBER])
        self.assertEqual((usage["total"], self.gaps(usage, cover)), (2101, [9, 10]))

    def test_a_summary_that_stopped_early_is_not_spread_over_the_year(self):
        summary = {"firstSessionDate": "2026-02-12T00:00:00Z", "lastComputedDate": "2026-02-20", "modelUsage": {"claude-opus-5": {"outputTokens": 7}},
                   "dailyModelTokens": [{"date": "2026-02-12", "tokensByModel": {"claude-opus-5": 7}}]}
        usage, cover, info = self.check(self.DECEMBER, [f"2026-{m:02}-12" for m in range(2, 13)], summary)
        self.assertEqual({m["month"]: m["summary_tokens"] for m in info["agents"]["Claude Code"]["months"] if m["summary_tokens"]}, {"2026-02": 7})
        self.assertEqual((usage["agents"]["Claude Code"]["months"], self.gaps(usage, cover)), ([0] * 11 + [2100], list(range(2, 12))))

    def test_the_summary_is_never_added_to_the_logs(self):
        # It covers a day that is in the logs, and an earlier year.
        summary = {"firstSessionDate": "2025-03-01T00:00:00Z", "lastComputedDate": "2026-12-21", "modelUsage": {"claude-opus-5": {"outputTokens": 10 ** 9}},
                   "dailyModelTokens": [{"date": d, "tokensByModel": {"claude-opus-5": 100}} for d in ("2025-04-01", "2026-12-01")]}
        usage, cover, info = self.check(self.DECEMBER, self.DECEMBER, summary)
        self.assertEqual((usage["total"], self.gaps(usage, cover), len(info["agents"]["Claude Code"]["months"])), (2100, [], 1))
        self.assertEqual(info["agents"]["Claude Code"]["months"][0]["summary_tokens_on_days_with_logs"], 100)
        self.assertEqual(info["agents"]["Claude Code"]["months"][0]["tokens_in_logs_on_those_days"], 100)
        self.assertEqual((info["claude_summary"]["first"], info["claude_summary"]["daily_tokens_in_other_years"]), ("2025-03-01", 100))

    def test_without_a_prompt_history_the_summary_still_shows_the_gap(self):
        usage, cover, _ = self.check(self.DECEMBER, [], {"dailyActivity": [{"date": "2026-10-03"}]})
        self.assertEqual(self.gaps(usage, cover), [10])

    def test_longer_cleanup_and_stray_days(self):
        logs = {f"2026-10-{d:02}": 100 for d in range(1, 11)}
        self.assertEqual(self.gaps(*self.check(logs, logs)[:2]), [10])  # deleted after 30 days: what is left may be a part
        self.assertEqual(self.gaps(*self.check(logs, logs, keep=400)[:2]), [])
        self.assertEqual(self.gaps(*self.check(logs, [*logs, "2026-10-20"], keep=400)[:2]), [])  # one message with no answer
        self.assertEqual(self.gaps(*self.check(logs, [*logs, "2026-10-20", "2026-10-21", "2026-10-22"], keep=400)[:2]), [10])

    def test_the_history_says_which_sessions_lost_their_log(self):
        logs = {**{f"2026-11-{d:02}": 100 for d in range(1, 30)}, **self.DECEMBER}  # every day has a log, from session "s"
        gone = {11: {"s", "a", "b"}, 12: {"s"}}
        usage, cover, info = self.check(logs, logs, sessions=gone)
        self.assertEqual(self.gaps(usage, cover), [11])
        self.assertEqual([(m["sessions_in_history"], m["sessions_without_logs"]) for m in info["agents"]["Claude Code"]["months"]], [(3, 2), (1, 0)])
        # Old, but every session is still there: a folder that is no longer cleaned up.
        self.assertEqual(self.gaps(*self.check(logs, logs, sessions={11: {"s"}, 12: {"s"}})[:2]), [])
        rows = [(T0, "a", "hi"), (T0, "b", "/clear"), (T0, None, "hi"), (T0, "c", None), (1e20, "d", "hi")]
        self.assertEqual(ok.sessions_by_month(rows, 2026), {3: {"a"}})

    def test_damaged_summaries_are_ignored(self):
        for bad in ("[]", "{", "[" * 5000, {"dailyActivity": 3, "dailyModelTokens": {}, "modelUsage": []}, {"firstSessionDate": 5, "dailyActivity": ["x", {"date": "2026-1-2"}, {"date": None}],
                    "dailyModelTokens": [{"date": "soon", "tokensByModel": {"a": 1}}, {"date": "2026-12-01", "tokensByModel": 4}, {"date": "2026-12-02", "tokensByModel": {"a": -9, "b": "x"}}], "modelUsage": {"a": 3}}):
            usage, cover, info = self.check(self.DECEMBER, [], bad)
            self.assertEqual((usage["total"], self.gaps(usage, cover)), (2100, []))
            json.dumps(info)
        (self.dir / "history.jsonl").write_text("\ufeff" + json.dumps({"timestamp": T0 * 1000, "display": "hi"}) + "\n" + "[" * 5000 + '\n{"timestamp": 1' + "0" * 400 + "}\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)}):
            self.assertEqual([t for _, _, t in ok.read_claude()], ["hi"])

    def test_estimate_is_added_once_and_stays_marked(self):
        M = 10 ** 6
        summary = {"dailyActivity": [{"date": "2026-10-05"}], "modelUsage": {"claude-sonnet-4-6": {"outputTokens": 4 * M}}}
        usage, cover, _ = self.check({"2026-12-01": M}, ["2026-10-05", "2026-11-05", "2026-12-01"], summary)
        told = {"models": [{"input": 0, "cache_write": 0, "cache_read": 0, "output": 4 * M}], "daily": {}}
        row = {"agent": "Claude Code", "month": "2026-10", "model": "claude-sonnet-4-6", "input": 0, "cache_write": 0, "cache_read": 0, "output": M}
        ok.add_estimate(usage, {"method": "x", "months": [row, {**row, "model": "acme-secret"}]}, cover, told)
        a = usage["agents"]["Claude Code"]
        self.assertEqual((usage["total"], a["total"], usage["estimated"], usage["model_count"]), (3 * M, 3 * M, 2 * M, 3))
        self.assertEqual((a["months"][9:], a["estimated"][9:], sum(m[1] for m in usage["models"])), ([2 * M, 0, M], [2 * M, 0, 0], 3 * M))
        self.assertEqual((usage["bill"]["items"], usage["bill"]["priced"]), ([["Opus 5", 25], ["Sonnet 4.6", 15]], 2 * M))
        self.assertNotIn("secret", json.dumps(usage))
        self.assertEqual(self.gaps(usage, cover), [11])
        ok.add_estimate(usage, {"method": "x", "months": [row], "partial": ["2026-10"]}, cover, told)
        self.assertEqual((self.gaps(usage, cover), usage["agents"]["Claude Code"]["gaps"]), ([10, 11], [10, 11]))
        cover["Claude Code"][0]["days_with_neither"] = 1  # half of October is not in the summary: still a gap
        self.assertEqual(self.gaps(usage, cover), [10, 11])

    def test_estimates_without_a_reason_are_refused(self):
        summary = {"dailyActivity": [{"date": "2026-10-05"}]}
        usage, cover, _ = self.check(self.DECEMBER, ["2026-10-05", "2026-09-05", *self.DECEMBER], summary, only=("Claude Code", "Codex"))
        told = {"models": [], "daily": {"2026-10-05": 50}}
        row = {"agent": "Claude Code", "month": "2026-10", "model": "claude-opus-5", "input": 1, "cache_write": 1, "cache_read": 1, "output": 1}
        good = {"method": "x", "months": [row]}
        for bad in ([], {}, {**good, "method": " "}, {**good, "months": []}, {**good, "months": [3]}, {**good, "partial": 3}, *({**good, "months": [{**row, **x}]} for x in (
                {"month": "2026-12"}, {"month": "2026-09"}, {"month": "2026-08"}, {"month": "2025-10"}, {"month": None}, {"agent": "Codex"}, {"agent": []}, {"output": -1}, {"output": "9"},
                {"output": True}, {"output": float("nan")}, {"output": 1e15}, {"output": 48}))):
            with self.assertRaises(ok.BadEstimate, msg=str(bad)):
                ok.add_estimate(usage, bad, cover, told)
            self.assertEqual(usage["total"], 2100)
        ok.add_estimate(usage, {**good, "months": [{**row, "output": 47}]}, cover, told)
        self.assertEqual(usage["total"], 2150)

    def test_codex_fast_mode_costs_twice(self):
        set_to = lambda tier: {"type": "thread_settings_applied", "thread_settings": {"service_tier": tier}}
        self.codex("a.jsonl", "A", [("2026-12-01T10:00:00Z", 100000, 100000, 0), set_to("priority"), ("2026-12-01T10:01:00Z", 200000, 100000, 0), set_to("default"), ("2026-12-01T10:02:00Z", 300000, 100000, 0)])
        self.assertEqual(self.usage()["bill"]["total"], .2 + .4 + .2)

    def test_model_names(self):
        for raw, name in {"claude-opus-5-6": "Opus 5.6", "claude-sonnet-5-20260601": "Sonnet 5", "claude-3-5-sonnet-20241022": "Sonnet 3.5", "us.anthropic.claude-opus-4-1-20250805-v1:0": "Opus 4.1",
                          "claude-fable-5-2[1m]": "Fable 5.2", "gpt-6.3-astra": "GPT-6.3 Astra", "gpt-5-codex": "GPT-5 Codex", "gpt-5-acme": "GPT-5", "gpt-1234567890123456789-acme": "Other", "acme/qwen3": "Qwen", "": "Other"}.items():
            self.assertEqual(ok.model_name(raw), name, raw)

    def test_status_updates_do_not_reopen_a_response(self):
        path = self.codex("a.jsonl", "A", [("2026-12-01T10:00:00Z", 110, 100, 10)])
        with open(path, "a", encoding="utf-8") as fh:
            for t, info in enumerate(({}, {"total_token_usage": {"total_tokens": 110}, "last_token_usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 7}},
                                      {"total_token_usage": {"total_tokens": 110}, "last_token_usage": {"input_tokens": 100, "output_tokens": 10}})):
                fh.write(json.dumps({"timestamp": f"2026-12-01T10:0{t + 1}:00Z", "type": "event_msg", "payload": {"type": "token_count", "info": info}}) + "\n")
        self.assertEqual(self.usage()["total"], 110)

    def test_fork_leaves_the_past_to_its_parent(self):
        old, new = ("2026-12-01T09:50:00Z", 110, 100, 10), ("2026-12-01T10:01:00Z", 230, 110, 10)
        for parent, child in (("a", "b"), ("b", "a")):
            self.codex(parent + ".jsonl", "P", [old])
            path = self.codex(child + ".jsonl", "C", [old, new])
            path.write_text(path.read_text(encoding="utf-8").replace('{"id": "C"}', '{"id": "C", "forked_from_id": "P"}'), encoding="utf-8")
            u = self.usage()
            self.assertEqual((u["total"], u["sessions"], u["minutes"], u["crowd"][0]), (230, 2, 10, 1))

    def test_empty_usage_does_not_erase_a_response(self):
        def row(usage):
            return {"type": "assistant", "timestamp": "2026-12-01T10:00:00Z", "message": {"id": "m", "usage": usage}}
        seen, _ = ok._claude_usage(lines(self.dir / "c.jsonl", [row({"input_tokens": 100}), row({})]))
        self.assertEqual(seen["m"][2], 100)

    def test_private_models_are_counted_but_not_named(self):
        u = ok.summarize_usage({("Codex", i): ("2026-06-01T10:00:00Z", m, 10, 0, 0, "s", None) for i, m in enumerate(("acme-a", "acme-b", "gpt-6-sol"))}, {}, 2026)
        self.assertEqual((u["model_count"], [m[0] for m in u["models"]]), (3, ["GPT-6 Sol", "Other"]))

    def test_calls_without_an_id_are_all_counted(self):
        self.codex("a.jsonl", "A", [("2026-12-01T10:00:00Z", 110, 100, 10), {"type": "local_shell_call", "id": "1"}, {"type": "local_shell_call"}, {"type": "local_shell_call"}, {"type": "web_search_call"}, {"type": "function_call_output", "call_id": "9"}])
        (self.dir / "sessions/2026/12/01/copy.jsonl").write_bytes((self.dir / "sessions/2026/12/01/a.jsonl").read_bytes())
        self.assertEqual(dict(self.usage()["tools"]), {"Shell": 3, "WebSearch": 1})

    def test_odd_records_do_not_stop_the_report(self):
        path = self.codex("a.jsonl", "A", [("2026-12-01T10:00:00Z", 110, 100, 10)])
        with open(path, "a", encoding="utf-8") as fh:
            for info in ("x", {"total_token_usage": 3, "last_token_usage": {"input_tokens": "many"}}):
                fh.write(json.dumps({"timestamp": "2026-12-01T10:00:00Z", "type": "event_msg", "payload": {"type": "token_count", "info": info}}) + "\n")
            fh.write(json.dumps({"timestamp": 5, "type": "turn_context", "payload": "x"}) + '\n["token_count"]\n')
        self.assertEqual(self.usage()["total"], 110)
        def row(ts, usage):
            return {"type": "assistant", "timestamp": ts, "message": {"id": "m", "usage": usage, "content": "x"}}
        seen, _ = ok._claude_usage(lines(self.dir / "c.jsonl", [row("2026-12-01T10:00:00Z", {"output_tokens": 5}), row("soon", {"output_tokens": 5}), row("2026-12-01T10:00:00Z", "x")]))
        self.assertEqual([r[0] for r in seen.values()], ["2026-12-01T10:00:00Z"])

    def test_model_used_by_two_agents_keeps_both(self):
        u = ok.summarize_usage({(a, 1): ("2026-06-01T10:00:00Z", "gpt-6-sol", n, 0, 0, "s", None) for a, n in (("Claude Code", 15), ("Codex", 30))}, {}, 2026)
        self.assertEqual(u["models"], [["GPT-6 Sol", 45, {"Claude Code": 15, "Codex": 30}]])
        self.assertEqual(u["sessions"], 2)

    def test_other_years_left_out(self):
        self.assertIsNone(ok.summarize_usage({("Codex", 1): ("2025-06-01T10:00:00Z", "gpt-5", 1, 1, 1, "f", None)}, {}, 2026))


class Browser(unittest.TestCase):
    def shot(self, content, code):
        def run(cmd, **_):
            Path(next(c for c in cmd if c.startswith("--screenshot="))[13:]).write_bytes(content)
            return mock.Mock(returncode=code)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ok, "find_chrome", return_value="chrome"), mock.patch.object(ok.subprocess, "run", run):
            done = ok.screenshot(Path(d) / "card.html", Path(d) / "card.png", 10, 20)
            return done, (Path(d) / "card.png").exists()

    def test_broken_png_is_not_reported_as_done(self):
        chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        good = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 20, 40, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0" * 21 * 40)) + chunk(b"IEND", b"")
        for n in (0, 8, 16, 24, len(good) - 1):
            self.assertEqual(self.shot(good[:n], 1), (False, False), n)
        self.assertEqual(self.shot(good, 0), (True, True))

    @unittest.skipUnless(ok.find_chrome() and os.name == "posix", "needs a browser that prints the page")
    def test_carousel_has_one_pdf_page_for_each_slide(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / "carousel.pdf"
            self.assertTrue(ok.print_pdf(ok.render("carousel.html", ok.demo(2026), "it", "Ada"), pdf))
            self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", pdf.read_bytes())), 8)
            self.assertEqual([x.name for x in Path(d).iterdir()], ["carousel.pdf"])

    @unittest.skipUnless(ok.find_chrome() and os.name == "posix", "needs a browser that prints the page")
    def test_small_numbers_read_well(self):
        night = [(dt.datetime(2026, 12, 8, 1, 35), "hello")]
        usage = ok.summarize_usage({("Claude Code", 1): ("2026-12-08T10:00:00Z", "claude-opus-5-6", 1000001, 0, 0, "s", None), ("Codex", 1): ("2026-12-08T10:00:00Z", "gpt-6-sol", 900000, 0, 0, "s", None)}, {}, 2026)
        cases = [("report.html", "it", None, ["1 messaggio è partito", "tra l’1 e le 2", "E tu? 1 messaggio", "l’8 dicembre"]),
                 ("report.html", "en", None, ["1 message went out", "And you? 1 message<"]),
                 ("report.html", "it", usage, ["1,9 milioni di token", "Codex 900 mila"]), ("card.html", "en", usage, ["Claude Code 1 million", "Codex 900 thousand"]),
                 ("report.html", "it", {**usage, "estimated": 900000, "gaps": []}, ["Circa 1,9 milioni di token", "900 mila token sono una stima", "GPT Sol<small>6</small>"]),
                 ("carousel.html", "it", {**usage, "estimated": 900000, "gaps": []}, ["Mese per mese", "sono una stima", "1/", "Fai il tuo"]),
                 ("report.html", "it", {**usage, "gaps": [10, 11]}, ["Almeno 1,9 milioni di token", "Mese per mese", ">?</text>", "«?» segna un mese"]), ("card.html", "it", {**usage, "gaps": [10]}, ["Almeno: alcuni mesi sono incompleti"]),
                 ("card.html", "en", {**usage, "estimated": 900000, "gaps": []}, ["900 thousand of these are an estimate"]), ("card.html", "it", {**usage, "estimated": 900000, "gaps": [3]}, ["Mancano i dati di alcuni mesi", "degli agenti, dai log"]),
                 ("carousel.html", "it", {**usage, "estimated": 9, "gaps": [3]}, ["Almeno: alcuni mesi sono incompleti", "Almeno 1,9 milioni di token"]), ("carousel.html", "en", None, ["1 message from me", "3/3"])]
        with tempfile.TemporaryDirectory() as d:
            for i, (page, lang, u, wanted) in enumerate(cases):
                path = Path(d) / f"{i}.html"
                path.write_text(ok.render(page, ok.build({"Claude Code": night}, 2026, u), lang, ""), encoding="utf-8")
                root = ["--no-sandbox"] if os.geteuid() == 0 else []
                dom = subprocess.run([ok.find_chrome(), *root, "--headless=new", "--disable-gpu", f"--user-data-dir={d}/p", "--virtual-time-budget=2000", "--dump-dom", path.as_uri()],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60).stdout.decode("utf-8")
                body = html.unescape(dom.split("<body>")[1].split("<script>")[0] if page == "report.html" else dom.split("<body>")[1])
                for w in wanted:
                    self.assertIn(w, body)
                self.assertNotRegex(body.split("const D=")[0], r"NaN|undefined|Infinity|null")


if __name__ == "__main__":
    unittest.main()
