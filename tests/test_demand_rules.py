"""Reviewed demand selections must retain explicit evidence and stable URLs."""
import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import listings as L
from test_listings import product


def rule(slug="test", **extra):
    return dict({"species": ["pes"], "parent": "granule", "slug": slug,
                 "label": "Výběr granulí", "intro": "Porovnání doloženého výběru.",
                 "icon": "food", "fields": {}}, **extra)


@contextmanager
def rule_files(files):
    """Exercise the real JSON loader in an isolated reviewed-rule directory."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        directory = root / "data/categories"
        directory.mkdir(parents=True)
        for name, specs in files.items():
            data = {"version": 1, "reviewed": "2026-12-06", "sources": [], "selections": specs}
            (directory / name).write_text(json.dumps(data), encoding="utf-8")
        L._additional_selections.cache_clear()
        L.selections.cache_clear()
        try:
            with mock.patch.object(L, "__file__", str(root / "scripts/zv/listings.py")):
                yield
        finally:
            L._additional_selections.cache_clear()
            L.selections.cache_clear()


class ExplicitDemandEvidence(unittest.TestCase):
    def test_brand_matches_exact_normalized_field_without_guessing_from_title(self):
        spec = rule(brands=["Hill's"])
        self.assertTrue(L.matches_selection(product("a", brand="  HILL’S  "), spec))
        self.assertFalse(L.matches_selection(product("a", brand="Hillside", title="Hill's granule"), spec))
        self.assertFalse(L.matches_selection(product("a", brand="", title="Hill's granule"), spec))
        self.assertFalse(L.matches_selection(product("a", brand="Brit Care"), rule(brands=["Brit"])))
        self.assertTrue(L.matches_selection(product("a", brand="RoyalCanin"), rule(brands=["Royal Canin"])))

    def test_brand_and_series_are_both_required(self):
        spec = rule(brands=["Brit", "Brit Care"], all_patterns=[r"\bcare\b"])
        self.assertTrue(L.matches_selection(product("a", brand="Brit", title="Care Adult 12 kg"), spec))
        self.assertFalse(L.matches_selection(product("a", brand="Brit", title="Premium Adult 12 kg"), spec))
        self.assertFalse(L.matches_selection(product("a", brand="Calibra", title="Brit Care Adult"), spec))

    def test_brand_alias_evidence_keeps_the_canonical_brand_context(self):
        spec = rule(brands=["Brit", "Royal Canin"], all_patterns=[r"\bgrain[ -]?free\b"])
        row = product("a", brand="Brit", title="Adult 12 kg", category_titles=["Royal Canin Adult Grain Free"])
        self.assertFalse(L.matches_selection(row, spec))
        row["category_titles"] = ["Grain Free Adult 12 kg"]
        self.assertFalse(L.matches_selection(row, spec))
        row["category_titles"] = ["Britax Adult Grain Free"]
        self.assertFalse(L.matches_selection(row, spec))
        row["category_titles"] = ["Brit Adult Grain Free 12 kg"]
        self.assertTrue(L.matches_selection(row, spec))
        row.update(brand="RoyalCanin", category_titles=["Royal Canin Adult Grain Free"])
        self.assertTrue(L.matches_selection(row, spec))

    def test_all_conditions_must_appear_in_one_allowed_product_name(self):
        spec = rule(parent="misky", pattern=r"\bmisk\w*", all_patterns=[r"\bkeramic\w*"])
        row = product("a", "misky", title="Miska pro psy", category_titles=["Keramická série Basic"])
        self.assertFalse(L.matches_selection(row, spec))
        row["category_titles"] = ["Keramická miska pro psy"]
        self.assertTrue(L.matches_selection(row, spec))
        row.update(category_titles=[], desc="Keramická miska pro psy")
        self.assertFalse(L.matches_selection(row, spec))

    def test_canonical_exclusion_cannot_be_rescued_by_other_evidence(self):
        spec = rule(brands=["Brit"], all_patterns=[r"\bgrain[ -]?free\b"], exclude=r"\bvzorek\b")
        row = product("a", brand="Brit", title="Vzorek Adult", category_titles=["Brit Adult Grain Free"])
        self.assertFalse(L.matches_selection(row, spec))
        row.update(title="Adult", category_titles=["Brit Grain Free vzorek"])
        self.assertFalse(L.matches_selection(row, spec))


class ReviewedRuleLoader(unittest.TestCase):
    def test_new_evidence_and_demand_metadata_load(self):
        demand = {"keyword": "granule brit", "volume": 100, "source": "ahrefs", "checked": "2026-12-06"}
        specs = [rule("brand", brands=["Brit"], demand=demand), rule("material", all_patterns=[r"keramick", r"miska"])]
        with rule_files({"demand-test.json": specs}):
            actual = L._additional_selections()["pes"]
            self.assertEqual(len(actual), 2)
            self.assertEqual(actual[0]["demand"], demand)

    def test_invalid_or_empty_evidence_is_rejected(self):
        invalid = [rule(brands="Brit"), rule(brands=[]), rule(brands=["+&"]),
                   rule(all_patterns="miska"), rule(all_patterns=[]), rule(all_patterns=[""]),
                   rule(pattern="miska", demand={"keyword": "miska", "volume": -1, "source": "ahrefs", "checked": "2026-12-06"}),
                   rule(pattern="miska", demand={"keyword": "miska", "volume": True, "source": "ahrefs", "checked": "2026-12-06"})]
        for spec in invalid:
            with self.subTest(spec=spec), rule_files({"demand-test.json": [spec]}):
                with self.assertRaises(ValueError):
                    L._additional_selections()

    def test_existing_url_precedes_new_alphabetically_earlier_rule_file(self):
        old = rule("puvodni", parent="cestovani", pattern=r"přepravka")
        new = rule("nova", parent="cestovani", pattern=r"přepravka")
        rows = [product(str(n), "cestovani", title="Přepravka pro psy") for n in range(6)]
        rows += [product("other", "cestovani", title="Rampa do auta")]
        with rule_files({"demand-first.json": [new], "pets.json": [old]}):
            diagnostics = []
            children = L.child_lists("pes", L.primary_lists(rows), diagnostics=diagnostics)
            self.assertEqual([child["slug"] for child in children], ["puvodni"])
            duplicate = next(row for row in diagnostics if row["slug"] == "nova")
            self.assertEqual(duplicate["reason"], "duplicate")
            self.assertEqual(duplicate["duplicate_of"], "/psi/cestovani/puvodni/")


class PublicationDiagnostics(unittest.TestCase):
    def test_every_reviewed_rule_has_an_explained_outcome(self):
        rows = [product(f"current-{n}", title="Current") for n in range(6)]
        rows += [product("stale", title="Old", fresh=False), product("other", title="Other")]
        specs = [rule("current", pattern="Current"), rule("duplicate", pattern="Current"),
                 rule("empty", pattern="Missing"), rule("stale", pattern="Old"),
                 rule("whole", pattern="."), rule("absent-parent", parent="pece", pattern=".")]
        with mock.patch.object(L, "selections", return_value=specs):
            diagnostics = L.selection_diagnostics("pes", L.primary_lists(rows))
            by_slug = {row["slug"]: row for row in diagnostics}
            self.assertEqual(len(diagnostics), len(specs))
            self.assertEqual(by_slug["current"]["reason"], "published")
            self.assertEqual(by_slug["current"]["fresh_count"], 6)
            self.assertEqual(by_slug["duplicate"]["reason"], "duplicate")
            self.assertEqual(by_slug["empty"]["reason"], "no_matches")
            self.assertEqual(by_slug["stale"]["reason"], "below_minimum")
            self.assertEqual(by_slug["stale"]["matched_count"], 1)
            self.assertEqual(by_slug["stale"]["fresh_count"], 0)
            self.assertEqual(by_slug["whole"]["reason"], "same_as_parent")
            self.assertEqual(by_slug["absent-parent"]["reason"], "parent_not_published")
            self.assertTrue(all("items" not in row and "offers" not in row for row in diagnostics))
            self.assertEqual(L.child_lists("pes", L.primary_lists(rows))[0]["slug"], "current")

    def test_five_fresh_items_never_gain_a_demand_exception(self):
        rows = [product(str(n), brand="Brit", fresh=n < 5) for n in range(6)]
        rows += [product("other", brand="Calibra")]
        demand = {"keyword": "brit granule", "volume": 10000, "source": "ahrefs", "checked": "2026-12-06"}
        with mock.patch.object(L, "selections", return_value=[rule(brands=["Brit"], demand=demand)]):
            diagnostic = L.selection_diagnostics("pes", L.primary_lists(rows))[0]
            self.assertEqual(diagnostic["reason"], "below_minimum")
            self.assertEqual(diagnostic["matched_count"], 6)
            self.assertEqual(diagnostic["fresh_count"], 5)
            self.assertEqual(diagnostic["demand"], demand)


if __name__ == "__main__":
    unittest.main()
