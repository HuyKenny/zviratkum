"""Meaningful publication and comparison boundaries for the expanded finite tree."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import listings as L
from test_listings import Elements, product


class CategoryDepth(unittest.TestCase):
    def test_all_animal_groups_have_distinct_reviewed_intents(self):
        for sp in L.SPECIES_SLUG:
            specs = L.selections(sp)
            self.assertTrue(specs, sp)
            self.assertEqual(len(specs), len({(s["parent"], s["slug"]) for s in specs}), sp)
            self.assertTrue(all("{animal}" not in s["label"] + s["intro"] for s in specs), sp)

    def test_equipment_headings_name_the_actual_use_for_each_animal(self):
        self.assertEqual(L.category_title("ryby", "pelisky"), "Úkryty a dekorace pro akvarijní ryby")
        self.assertEqual(L.short_name("ryby", "misky"), "Krmítka a dávkovače krmiva")
        for sp in ("ryby", "ptaci", "hlodavci", "teraristika", "farma"):
            self.assertNotIn("fontány", L.category_title(sp, "misky"))
        self.assertIn("fontány", L.category_title("kocka", "misky"))

    def test_six_fresh_products_are_required_not_one_fresh_and_five_stale(self):
        rows = [product(str(n), fresh=n < 5) for n in range(7)]
        self.assertEqual(L.primary_lists(rows), {})
        rows[5]["fresh"] = True
        self.assertIn(("pes", "granule"), L.primary_lists(rows))

    def test_children_require_six_fresh_matching_products(self):
        rows = [product(f"puppy-{n}", life_stage="mlady", fresh=n < 5) for n in range(7)]
        rows += [product(f"adult-{n}") for n in range(7)]
        children = L.child_lists("pes", L.primary_lists(rows))
        self.assertNotIn("pro-stenata", {c["slug"] for c in children})

    def test_a_single_food_format_still_has_an_animal_specific_food_parent(self):
        rows = [product(f"budgie-{n}", species="ptaci", title=f"Granule pro andulky {n}") for n in range(6)]
        rows += [product(f"canary-{n}", species="ptaci", title=f"Granule pro kanáry {n}") for n in range(2)]
        lists = L.primary_lists(rows)
        child = next(c for c in L.child_lists("ptaci", lists) if c["slug"] == "pro-andulky")
        self.assertEqual(len(child["items"]), 6)
        self.assertEqual(L.canonical_parent("ptaci", "granule", lists), "/ptaci/krmivo/")
        self.assertIsNone(L.canonical_parent("pes", "granule", lists))

    def test_rabbit_food_includes_explicit_granules_and_other_foods(self):
        rows = [product(f"rabbit-{n}", species="hlodavci", title=f"Granule pro králíky Model {n}") for n in range(6)]
        rows += [product(f"hay-{n}", "krmivo", "hlodavci", title=f"Seno luční {n}") for n in range(6)]
        lists = L.primary_lists(rows)
        self.assertEqual(len(lists[("hlodavci", "krmivo")]), 12)
        children = L.child_lists("hlodavci", lists)
        rabbit = next(c for c in children if c["slug"] == "pro-kraliky")
        self.assertEqual({v["category"] for v in rabbit["items"]}, {"granule"})
        links = L.category_entries("hlodavci", lists, children, "krmivo")
        self.assertIn(rabbit["path"], {c["path"] for c in links})

    def test_aliases_need_explicit_evidence_and_cannot_override_a_canonical_exclusion(self):
        spec = next(s for s in L.selections("pes") if s["slug"] == "prepravky")
        row = product("a", "cestovani", title="Atlas 20", category_titles=["Přepravka pro psy Atlas 20"])
        self.assertTrue(L.matches_selection(row, spec))
        row["title"] = "Náhradní dvířka do přepravky Atlas 20"
        self.assertFalse(L.matches_selection(row, spec))
        row.update(title="Atlas 20", category_titles=[], description="Přepravka pro psy Atlas 20")
        self.assertFalse(L.matches_selection(row, spec))
        row["category_titles"] = ["Náhradní dvířka do přepravky"]
        self.assertFalse(L.matches_selection(row, spec))

    def test_directory_has_crawlable_links_to_every_published_child(self):
        rows = [product(f"puppy-{n}", life_stage="mlady") for n in range(6)]
        rows += [product(f"adult-{n}") for n in range(6)]
        lists = L.primary_lists(rows)
        children = {"pes": L.child_lists("pes", lists)}
        html = L.category_directory(lists, children)
        links = {a["href"] for tag, a in Elements(html).tags if tag == "a"}
        self.assertTrue({c["path"] for c in children["pes"]} <= links)
        self.assertIn('<details class="category-directory-group">', html)
        known = {"/psi/", "/psi/granule/", "#psi"} | {c["path"] for c in children["pes"]}
        self.assertTrue(links <= known)


class ComparisonEvidence(unittest.TestCase):
    def offer(self, shop, price, eligible=True):
        return dict(shop=shop, p=price, eligible=eligible)

    def test_comparison_never_presents_unrelated_variants_as_a_saving(self):
        rows = [product("a", title="Model A", offers=[self.offer("a", 10000)]),
                product("b", title="Model B", offers=[self.offer("b", 50000)])]
        self.assertEqual(L.price_examples(rows), "")

    def test_price_examples_use_distinct_current_shops_for_the_exact_product(self):
        rows = [product("a", title='Model <A>', offers=[self.offer("a", 10090), self.offer("b", 12000),
                       self.offer("a", 99999), self.offer("old", 500, False)]),
                product("b", fresh=False, offers=[self.offer("a", 50), self.offer("b", 999999)])]
        html = L.price_examples(rows)
        self.assertIn("2 obchodů", html)
        self.assertIn("100,90", html)
        self.assertIn("120", html)
        self.assertNotIn("999", html)
        self.assertIn("Model &lt;A&gt;", html)
        self.assertIn('/produkt/a/#nabidky', html)
        self.assertIn("bez dopravy", html)
        self.assertNotIn("úspora", html.lower())
        self.assertEqual(L.facts(rows)["compared"], 1)

    def test_one_shop_duplicates_are_not_a_comparison(self):
        row = product("a", offers=[self.offer("a", 10000), self.offer("a", 20000)])
        self.assertEqual(L.price_examples([row]), "")
        self.assertEqual(L.facts([row])["compared"], 0)


if __name__ == "__main__":
    unittest.main()
