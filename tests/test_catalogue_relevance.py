"""Catalogue and reachability regressions from the real December inventory."""
import io
from unittest.mock import patch
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build as B
from zv import catalog as C, listings as L, taxonomy as T
from test_core import LIMITS, NOW, SHOPS, offer, raw
from zv.category_content import guide_for, render_guide


class CatalogueRelevance(unittest.TestCase):
    def test_cat_enclosures_are_not_accessories_or_travel(self):
        for title, expected in (
            ("Miska, keramická, 0,2 l", "misky"),
            ("Komponenty Rody 3-toaleta bílá Zolux", "pece"),
            ("Sada hraček pro kočky mramorové klece", "hracky"),
            ("Autosedačka luxusní pro psy a kočky", "cestovani"),
            ("Skládací ohrádka pro psy a kočky", "klece"),
            ("Venkovní výběh pro kočky 160 cm", "klece"),
        ):
            self.assertEqual(T.classify("Kočky | Klece", title)["category"], expected, title)
        self.assertEqual(T.classify("Kočky | Klece", "Komponenty Rody 3-toaleta bílá Zolux")["species"], "hlodavci")

    def test_merged_bowl_does_not_inherit_the_wrong_shops_cage_branch(self):
        title = "Miska, keramická, 0,2 l/průměr 12 cm, zelená/béžová"
        a = offer("a", "1", title, 15900, "08595602581887", cat="Chovatelství | Klece a výběhy")
        b = offer("b", "2", title + " pro kočky", 16900, "08595602581887", cat="Kočky | Misky")
        for price in (15900, 17500):
            a["p"] = price
            products, _, _ = C.build(raw(a, b), {}, LIMITS, SHOPS, NOW)
            self.assertEqual(len(products), 1)
            item = products[0]
            self.assertEqual((item["species"], item["category"]), ("kocka", "misky"))
            self.assertTrue(B.comparable(item))
        self.assertEqual(T.enclosure_category("kocka", "klece", "Voliéra pro kočky + miska"), "klece")
        self.assertEqual(T.enclosure_category("ptaci", "klece", "Koupací miska"), "klece")

    def test_only_a_previously_bound_in_stock_variant_can_take_a_reserve_slot(self):
        stock = [offer("a", str(i), f"Granule pro psy typ {i}", 10000) for i in range(4)]
        target = offer("b", "2", "Zachovat model", 20000, "08595602581887", cat="Psi | Výcvik")
        slug = "zachovat-model"
        prior = {"slugs": {"g:08595602581887": slug}}
        limits = dict(LIMITS, max_products=1)

        def selected(previous):
            products, _, _ = C.build(raw(*stock, target), previous, limits, SHOPS, NOW, preserved={slug})
            self.assertEqual(len(products), 1)
            self.assertFalse(B.comparable(products[0]))
            return products[0]["slug"]

        self.assertNotEqual(selected({}), slug)
        self.assertEqual(selected(prior), slug)
        target["av"] = "out_of_stock"
        self.assertNotEqual(selected(prior), slug)

    def test_preservation_does_not_displace_a_protected_comparison(self):
        inputs = [offer("a", "1", "Granule pro psy typ A", 10000, "08595602581887"),
                  offer("b", "1", "Granule pro psy typ A", 20000, "08595602581887"),
                  offer("b", "2", "Zachovat model", 10000, "08595602581894")]
        prior = {"slugs": {"g:08595602581894": "zachovat-model"}}
        products, _, _ = C.build(raw(*inputs), prior, dict(LIMITS, max_products=1), SHOPS,
                                 NOW, preserved={"zachovat-model"})
        self.assertEqual(len(products), 1)
        self.assertTrue(B.comparable(products[0]))

    def test_horse_rugs_and_masks_are_separate(self):
        rule = next(row for row in L.selections("kone") if row["slug"] == "masky-proti-hmyzu")
        for title in ("Výběhová termo deka Classic 200g", "Liner zateplená deka 100g pod výběhovky",
                      "Deka proti hmyzu s krkem a maskou QHP"):
            self.assertEqual(T.classify("Koně | Výběhy", title)["category"], "jezdectvi")
            self.assertFalse(L.matches_selection({"title": title}, rule))
        self.assertTrue(L.matches_selection({"title": "Maska proti hmyzu s ušima Cob"}, rule))
        self.assertEqual(T.classify("Koně | Podestýlky", "SANDEZIA suchá dezinfekcia 10 kg")["category"], "pece")

    def test_aquarium_feed_not_inferred_from_the_shape(self):
        for title in ("JBL ProNovo Bel Grano M", "JBL ProNovo Guppy Grano S",
                      "JBL ProNovo Insect Stick S", "sera Cichlids Sticks Nature"):
            self.assertEqual(T.classify("Akvaristika | Pamlsky", title)["category"], "krmivo")
        self.assertEqual(T.classify("Psi | Pamlsky", "Dentální tyčinky pro psy")["category"], "pamlsky")

    def test_brand_only_links_to_existing_pages(self):
        items = [dict(fresh=True, species=sp, category=c) for sp, c in
                 (("farma", "pamlsky"), ("hlodavci", "mokre-krmivo"), ("hlodavci", "krmivo"))]
        html = L.brand_navigation("Test", items, [("/psi/granule/unknown/", "Missing")], {"/hlodavci/krmivo/"})
        self.assertIn('href="/hlodavci/krmivo/"', html)
        self.assertEqual(html.count("href="), 1)

    def test_replacements_never_shadow_returning_pages(self):
        target = "/kone/jezdectvi/deky/"
        old = "/kone/klece/"
        self.assertIn(f"{old} {target} 302", L.reclassified_redirects({target}))
        self.assertFalse(L.reclassified_redirects({old, target}))
        self.assertFalse(L.reclassified_redirects(set()))

    def test_species_guides_and_links(self):
        ids = {guide_for(sp, "klece")["profile_id"] for sp in ("pes", "kocka", "ptaci", "hlodavci", "farma")}
        self.assertEqual(len(ids), 5)
        for sp, category in (("kocka", "klece"), ("pes", "klece"), ("farma", "klece"),
                             ("kone", "stelivo"), ("kone", "hracky"), ("kone", "vycvik"), ("kocka", "obleceni")):
            html = render_guide("Test", sp, category, None, {"/ptaci/klece/", "/hlodavci/klece/"})
            for word in ("králík", "dráhu letu", "Oblečení pro psa", 'href="/ptaci/', 'href="/hlodavci/'):
                self.assertNotIn(word, html)
        html = render_guide("Test", "ptaci", "misky", None, {"/ptaci/misky/krmitka/", "/hlodavci/misky/napajecky/"})
        self.assertIn('href="/ptaci/misky/krmitka/"', html)
        self.assertNotIn('href="/hlodavci/', html)

    def test_guides_use_real_fresh_examples_and_yield_to_full_listings(self):
        cat = "/kocky/klece/"
        horse = "/kone/jezdectvi/masky-proti-hmyzu/"
        lists = {("kocka", None): [dict(category="klece", fresh=True), dict(category="klece", fresh=False)],
                 ("kone", "jezdectvi"): [dict(title="Deka proti hmyzu s maskou", fresh=True),
                                          dict(title="Maska proti mouchám pro koně", fresh=True)]}
        guides = B.retained_guides(lists, {"kocka": [], "kone": []})
        self.assertEqual(set(guides), {cat, horse})
        for path in (cat, horse):
            self.assertEqual(len(guides[path][-1]), 1)
        self.assertIn(cat, B.guide_navigation(guides, "kocka"))
        self.assertIn(horse, B.guide_navigation(guides, "kone", "jezdectvi"))
        lists[("kocka", "klece")] = [dict(fresh=True)] * 6
        self.assertFalse(B.retained_guides(lists, {"kocka": [], "kone": [{"path": horse}]}))

    @patch("sys.stdout", new=io.StringIO())
    def test_disconnected_cycles_and_missing_targets_block_publish(self):
        out = B.Out()
        out.links = {"/": set(), "/x/": {"/y/"}, "/y/": {"/x/"}}
        out.pages = set(out.links)
        out.sitemap = list(out.pages)
        with self.assertRaises(ValueError):
            out.report_links()
        out.links["/"].add("/x/")
        out.report_links()
        out.links["/y/"].add("/missing/")
        with self.assertRaises(ValueError):
            out.report_links()


if __name__ == "__main__":
    unittest.main()
