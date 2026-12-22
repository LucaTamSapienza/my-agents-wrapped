import datetime as dt, json, os, re, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ok_wrapped as ok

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

    def test_exclude(self):
        self.assertEqual(ok.clean([(T0, "s", "[bot] go")], 2026, [re.compile(r"^\[bot\]")]), [])


class Output(unittest.TestCase):
    def test_pages_never_contain_your_words(self):
        s = ok.build({"Codex": msgs("secretclient ok", "secretclient </script><b>x")}, 2026)
        for page in ("card.html", "report.html"):
            html = ok.render(page, s, "en", "</script><img>")
            self.assertNotIn("secretclient", html)
            self.assertNotIn("</script><img>", html)

    def test_pages_load_nothing_and_link_only_the_source(self):
        s = ok.demo(2026)
        for page in ("card.html", "report.html"):
            html = ok.render(page, s, "en", "")
            self.assertEqual(set(re.findall(r"https?://[^\s\"'`<]+", html)), {"https://tokenmaxxer.xyz/blog/state-of-ai-coding-2026"})
            self.assertIsNone(re.search(r"<(?:script|img|iframe|link)[^>]+(?:src|href)=|url\((?!data:)|\bfetch\(|XMLHttpRequest|sendBeacon", html))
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
        path, seen, tools = ok._claude_usage(lines(self.dir / "a.jsonl", [row("m1", 1, "t1"), row("m1", 7, "t2"), row("m2", 3, "t2")]))
        u = ok.summarize_usage({("Claude Code", k): (*r, path) for k, r in seen.items()}, {("Claude Code", k): c for k, c in tools.items()}, 2026)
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
        path, seen, tools = ok._codex_usage(lines(self.dir / "b.jsonl", [ctx, count(110, 100, 80, 10), count(110, 100, 80, 10), count(230, 115, 100, 5), call("c1", "exec"), call("c2", "wait")]))
        u = ok.summarize_usage({("Codex", k): (*r, path) for k, r in seen.items()}, {("Codex", k): c for k, c in tools.items()}, 2026)
        self.assertEqual((u["fresh"], u["cached"], u["out"], u["calls"]), (35, 180, 15, 1))
        self.assertEqual(u["models"][0][0], "GPT-6.2 Sol")

    def test_unreadable_timestamps_are_skipped(self):
        good = ("2026-06-01T10:00:00.123456789Z", "gpt-5", 1, 1, 1, "f")
        u = ok.summarize_usage({("Codex", 1): good, ("Codex", 2): ("soon", *good[1:]), ("Codex", 3): (None, *good[1:])}, {("Codex", 1): ("?", "exec")}, 2026)
        self.assertEqual((u["total"], u["calls"]), (3, 0))

    def test_one_process_when_the_system_refuses_more(self):
        jobs = [("Codex", ok._codex_usage, self.dir / "missing.jsonl")] * 30
        with mock.patch.object(ok.concurrent.futures, "ProcessPoolExecutor", side_effect=OSError):
            self.assertEqual(len(ok._parse_all(jobs)), 30)

    def test_other_years_left_out(self):
        self.assertIsNone(ok.summarize_usage({("Codex", 1): ("2025-06-01T10:00:00Z", "gpt-5", 1, 1, 1, "f")}, {}, 2026))


if __name__ == "__main__":
    unittest.main()
