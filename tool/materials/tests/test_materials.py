import copy
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import materials as m  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "materials"

CORPUS = "Art. 1. Przepisy ogólne. Statek powietrzny to urządzenie zdolne do unoszenia się w atmosferze. Art. 2. Inny przepis."
GOOD_TEXT = "Odpowiada dowódca statku powietrznego. Wynika to wprost z przepisu art. 1."
GOOD_QUOTE = "Statek powietrzny to urządzenie zdolne do unoszenia się w atmosferze."


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "assets" / "data").mkdir(parents=True)
        for p in FIX.glob("bank_*.json"):
            shutil.copy(p, self.root / "assets" / "data" / p.name)
        self.ctx = m.Ctx(self.root)
        jdump(self.ctx.sources, [{"id": "LAW", "title_pl": "Prawo lotnicze", "kind": "statute",
                                  "version": "Dz.U. test", "fetched": "2026-11-20", "legalState": "2026-09-16",
                                  "status": "available", "allowQuote": True},
                                 {"id": "UNAV", "title_pl": "Niedostępny", "kind": "eu_reg", "status": "unavailable",
                                  "fetched": "", "allowQuote": True},
                                 {"id": "REF", "title_pl": "Easy Access", "kind": "easa", "status": "available",
                                  "fetched": "2026-11-24", "allowQuote": False, "lang": "en"}])
        jdump(self.ctx.anchors / "REF.json", {"textSha": "y", "anchors": {"SERA.5005": [0, 5], "SERA.5005(a)": [0, 5]}})
        jdump(self.ctx.anchors / "UNAV.json", {"textSha": "z", "anchors": {"SERA.5005": [0, 5]}})
        (self.ctx.corpus).mkdir(parents=True)
        (self.ctx.corpus / "LAW.txt").write_text(CORPUS, encoding="utf-8")
        s1 = CORPUS.index("Art. 1.")
        s2 = CORPUS.index("Art. 2.")
        jdump(self.ctx.anchors / "LAW.json", {"textSha": hashlib.sha256(CORPUS.encode("utf-8")).hexdigest(), "anchors": {
            "art. 1": [s1, s2], "art. 2": [s2, len(CORPUS)], "art. 1 ust. 1": [s1, s2]}})
        jdump(self.ctx.ledger, {})
        self.run_cmd(m.cmd_inventory, stats=False)

    def run_cmd(self, fn, **kw):
        ns = type("A", (), kw)()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(self.ctx, ns)
        self.out = buf.getvalue()
        return rc

    def inv(self):
        return {e["key"]: e for e in m.read_json(self.ctx.inventory)}

    def key_of(self, number):
        return next(k for k in self.inv() if k.startswith(number + "#"))

    def rec(self, key, **over):
        r = {"key": key, "status": "draft", "text": GOOD_TEXT,
             "refs": [{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}], "disputeNote": None, "sameAs": None}
        r.update(over)
        return r

    def put_src(self, name, records):
        jdump(self.ctx.src_dir / ("%s.json" % name), records)

    def validate(self, **kw):
        return m.validate_all(self.ctx, **kw)

    def review(self, name, verdicts):
        p = self.root / name
        jdump(p, verdicts)
        return self.run_cmd(m.cmd_apply_review, file=str(p), date="2026-11-24")

    def build(self):
        self.run_cmd(m.cmd_build)
        return json.loads(self.ctx.asset.read_text(encoding="utf-8"))


class FingerprintTest(unittest.TestCase):
    def test_stable_under_wrong_answer_order_case_and_spaces(self):
        a = m.fingerprint("Pytanie?", "Dobra", ["x", "y", "z"])
        b = m.fingerprint("  PYTANIE?  ", "dobra ", ["Z", "X", "y"])
        self.assertEqual(a, b)

    def test_tags_and_tail_ignored(self):
        a = m.fingerprint("H<sub>2</sub>O", "ok", ["a", "b", "c"])
        b = m.fingerprint("H2O", "ok /n", ["a", "b", "c"])
        self.assertEqual(a, b)

    def test_one_wrong_answer_changes_key(self):
        a = m.fingerprint("P", "ok", ["a", "b", "c"])
        b = m.fingerprint("P", "ok", ["a", "b", "d"])
        self.assertNotEqual(a, b)

    def test_correct_answer_matters(self):
        self.assertNotEqual(m.fingerprint("P", "ok", ["a", "b", "c"]), m.fingerprint("P", "a", ["ok", "b", "c"]))


class SentenceTest(unittest.TestCase):
    def test_count(self):
        self.assertEqual(m.count_sentences("Jedno zdanie."), 1)
        self.assertEqual(m.count_sentences("Zgodnie z art. 5 ust. 2 pkt 3 tak jest. Drugie zdanie, np. takie."), 2)
        self.assertEqual(m.count_sentences("A. B! C? D."), 4)
        self.assertEqual(m.count_sentences("Wartość 1.5 m jest duża. Drugie."), 2)


class InventoryTest(Base):
    def test_one_key_two_links_across_licences(self):
        inv = self.inv()
        k = self.key_of("PL010-0001")
        self.assertEqual(inv[k]["licences"], ["ppla", "pplh", "spl"])
        self.assertEqual(inv[k]["ids"], {"ppla": "PL010-0001~aaaaaa", "pplh": "PL010-0001~bbbbbb", "spl": "PL010-0001"})
        self.assertEqual(sum(len(e["ids"]) for e in inv.values()), 6)  # не-air_law отброшен

    def test_raw_mixed(self):
        self.assertTrue(self.inv()[self.key_of("PL010-0003")]["rawMixed"])
        self.assertFalse(self.inv()[self.key_of("PL010-0001")]["rawMixed"])

    def test_deterministic(self):
        a = self.ctx.inventory.read_bytes()
        self.run_cmd(m.cmd_inventory, stats=False)
        self.assertEqual(a, self.ctx.inventory.read_bytes())

    def test_uncovered_question_is_error(self):
        inv = m.read_json(self.ctx.inventory)
        inv = [e for e in inv if e["number"] != "PL010-1001"]
        jdump(self.ctx.inventory, inv)
        self.assertTrue(any("не покрыт" in e for e in self.validate(no_corpus=True).errors))

    def test_duplicate_question_in_one_bank_keeps_both_links(self):
        bank = self.root / "assets" / "data" / "bank_ppla.json"
        data = m.read_json(bank)
        q = next(x for x in data["questions"] if x["number"] == "PL010-0001")
        dup = dict(q, id=q["id"] + "dup")
        data["questions"].append(dup)
        jdump(bank, data)
        self.run_cmd(m.cmd_inventory, stats=False)
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS", "note": ""}])
        self.assertEqual(self.build()["links"]["ppla"][dup["id"]], k)
        self.assertFalse(any("не покрыт" in e for e in self.validate(no_corpus=True).errors))

    def test_links_to_one_key_for_all_licences(self):
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS", "note": ""}])
        links = self.build()["links"]
        for lic, qid in self.inv()[k]["ids"].items():
            self.assertEqual(links[lic][qid], k)


class SubjectTest(Base):
    """Another subject has its own directory, inventory and asset; air_law is untouched."""

    def setUp(self):
        super().setUp()
        self.met = m.Ctx(self.root, "meteorology")
        jdump(self.met.ledger, {})

    def test_paths_follow_the_subject(self):
        self.assertEqual(self.met.inventory, self.root / "tool" / "materials" / "meteorology" / "inventory.json")
        self.assertEqual(self.met.asset, self.root / "assets" / "materials" / "meteorology.json")
        self.assertEqual(self.ctx.asset, self.root / "assets" / "materials" / "air_law.json")

    def test_inventory_and_asset_of_the_other_subject(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(m.cmd_inventory(self.met, type("A", (), {"stats": False})()), 0)
            self.assertEqual(m.cmd_build(self.met, type("A", (), {})()), 0)
        numbers = {e["number"] for e in m.read_json(self.met.inventory)}
        self.assertEqual(numbers, {"PL040-0001"})
        self.assertEqual(m.read_json(self.met.asset)["subject"], "meteorology")
        self.assertFalse(any(n.startswith("PL010") for n in numbers))


class BuildTest(Base):
    def test_empty_asset_valid(self):
        a = self.build()
        self.assertEqual(a["explanations"], {})
        self.assertEqual(a["links"], {l: {} for l in m.LICENCES})
        self.assertEqual(self.validate(no_corpus=True, check_asset=True).errors, [])

    def test_source_without_legal_state_gives_no_date(self):
        src = m.read_json(self.ctx.sources)
        for x in src:
            if x["id"] == "LAW":
                x["noLegalState"] = True
        jdump(self.ctx.sources, src)
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS", "note": ""}])
        self.assertIsNone(self.build()["legalStateAsOf"])

    def test_draft_not_in_asset(self):
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.assertEqual(self.build()["explanations"], {})

    def test_verified_in_asset_without_quote(self):
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS", "note": ""}])
        a = self.build()
        self.assertEqual(a["explanations"][k]["status"], "verified")
        self.assertEqual(a["explanations"][k]["refs"], [{"src": "LAW", "loc": "art. 1"}])
        self.assertNotIn('"quote"', self.ctx.asset.read_text(encoding="utf-8"))
        self.assertEqual(a["legalStateAsOf"], "2026-09-16")
        self.assertEqual(self.validate(check_asset=True).errors, [])

    def test_build_twice_identical(self):
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS"}])
        self.run_cmd(m.cmd_build)
        a = self.ctx.asset.read_bytes()
        self.run_cmd(m.cmd_build)
        self.assertEqual(a, self.ctx.asset.read_bytes())

    def test_sameas_expands_links(self):
        k1 = self.key_of("PL010-0001")
        k3 = self.key_of("PL010-0003")
        self.put_src("P01", [self.rec(k1), self.rec(k3, text=None, refs=[], sameAs=k1)])
        self.review("P01.r1.editor.json", [{"key": k1, "verdict": "PASS"}, {"key": k3, "verdict": "PASS"}])
        a = self.build()
        self.assertEqual(list(a["explanations"]), [k1])
        self.assertEqual(a["links"]["pplh"]["PL010-0003"], k1)
        self.assertEqual(self.validate(no_corpus=True).errors, [])

    def test_sameas_missing_target_is_error(self):
        k3 = self.key_of("PL010-0003")
        self.put_src("P01", [self.rec(k3, text=None, refs=[], sameAs="PL010-9999#deadbeef")])
        self.assertTrue(any("sameAs на несуществующий" in e for e in self.validate(no_corpus=True).errors))

    def test_check_detects_stale_asset(self):
        self.build()
        k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(k)])
        self.review("P01.r1.editor.json", [{"key": k, "verdict": "PASS"}])
        self.assertTrue(any("не совпадает с результатом build" in e
                            for e in self.validate(check_asset=True).errors))


class ValidateTest(Base):
    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")

    def errors(self, **kw):
        return self.validate(**kw).errors

    def verified(self):
        self.put_src("P01", [self.rec(self.k)])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])

    def test_clean(self):
        self.verified()
        self.assertEqual(self.errors(), [])

    def test_edit_after_review_removes_from_asset_and_fails(self):
        self.verified()
        path = self.ctx.src_dir / "P01.json"
        data = m.read_json(path)
        data[0]["text"] = "Odpowiada pilot. Tak stanowi przepis art. 1 ustawy."
        jdump(path, data)
        self.assertEqual(self.build()["explanations"], {})
        self.assertTrue(any("textSha" in e for e in self.errors()))

    def test_orphan_error_retired_ok(self):
        self.put_src("P01", [self.rec("PL010-0001#00000000")])
        self.assertTrue(any("сирота" in e for e in self.errors(no_corpus=True)))
        self.put_src("P01", [self.rec("PL010-0001#00000000", status="retired")])
        self.assertEqual(self.errors(no_corpus=True), [])

    def test_orphan_lists_candidates_with_same_number(self):
        self.put_src("P01", [self.rec("PL010-0001#00000000")])
        self.assertTrue(any(self.k in e for e in self.errors(no_corpus=True)))

    def test_duplicate_key_in_two_files(self):
        self.put_src("P01", [self.rec(self.k)])
        self.put_src("P02", [self.rec(self.k)])
        self.assertTrue(any("ключ уже есть" in e for e in self.errors(no_corpus=True)))

    def test_bad_status(self):
        self.put_src("P01", [self.rec(self.k, status="great")])
        self.assertTrue(any("вне списка" in e for e in self.errors(no_corpus=True)))

    def test_bad_loc(self):
        for loc in ("art. 99", "Artykul 1", "art. 1 ust. 7"):
            self.put_src("P01", [self.rec(self.k, status="verified",
                                          refs=[{"src": "LAW", "loc": loc, "quote": GOOD_QUOTE}])])
            self.assertTrue(any("loc" in e or "якоря" in e for e in self.errors(no_corpus=True)), loc)

    def test_unknown_src(self):
        self.put_src("P01", [self.rec(self.k, status="verified",
                                      refs=[{"src": "NOPE", "loc": "art. 1", "quote": "x"}])])
        self.assertTrue(any("sources.json" in e for e in self.errors(no_corpus=True)))

    def test_verified_without_refs(self):
        self.put_src("P01", [self.rec(self.k, status="verified", refs=[])])
        self.assertTrue(any("нет refs" in e for e in self.errors(no_corpus=True)))

    def test_quote_not_in_corpus(self):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 1", "quote": "Tego nie ma w ustawie."}])])
        self.assertTrue(any("quote не найден" in e for e in self.errors()))
        self.assertEqual(self.errors(no_corpus=True), [])

    def test_quote_normalisation_and_other_article(self):
        q = "Statek  powietrzny to urządzenie\nzdolne do unoszenia się w atmosferze."
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 1", "quote": q}])])
        self.assertEqual(self.errors(), [])
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 2", "quote": GOOD_QUOTE}])])
        self.assertTrue(any("quote не найден" in e for e in self.errors()))

    def test_quote_too_long(self):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 1", "quote": "a" * 301}])])
        self.assertTrue(any("quote длиннее" in e for e in self.errors(no_corpus=True)))

    def test_disputed_without_note(self):
        self.put_src("P01", [self.rec(self.k, status="disputed")])
        self.assertTrue(any("нет disputeNote" in e for e in self.errors(no_corpus=True)))

    def test_text_length(self):
        self.put_src("P01", [self.rec(self.k, text="Jedno zdanie.")])
        self.assertTrue(any("предложений" in e for e in self.errors(no_corpus=True)))
        self.put_src("P01", [self.rec(self.k, text="Zdanie. " * 5)])
        self.assertTrue(any("предложений" in e for e in self.errors(no_corpus=True)))
        self.put_src("P01", [self.rec(self.k, text=("Słowo " * 60 + "koniec. ") * 2)])
        self.assertTrue(any("700" in e for e in self.errors(no_corpus=True)))

    def test_topics_checks(self):
        keys = sorted(self.inv())
        jdump(self.ctx.topics, [{"id": "AL01", "title": {"pl": "a", "en": "a"}, "order": keys[:2], "complete": False},
                                {"id": "AL02", "title": {"pl": "b", "en": "b"}, "order": keys[1:3], "complete": False}])
        errs = self.errors(no_corpus=True)
        self.assertTrue(any("в двух подтемах" in e for e in errs))
        self.assertTrue(any("не назначены" in e for e in errs))
        jdump(self.ctx.topics, [{"id": "AL01", "title": {"pl": "a", "en": "a"}, "order": keys, "complete": False}])
        self.assertEqual(self.errors(no_corpus=True), [])

    def test_complete_topic_requires_section_coverage(self):
        keys = sorted(self.inv())
        jdump(self.ctx.topics, [{"id": "AL01", "title": {"pl": "a", "en": "a"}, "order": keys, "complete": True}])
        sec = {"id": "AL01-1", "heading": "H", "body": ["Tekst."], "status": "draft",
               "refs": [{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}], "questionKeys": keys[:2]}
        jdump(self.ctx.sum_dir / "AL01.json", {"topic": "AL01", "sections": [sec]})
        self.assertTrue(any("complete" in e for e in self.errors(no_corpus=True)))
        self.review("AL01.r1.editor.json", [{"key": "AL01-1", "verdict": "PASS"}])
        self.assertTrue(any("complete" in e for e in self.errors(no_corpus=True)))  # покрыты не все ключи
        sec["questionKeys"] = keys
        sec["status"] = "draft"
        jdump(self.ctx.sum_dir / "AL01.json", {"topic": "AL01", "sections": [sec]})
        self.review("AL01.r2.editor.json", [{"key": "AL01-1", "verdict": "PASS"}])
        self.assertEqual(self.errors(no_corpus=True), [])
        asset = self.build()
        self.assertEqual(asset["topics"][0]["summary"]["sections"][0]["id"], "AL01-1")
        self.assertEqual(set(asset["links"]["bpl"].values()), {self.key_of("PL010-1001")})


class UnverifiedBasisTest(Base):
    """Owner decision 24.11.2026: keys without a normative source get an `unverified` explanation with a `basis`;
    it is never built into the app asset until a human expert reviews it."""

    NO_SOURCE_TEXT = ("Brak przepisu w dostępnych źródłach: wyjaśnienie opiera się na ogólnej wiedzy o gaszeniu pożarów. "
                      "Pożaru instalacji elektrycznej nie gasi się wodą, ponieważ przewodzi ona prąd.")

    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")

    def entry(self, **over):
        r = {"key": self.k, "status": "unverified", "text": self.NO_SOURCE_TEXT, "refs": [], "disputeNote": None,
             "sameAs": None, "basis": "no-source", "basisNote": "wiedza ogólna: gaśnice"}
        r.update(over)
        return r

    def errors(self):
        return self.validate(no_corpus=True).errors

    def test_valid_no_source_entry_is_not_built(self):
        self.put_src("P01", [self.entry()])
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.build()["explanations"], {})
        self.assertEqual(self.build()["links"], {"ppla": {}, "pplh": {}, "spl": {}, "bpl": {}})

    def test_ledger_pass_cannot_publish_it(self):
        self.put_src("P01", [self.entry()])
        ledger = m.read_json(self.ctx.ledger)
        ledger[self.k] = {"portion": "P01", "round": 1, "verdict": "PASS",
                          "textSha": m.content_sha(self.entry(), "explanation"), "date": "2026-11-24"}
        jdump(self.ctx.ledger, ledger)
        self.assertEqual(self.build()["explanations"], {})

    def test_basis_values_and_note(self):
        self.put_src("P01", [self.entry(basis="whatever")])
        self.assertTrue(any("basis" in e and "вне" in e for e in self.errors()))
        self.put_src("P01", [self.entry(basisNote="")])
        self.assertTrue(any("нет basisNote" in e for e in self.errors()))
        self.put_src("P01", [self.entry(status="draft", basis="no-source")])
        self.assertTrue(any("допустимы только у unverified" in e for e in self.errors()))

    def test_text_form_checks_for_no_source(self):
        self.put_src("P01", [self.entry(text="Jedno zdanie bez źródła.")])
        self.assertTrue(any("предложений" in e for e in self.errors()))
        self.put_src("P01", [self.entry(text="")])
        self.assertTrue(any("пустой text" in e for e in self.errors()))
        self.put_src("P01", [self.entry(text="Zdanie pierwsze. " * 3 + "Zdanie drugie dłuższe. " * 40)])
        self.assertTrue(any("длиннее" in e or "предложений" in e for e in self.errors()))

    def test_aip_missing_may_have_empty_text_but_nonempty_text_is_checked(self):
        self.put_src("P01", [self.entry(basis="aip-missing", text="", basisNote="brak ENR 1.6")])
        self.assertEqual(self.errors(), [])
        self.put_src("P01", [self.entry(basis="aip-missing", text="Jedno zdanie.", basisNote="brak ENR 1.6")])
        self.assertTrue(any("предложений" in e for e in self.errors()))
        self.put_src("P01", [self.entry(basis="aip-missing", basisNote="brak ENR 1.6")])
        self.assertEqual(self.errors(), [])

    def test_basis_is_part_of_the_content_hash(self):
        a = m.content_sha(self.entry(), "explanation")
        self.assertNotEqual(a, m.content_sha(self.entry(basis="aip-missing"), "explanation"))
        self.assertNotEqual(a, m.content_sha(self.entry(basisNote="inna przyczyna"), "explanation"))

    def test_apply_review_skips_entries_with_basis(self):
        self.put_src("P01", [self.entry()])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertIn("проигнорирован", self.out)
        self.assertEqual(m.read_json(self.ctx.src_dir / "P01.json")[0]["status"], "unverified")
        self.assertNotIn(self.k, m.read_json(self.ctx.ledger))
        self.assertEqual(self.build()["explanations"], {})
        self.assertEqual(self.errors(), [])

    def test_apply_review_still_works_for_ordinary_entries(self):
        ordinary = self.key_of("PL010-1001")
        self.put_src("P01", [self.entry(), self.rec(ordinary)])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}, {"key": ordinary, "verdict": "PASS"}])
        statuses = {r["key"]: r["status"] for r in m.read_json(self.ctx.src_dir / "P01.json")}
        self.assertEqual(statuses[self.k], "unverified")
        self.assertEqual(statuses[ordinary], "verified")

    def test_report_counts_bases_separately(self):
        k2 = self.key_of("PL010-1001")
        self.put_src("P01", [self.entry(), self.entry(key=k2, basis="aip-missing", text="", basisNote="brak AIP")])
        self.run_cmd(m.cmd_report, src=None)
        self.assertIn("unverified=0", self.out)
        self.assertIn("unverified/no-source=1", self.out)
        self.assertIn("unverified/aip-missing=1", self.out)

    def test_complete_topic_exempts_only_entries_with_basis_not_gaps(self):
        keys = sorted(self.inv())
        no_source, gap = keys[0], keys[1]
        covered = keys[2:]
        jdump(self.ctx.topics, [{"id": "AL01", "title": {"pl": "a", "en": "a"}, "order": keys, "complete": True,
                                 "gaps": {"noSource": [gap], "aipNotSupplied": []}}])
        sec = {"id": "AL01-1", "heading": "H", "body": ["Tekst."], "status": "draft",
               "refs": [{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}], "questionKeys": covered}
        jdump(self.ctx.sum_dir / "AL01.json", {"topic": "AL01", "sections": [sec]})
        self.review("AL01.r1.editor.json", [{"key": "AL01-1", "verdict": "PASS"}])
        self.assertTrue(any("complete" in e for e in self.errors()))
        self.put_src("P01", [self.entry(key=no_source)])
        # gaps.noSource does NOT exempt a key: `gap` has no record and no section, so the topic is still incomplete
        errs = [e for e in self.errors() if "complete" in e]
        self.assertTrue(errs and "1 ключей" in errs[0], errs)
        # once the gap key is also an unverified entry with a basis, the topic can be complete
        self.put_src("P01", [self.entry(key=no_source), self.entry(key=gap, basis="aip-missing", text="", basisNote="brak AIP")])
        self.assertEqual(self.errors(), [])
        self.put_src("P01", [self.entry(key=no_source), self.entry(key=gap, status="draft", basis=None, basisNote=None)])
        self.assertTrue(any("complete" in e for e in self.errors()))           # an ordinary draft is not exempt
        self.put_src("P01", [self.entry(key=no_source), self.entry(key=gap, basis="bogus")])
        self.assertTrue(any("complete" in e for e in self.errors()))           # an invalid basis does not exempt either

    def test_refs_of_basis_entries_are_checked_like_published_ones(self):
        bad = [{"src": "LAW", "loc": "art. 999 ust. 7", "quote": "Gaśnice proszkowe są obowiązkowe"},
               {"src": "NIE-ISTNIEJE", "loc": "xyz", "quote": "cokolwiek"}]
        self.put_src("P01", [self.entry(refs=bad)])
        errs = self.validate().errors
        self.assertTrue(any("якоря" in e and "art. 999" in e for e in errs), errs)      # grammar passes, anchor missing
        self.assertTrue(any("NIE-ISTNIEJE" in e for e in errs), errs)
        self.put_src("P01", [self.entry(refs=[{"src": "LAW", "loc": "art. 1", "quote": "Statek powietrzny to teleport"}])])
        self.assertTrue(any("quote не найден" in e for e in self.validate().errors))
        self.put_src("P01", [self.entry(refs=[{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}])])
        self.assertEqual(self.validate().errors, [])
        self.put_src("P01", [self.entry(refs=[{"src": "LAW", "loc": "art. 1"}])])           # a quote is not required
        self.assertEqual(self.validate().errors, [])
        self.put_src("P01", [self.entry(refs=[{"src": "UNAV", "loc": "SERA.5005"}])])
        self.assertTrue(any("недоступен" in e for e in self.validate(no_corpus=True).errors))

    def test_internal_category_prefix_is_rejected(self):
        self.put_src("P01", [self.entry(basisNote="old-licence: obowiązek został zniesiony")])
        self.assertTrue(any("служебного префикса" in e for e in self.errors()), self.errors())
        self.put_src("P01", [self.entry(text="no-source: " + self.NO_SOURCE_TEXT)])
        self.assertTrue(any("служебного префикса" in e for e in self.errors()), self.errors())
        self.put_src("P01", [self.entry(basisNote="Obowiązek zniesiony: zob. nowe przepisy")])
        self.assertEqual(self.errors(), [])

    def test_quote_of_basis_entry_needs_a_corpus_to_be_checked(self):
        self.put_src("P01", [self.entry(refs=[{"src": "LAW", "loc": "art. 1", "quote": "Statek powietrzny to teleport"}])])
        store_none = m.AnchorStore.anchor_text
        try:
            m.AnchorStore.anchor_text = lambda self_, src, loc: None
            self.assertTrue(any("нет корпуса/якоря" in e for e in self.validate().errors))
        finally:
            m.AnchorStore.anchor_text = store_none

    def test_quote_default_is_denied_for_aip_easa_icao_itu(self):
        for kind in ("aip", "easa", "icao", "itu"):
            self.assertFalse(m.src_quotable({"kind": kind}), kind)
        for kind in ("statute", "eu_reg", "convention"):
            self.assertTrue(m.src_quotable({"kind": kind}), kind)

    def test_same_as_cannot_be_combined_with_basis(self):
        other = self.key_of("PL010-1001")
        self.put_src("P01", [self.entry(sameAs=other)])
        self.assertTrue(any("sameAs нельзя сочетать с basis" in e for e in self.errors()))

    def outdated(self, **over):
        fields = {"basis": "outdated", "text": "",
                  "basisNote": "Uchylone rozp. MI z 9.10.2003; zastąpione rozp. MI z 5.03.2019."}
        fields.update(over)
        return self.entry(**fields)

    def test_outdated_entry_rules(self):
        self.put_src("P01", [self.outdated()])
        self.assertEqual(self.errors(), [])
        self.put_src("P01", [self.outdated(text="Jakiś tekst. I drugie zdanie.")])
        self.assertTrue(any("text должен быть пустым" in e for e in self.errors()))
        self.put_src("P01", [self.outdated(basisNote="x" * 301)])
        self.assertTrue(any("basisNote длиннее" in e for e in self.errors()))
        self.put_src("P01", [self.outdated(basisNote="")])
        self.assertTrue(any("нет basisNote" in e for e in self.errors()))
        self.put_src("P01", [self.outdated(refs=[{"src": "LAW", "loc": "art. 999"}])])
        self.assertTrue(any("якоря" in e for e in self.validate().errors))

    def test_outdated_note_is_capitalised_in_the_asset_only(self):
        self.put_src("P01", [self.outdated(basisNote="uchylone rozp. MI z 9.10.2003.")])
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.build()["outdated"][self.k]["note"], "Uchylone rozp. MI z 9.10.2003.")
        self.assertEqual(m.capitalize_note("  łączność"), "Łączność")
        self.assertEqual(m.capitalize_note("2018 r."), "2018 r.")
        self.assertEqual(m.read_json(self.ctx.src_dir / "P01.json")[0]["basisNote"], "uchylone rozp. MI z 9.10.2003.")

    def test_outdated_entry_is_built_as_a_separate_list_with_links(self):
        self.put_src("P01", [self.outdated()])
        asset = self.build()
        self.assertEqual(asset["schema"], 1)
        self.assertEqual(asset["explanations"], {})
        self.assertEqual(set(asset["outdated"]), {self.k})
        self.assertIn("Uchylone rozp. MI", asset["outdated"][self.k]["note"])
        self.assertEqual(set(asset["links"]["ppla"].values()) | set(asset["links"]["pplh"].values()), {self.k})
        self.assertEqual(self.validate(check_asset=True).errors, [])
        # the other basis values never reach the asset
        self.put_src("P01", [self.entry()])
        self.assertEqual(self.build()["outdated"], {})

    def test_outdated_is_skipped_by_apply_review_reported_and_exempt(self):
        self.put_src("P01", [self.outdated()])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertIn("проигнорирован", self.out)
        self.assertEqual(m.read_json(self.ctx.src_dir / "P01.json")[0]["status"], "unverified")
        self.run_cmd(m.cmd_report, src=None)
        self.assertIn("unverified/outdated=1", self.out)


class ApplyReviewTest(Base):
    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")
        self.put_src("P01", [self.rec(self.k)])

    def status(self):
        return m.read_json(self.ctx.src_dir / "P01.json")[0]["status"]

    def ledger(self):
        return m.read_json(self.ctx.ledger)

    def test_pass_writes_ledger(self):
        self.assertEqual(self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}]), 0)
        self.assertEqual(self.status(), "verified")
        e = self.ledger()[self.k]
        self.assertEqual((e["portion"], e["round"], e["verdict"], e["date"]), ("P01", 1, "PASS", "2026-11-24"))

    def test_unknown_key_is_error_and_changes_nothing(self):
        rc = self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}, {"key": "PL010-0001#ffffffff", "verdict": "PASS"}])
        self.assertEqual(rc, 1)
        self.assertEqual(self.status(), "draft")
        self.assertEqual(self.ledger(), {})

    def test_disputed_needs_note(self):
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "DISPUTED"}])
        self.assertEqual(self.status(), "unverified")
        self.put_src("P01", [self.rec(self.k, disputeNote="Klucz ULC budzi wątpliwości.")])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "DISPUTED"}])
        self.assertEqual(self.status(), "disputed")
        self.assertEqual(self.validate(no_corpus=True).errors, [])

    def test_fix_then_round2_unverified(self):
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "FIX", "note": "zła ustawa"}])
        self.assertEqual(self.status(), "draft")
        self.review("P01.r2.editor.json", [{"key": self.k, "verdict": "FIX"}])
        self.assertEqual(self.status(), "unverified")
        self.assertEqual(self.build()["explanations"], {})

    def test_bad_file_name(self):
        p = self.root / "bad.json"
        jdump(p, [])
        self.assertEqual(self.run_cmd(m.cmd_apply_review, file=str(p), date=None), 1)

    def test_report(self):
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.run_cmd(m.cmd_report, src=None), 0)
        self.assertIn("verified=1", self.out)
        self.assertIn("PASS 1 из 1", self.out)
        self.assertEqual(self.run_cmd(m.cmd_report, src="LAW"), 0)
        self.assertIn(self.k, self.out)


class ReviewGapsTest(Base):
    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")

    def test_anchor_sha_mismatch_with_corpus(self):
        self.put_src("P01", [self.rec(self.k)])
        (self.ctx.corpus / "LAW.txt").write_text("X" * 120 + CORPUS, encoding="utf-8")
        self.assertTrue(any("textSha" in e and "corpus" in e for e in self.validate().errors))
        self.assertEqual([e for e in self.validate(no_corpus=True).errors if "corpus" in e], [])

    def test_build_checks_ledger_verdict(self):
        self.put_src("P01", [self.rec(self.k)])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "FIX"}])
        path = self.ctx.src_dir / "P01.json"
        data = m.read_json(path)
        data[0]["status"] = "verified"  # ручная смена статуса
        jdump(path, data)
        ledger = m.read_json(self.ctx.ledger)
        ledger[self.k]["textSha"] = m.content_sha(data[0], "explanation")
        jdump(self.ctx.ledger, ledger)
        self.assertEqual(self.build()["explanations"], {})
        self.assertTrue(any("вердикт" in e for e in self.validate(no_corpus=True).errors))

    def test_quote_required_for_published_quotable_source(self):
        self.put_src("P01", [self.rec(self.k, status="verified", refs=[{"src": "LAW", "loc": "art. 1"}])])
        self.assertTrue(any("quote обязателен" in e for e in self.validate(no_corpus=True).errors))

    def test_warns_when_quote_in_child_anchor(self):
        s1 = CORPUS.index("Art. 1.")
        s2 = CORPUS.index("Statek")
        jdump(self.ctx.anchors / "LAW.json", {"textSha": hashlib.sha256(CORPUS.encode("utf-8")).hexdigest(), "anchors": {
            "art. 1": [s1, CORPUS.index("Art. 2.")], "art. 1 ust. 1": [s2, CORPUS.index("Art. 2.")]}})
        self.put_src("P01", [self.rec(self.k)])
        rep = self.validate()
        self.assertEqual(rep.errors, [])
        self.assertTrue(any("более точном пункте 'art. 1 ust. 1'" in w for w in rep.warnings))


class FutureEditionTest(Base):
    """A not-yet-binding redaction must not be quotable even without copying the marker (anchors["future"])."""

    TEXT = ("Art. 40. 1. Przepis o rejestrze:\n"
            "4a) statek podlega wpisowi do rejestru, o którym mowa w art. 44 ust. 1 i 2;\n"
            "4a) \u27e6PRZYSZŁA REDAKCJA\u27e7 statek podlega wpisowi do rejestru, o którym mowa w art. 44 ust. 1 albo art. 44a;\n"
            "5) mimo zaistnienia odpowiednich okoliczności nie obowiązuje porozumienie.\n"
            "Art. 41. Inny przepis.\n")

    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")
        (self.ctx.corpus / "LAW.txt").write_text(self.TEXT, encoding="utf-8")
        fs = self.TEXT.index("4a) \u27e6")
        fe = self.TEXT.index("5) mimo")
        self.write_anchors(future=[[fs, fe]])

    def write_anchors(self, future):
        jdump(self.ctx.anchors / "LAW.json", {
            "textSha": hashlib.sha256(self.TEXT.encode("utf-8")).hexdigest(),
            "anchors": {"art. 40": [0, self.TEXT.index("Art. 41.")], "art. 40 ust. 1": [0, self.TEXT.index("Art. 41.")]},
            "future": future})

    def check(self, quote):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 40 ust. 1", "quote": quote}])])
        return self.validate().errors

    def test_quote_of_the_future_pkt_without_marker_is_rejected(self):
        errs = self.check("statek podlega wpisowi do rejestru, o którym mowa w art. 44 ust. 1 albo art. 44a")
        self.assertTrue(any("quote не найден" in e for e in errs), errs)

    def test_quote_of_the_text_in_force_is_accepted(self):
        self.assertEqual(self.check("statek podlega wpisowi do rejestru, o którym mowa w art. 44 ust. 1 i 2"), [])

    def test_quote_across_the_future_range_is_rejected(self):
        errs = self.check("o którym mowa w art. 44 ust. 1 i 2; 4a) statek podlega wpisowi do rejestru, o którym mowa")
        self.assertTrue(any("quote не найден" in e for e in errs), errs)

    def test_same_words_in_text_in_force_still_match(self):
        self.assertEqual(self.check("statek podlega wpisowi do rejestru"), [])

    def test_without_future_ranges_old_behaviour(self):
        self.write_anchors(future=[])
        self.assertEqual(self.check("statek podlega wpisowi do rejestru, o którym mowa w art. 44 ust. 1 albo art. 44a"), [])


class AnnexTableLocatorTest(Base):
    """Annex 6 of Prawo lotnicze: row numbers restart in every table part, so rows are keyed by table and part."""

    TEXT = ("Załącznik nr 6\nTabela nr 1\nCzęść III\n3.14. Inne certyfikaty i zaświadczenia\nopłata 2000\n"
            "Tabela nr 2\nCzęść I Egzaminy\n3.14. Przeprowadzenie egzaminu teoretycznego kandydatów\n")

    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")
        (self.ctx.corpus / "LAW.txt").write_text(self.TEXT, encoding="utf-8")
        t2 = self.TEXT.index("Tabela nr 2")
        p1 = self.TEXT.index("3.14. Przeprowadzenie")
        jdump(self.ctx.anchors / "LAW.json", {
            "textSha": hashlib.sha256(self.TEXT.encode("utf-8")).hexdigest(),
            "anchors": {"załącznik 6": [0, len(self.TEXT)],
                        "załącznik 6 tabela 1": [14, t2],
                        "załącznik 6 tabela 1 część III": [26, t2],
                        "załącznik 6 tabela 1 część III pkt 3.14": [self.TEXT.index("3.14. Inne"), t2],
                        "załącznik 6 tabela 2": [t2, len(self.TEXT)],
                        "załącznik 6 tabela 2 część I": [t2 + 12, len(self.TEXT)],
                        "załącznik 6 tabela 2 część I pkt 3.14": [p1, len(self.TEXT)]}})

    def quote_in(self, loc, quote):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": loc, "quote": quote}])])
        return self.validate().errors

    def test_locators_and_parents(self):
        for loc in ("załącznik 6 tabela 2", "załącznik 6 tabela 2 część I", "załącznik 6 tabela 2 część IIIa pkt 3.14",
                    "załącznik 6 część I pkt 1", "załącznik 6 tabela 2 pkt 1"):
            self.assertTrue(m.loc_valid("statute", loc), loc)
        for loc in ("załącznik 6 tabela", "załącznik 6 część", "załącznik 6 część i", "załącznik 6 tabela X"):
            self.assertFalse(m.loc_valid("statute", loc), loc)
        self.assertEqual(m.loc_parents("załącznik 6 tabela 2 część I pkt 3.14"),
                         ["załącznik 6 tabela 2 część I", "załącznik 6 tabela 2", "załącznik 6"])

    def test_exam_fee_row_is_only_valid_in_its_own_table(self):
        q = "Przeprowadzenie egzaminu teoretycznego kandydatów"
        self.assertEqual(self.quote_in("załącznik 6 tabela 2 część I pkt 3.14", q), [])
        errs = self.quote_in("załącznik 6 tabela 1 część III pkt 3.14", q)
        self.assertTrue(any("quote не найден" in e for e in errs), errs)


class AipLangWarningTest(Base):
    def test_quote_from_mixed_or_english_section_warns(self):
        k = self.key_of("PL010-0001")
        text = "ENR 1.1 GENERAL RULES The basic legal act on aviation in the FIR Warszawa is the Aviation Law Act."
        (self.ctx.corpus / "AIP.txt").write_text(text, encoding="utf-8")
        jdump(self.ctx.anchors / "AIP.json", {"textSha": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                                              "anchors": {"ENR 1.1": [0, len(text)]}, "langs": {"ENR 1.1": "en"}})
        srcs = m.read_json(self.ctx.sources)
        srcs.append({"id": "AIP", "title_pl": "AIP Polska", "kind": "aip", "status": "available", "fetched": "2026-11-24",
                     "allowQuote": True, "lang": "pl"})
        jdump(self.ctx.sources, srcs)
        self.put_src("P01", [self.rec(k, refs=[{"src": "AIP", "loc": "ENR 1.1",
                                                 "quote": "The basic legal act on aviation in the FIR Warszawa"}])])
        rep = self.validate()
        self.assertEqual([], rep.errors)
        self.assertTrue(any("не только польский" in w for w in rep.warnings), rep.warnings)


class SourcesTest(Base):
    def setUp(self):
        super().setUp()
        self.k = self.key_of("PL010-0001")

    def test_unavailable_source_cannot_be_cited(self):
        self.put_src("P01", [self.rec(self.k, status="verified", refs=[{"src": "UNAV", "loc": "SERA.5005"}])])
        self.assertTrue(any("недоступен" in e for e in self.validate(no_corpus=True).errors))
        self.ctx.ledger.write_text("{}")
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.build()["explanations"], {})

    def test_reference_only_no_quote_anchor_checked(self):
        ref = {"src": "REF", "loc": "SERA.5005(a)"}
        self.put_src("P01", [self.rec(self.k, refs=[ref])])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.validate().errors, [])
        a = self.build()
        self.assertEqual(a["explanations"][self.k]["refs"], [ref])
        self.assertEqual(a["legalStateAsOf"], "2026-11-24")
        self.put_src("P01", [self.rec(self.k, status="verified", refs=[{"src": "REF", "loc": "SERA.5005(b)"}])])
        self.assertTrue(any("якоря" in e for e in self.validate().errors))

    def test_future_edition_marker_in_quote_rejected(self):
        q = "Statek powietrzny \u27e6PRZYSZŁA REDAKCJA\u27e7 to urządzenie"
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 1", "quote": q}])])
        self.assertTrue(any("будущей редакции" in e for e in self.validate().errors))
        self.assertTrue(any("будущей редакции" in e for e in self.validate(no_corpus=True).errors))

    def test_reference_only_quote_forbidden(self):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "REF", "loc": "SERA.5005", "quote": "x"}])])
        self.assertTrue(any("цитаты запрещены" in e for e in self.validate().errors))

    def test_duplicate_refs_collapse_in_the_asset_only(self):
        refs = [{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}, {"src": "LAW", "loc": "art. 2"},
                {"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE}]
        self.assertEqual(m.clean_refs(refs), [{"src": "LAW", "loc": "art. 1"}, {"src": "LAW", "loc": "art. 2"}])
        self.assertEqual(m.clean_refs(None), [])
        self.put_src("P01", [self.rec(self.k, refs=refs)])
        self.assertEqual(len(m.read_json(self.ctx.src_dir / "P01.json")[0]["refs"]), 3)   # the source is untouched

    def test_legal_state_is_the_newest_of_the_cited_sources(self):
        self.put_src("P01", [self.rec(self.k, refs=[{"src": "LAW", "loc": "art. 1", "quote": GOOD_QUOTE},
                                                    {"src": "REF", "loc": "SERA.5005(a)"}])])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.build()["legalStateAsOf"], "2026-11-24")   # REF has no legalState: its fetch date; not the older LAW date

    def test_owner_flag_never_reaches_the_asset(self):
        self.put_src("P01", [self.rec(self.k)])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.validate().errors, [])
        data = m.read_json(self.ctx.sources)
        data[0]["version"] = "Dz.U. test [ПРОВЕРИТЬ владельцем: URL]"
        jdump(self.ctx.sources, data)
        self.assertTrue(any("ПРОВЕРИТЬ" in e for e in self.validate().errors))
        data[0]["version"] = "Dz.U. test"
        data[0]["internal_note"] = "[ПРОВЕРИТЬ владельцем: URL]"   # internal fields never reach the asset
        jdump(self.ctx.sources, data)
        self.assertEqual(self.validate().errors, [])
        self.assertNotIn("internal_note", self.ctx.asset.read_text(encoding="utf-8") if self.ctx.asset.exists() else "")

    def test_legal_state_preferred(self):
        self.put_src("P01", [self.rec(self.k)])
        self.review("P01.r1.editor.json", [{"key": self.k, "verdict": "PASS"}])
        self.assertEqual(self.build()["legalStateAsOf"], "2026-09-16")


class RealAnchorsTest(unittest.TestCase):
    """Каждый ключ реальных anchors/*.json проходит грамматику своего вида (если файлы S1 есть)."""

    def test_all_real_anchor_keys_valid(self):
        mat = Path(__file__).resolve().parents[1]
        sources = {s["id"]: s for s in json.loads((mat / "sources.json").read_text(encoding="utf-8"))} \
            if (mat / "sources.json").exists() else {}
        files = sorted((mat / "anchors").glob("*.json"))
        if not files:
            self.skipTest("нет anchors/ (корпус не собран)")
        for f in files:
            kind = sources[f.stem]["kind"]
            bad = [k for k in json.loads(f.read_text(encoding="utf-8"))["anchors"] if not m.loc_valid(kind, k)]
            self.assertEqual(bad[:5], [], f.name)


class LocTest(unittest.TestCase):
    def test_statute_numbers(self):
        for loc in ("art. 67fa", "art. 156zd ust. 2", "art. 87[1]", "art. 87[1a] ust. 3 pkt 2", "art. 5 ust. 1a pkt 2b"):
            self.assertTrue(m.loc_valid("statute", loc), loc)
        for loc in ("art.", "art. 87[", "art. 87[]", "art. x1", "art. 5 pkt", "art. 5 ust. 1 ust. 2", "art 5", "art. 5; drop"):
            self.assertFalse(m.loc_valid("statute", loc), loc)

    def test_grammar(self):
        self.assertTrue(m.loc_valid("statute", "art. 128 ust. 1 pkt 2"))
        self.assertFalse(m.loc_valid("statute", "SERA.5005"))
        self.assertTrue(m.loc_valid("eu_reg", "SERA.5005(a)(1)"))
        self.assertTrue(m.loc_valid("eu_reg", "FCL.205.A"))
        self.assertTrue(m.loc_valid("eu_reg", "NCO.GEN.105"))
        self.assertTrue(m.loc_valid("aip", "ENR 1.2 pkt 2.1"))
        self.assertFalse(m.loc_valid("aip", "ENR"))

    def test_new_locator_forms(self):
        good = {
            "statute": ["załącznik 1", "załącznik 5a", "załącznik 6 pkt 3.14", "załącznik 1 pkt 1.1"],
            "eu_reg": ["art. 2 pkt 12", "art. 3 ust. 1 pkt 2", "załącznik I", "załącznik", "dodatek 1", "załącznik I dodatek 3",
                       "dodatek 6 pkt 2.2", "załącznik I dodatek 3 pkt 13", "załącznik II pkt 4.1", "FCL.205.A",
                       "SERA.5005(b)(1)(i)", "MED.A.030", "ORA.AeMC.215", "21.A.3A", "M.A.201", "145.A.30", "66.B.100"],
            "easa": ["Article 2", "Article 2(12)", "Article 2(129a)", "GM1 Article 2(12)", "GM1 Article 2", "Appendix 4",
                     "Appendix 1 pkt 1.2.1", "AMC1 SERA.5005(f)", "SERA.5005"],
        }
        bad = {
            "statute": ["załącznik", "załącznik I", "załącznik 1 pkt", "załącznik 1 pkt 1."],
            "eu_reg": ["załącznik i", "dodatek", "dodatek 1 dodatek 2", "załącznik I pkt", "załącznik Ix", "art. 2 pkt", "1.A.3", "21.", "załączniki"],
            "easa": ["Article", "Article 2()", "Appendix", "Appendix 1 pkt", "GM Article x", "article 2"],
        }
        for kind, locs in good.items():
            for loc in locs:
                self.assertTrue(m.loc_valid(kind, loc), (kind, loc))
        for kind, locs in bad.items():
            for loc in locs:
                self.assertFalse(m.loc_valid(kind, loc), (kind, loc))

    def test_new_parents(self):
        self.assertEqual(m.loc_parents("załącznik 1 pkt 1.1"), ["załącznik 1"])
        self.assertEqual(m.loc_parents("art. 3 ust. 1 pkt 2"), ["art. 3 ust. 1", "art. 3"])
        self.assertEqual(m.loc_parents("załącznik I dodatek 3 pkt 13"), ["załącznik I dodatek 3", "załącznik I"])
        self.assertEqual(m.loc_parents("dodatek 6 pkt 2.2"), ["dodatek 6"])
        self.assertEqual(m.loc_parents("dodatek 1"), [])
        self.assertEqual(m.loc_parents("Article 2(129a)"), ["Article 2"])
        self.assertEqual(m.loc_parents("GM1 Article 2(12)"), ["GM1 Article 2"])
        self.assertEqual(m.loc_parents("Appendix 1 pkt 1.2.1"), ["Appendix 1"])

    def test_aip_locators(self):
        for loc in ("ENR 1.2", "GEN 2.2", "ENR 5.2.1", "ENR 1.2 pkt 3", "ENR 1.2 pkt 3.1.2", "GEN 2.2 CBA", "GEN 2.2 A/A",
                    "ENR 5.2.1 TSA", "ENR 1.4 klasa C"):
            self.assertTrue(m.loc_valid("aip", loc), loc)
        for loc in ("ENR", "ENR 1.2 pkt", "ENR 1.2 pkt 3.", "ENR 1.4 klasa H", "ENR 1.2 cba", "enr 1.2", "ENR 1.2 pkt 3 pkt 4"):
            self.assertFalse(m.loc_valid("aip", loc), loc)
        self.assertEqual(m.loc_parents("ENR 1.2 pkt 3.1.2"), ["ENR 1.2 pkt 3.1", "ENR 1.2 pkt 3", "ENR 1.2"])
        self.assertEqual(m.loc_parents("ENR 1.2 pkt 3"), ["ENR 1.2"])
        self.assertEqual(m.loc_parents("GEN 2.2 CBA"), ["GEN 2.2"])
        self.assertEqual(m.loc_parents("ENR 1.4 klasa C"), ["ENR 1.4"])
        self.assertEqual(m.loc_parents("ENR 1.2"), [])

    def test_easa_appendix_to_amc(self):
        self.assertTrue(m.loc_valid("easa", "Appendix 1 to AMC1 SERA.14001"))
        self.assertTrue(m.loc_valid("easa", "Appendix 1 to AMC1 SERA.6005(c)"))
        self.assertFalse(m.loc_valid("easa", "Appendix 1 to X"))
        self.assertEqual(m.loc_parents("Appendix 1 to AMC1 SERA.6005(c)"), [])

    def test_parents(self):
        self.assertEqual(m.loc_parents("art. 5 ust. 2 pkt 3"), ["art. 5 ust. 2", "art. 5"])
        self.assertEqual(m.loc_parents("SERA.5005(a)(1)"), ["SERA.5005(a)", "SERA.5005"])
        self.assertEqual(m.loc_parents("art. 5"), [])


if __name__ == "__main__":
    unittest.main()
