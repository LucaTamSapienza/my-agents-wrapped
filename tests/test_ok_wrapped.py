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
    def test_top_words_merge_accents_and_skip_stopwords(self):
        s = ok.build({"Claude Code": msgs("perchè deploy", "perche deploy", "così deploy")}, 2026)
        self.assertEqual(s["top_words"], [("deploy", 3)])

    def test_card_never_contains_your_words(self):
        s = ok.build({"Codex": msgs("secretclient ok", "</script><b>x")}, 2026)
        self.assertNotIn("secretclient", ok.render("card.html", s, "en", ""))
        report = ok.render("report.html", s, "en", "</script><img>")
        self.assertIn("secretclient", report)
        self.assertNotIn("</script><img>", report)

    def test_no_network_in_pages(self):
        s = ok.build({"Codex": msgs("ok")}, 2026)
        for page in ("card.html", "report.html"):
            self.assertIsNone(re.search(r"https?://", ok.render(page, s, "en", "")))

    def test_readers(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); g = home / ".grok/sessions/x"; g.mkdir(parents=True)
            (home / "history.jsonl").write_text('broken\n' + json.dumps({"timestamp": T0 * 1000, "sessionId": "a", "display": "ok", "ts": T0, "text": "hi"}) + "\n")
            (g / "prompt_history.jsonl").write_text(json.dumps({"timestamp": "2026-12-08T00:46:14.531064Z", "prompt": "yo", "is_bash": False}) + "\n")
            with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": d, "CODEX_HOME": d}), mock.patch.object(Path, "home", return_value=home):
                self.assertEqual([[r[2] for r in f()] for f in ok.SOURCES.values()], [["ok"], ["hi"], ["yo"]])


if __name__ == "__main__":
    unittest.main()
