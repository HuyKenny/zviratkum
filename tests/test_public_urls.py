"""Public listing URLs (zv/urls.py), wet food out of dry-food listings, sample packs out of "od X Kč"."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import listings as L, taxonomy as T, urls as U  # noqa: E402


class PublicUrls(unittest.TestCase):
    def test_exact_paths_pagination_and_children_move(self):
        self.assertEqual(U.public('<a href="/kocky/pelisky/skrabadla/">'), '<a href="/kocky/skrabadla/">')
        self.assertEqual(U.public("/kocky/pelisky/skrabadla/strana/2/"), "/kocky/skrabadla/strana/2/")
        self.assertEqual(U.public("/kocky/pelisky/skrabadla-xxl/"), "/kocky/skrabadla-xxl/")
        self.assertEqual(U.public("/teraristika/akvaria/"), "/teraristika/teraria-a-technika/")
        self.assertEqual(U.public("/teraristika/akvaria/teraria/"), "/teraristika/teraria/")
        self.assertEqual(U.public("/teraristika/akvaria/osvetleni/"), "/teraristika/teraria-a-technika/osvetleni/")
        self.assertEqual(U.public("/teraristika/akvaria/strana/3/"), "/teraristika/teraria-a-technika/strana/3/")
        self.assertEqual(U.public("/akvaristika/pelisky/dekorace/"), "/akvaristika/dekorace-do-akvaria/")

    def test_page_files_move_with_their_url(self):
        self.assertEqual(U.public_file("/kocky/pelisky/skrabadla/index.html"), "/kocky/skrabadla/index.html")
        self.assertEqual(U.public_file("/kocky/pelisky/skrabadla/strana/2/index.html"), "/kocky/skrabadla/strana/2/index.html")
        self.assertEqual(U.public_file("/kocky/pece/toalety/index.html"), "/kocky/toalety/index.html")
        self.assertEqual(U.public_file("/teraristika/akvaria/osvetleni/index.html"), "/teraristika/teraria-a-technika/osvetleni/index.html")
        self.assertEqual(U.public_file("/kocky/pelisky/index.html"), "/kocky/pelisky/index.html")
        self.assertEqual(U.public_file("/feed.json"), "/feed.json")

    def test_dynamic_redirects_come_after_every_static_rule(self):
        text = U.redirect_rules() + "/produkt/a/ /psi/ 301\n/produkt/b/ /kocky/ 301\n"
        lines = U.order_redirects(text).splitlines()
        first_dynamic = next(i for i, line in enumerate(lines) if "*" in line)
        self.assertTrue(all("*" in line for line in lines[first_dynamic:]))
        self.assertIn("/produkt/b/ /kocky/ 301", lines[:first_dynamic])
        self.assertEqual(sorted(lines), sorted(line for line in text.splitlines() if line))
        self.assertLessEqual(len(lines) - first_dynamic, 100)

    def test_unrelated_paths_stay(self):
        for path in ("/kocky/pelisky/", "/psi/pelisky/", "/akvaristika/akvaria/",
                     "/hlodavci/pece/toalety/", "/kocky/pece/", "/produkt/kocky-pelisky-skrabadla-x/"):
            self.assertEqual(U.public(path), path)

    def test_every_public_url_is_unique_and_redirects_point_forward(self):
        self.assertEqual(len(set(U.MOVES.values())), len(U.MOVES))
        self.assertFalse(set(U.MOVES.values()) & set(U.MOVES))
        rules = U.redirect_rules().splitlines()
        self.assertIn("/kocky/pelisky/skrabadla/ /kocky/skrabadla/ 301", rules)
        self.assertIn("/teraristika/akvaria/* /teraristika/teraria-a-technika/:splat 301", rules)
        # static rules come before the dynamic ones, the moved-parent catch-all comes last
        first_dynamic = next(i for i, r in enumerate(rules) if "*" in r)
        self.assertTrue(all("*" not in r for r in rules[:first_dynamic]))
        self.assertTrue(all("*" in r for r in rules[first_dynamic:]))
        self.assertLessEqual(sum("*" in r for r in rules), 100)     # Workers static assets: 100 dynamic redirects
        only = U.redirect_rules(lambda path: path == "/kocky/skrabadla/")
        self.assertEqual(only, "/kocky/pelisky/skrabadla/ /kocky/skrabadla/ 301\n"
                               "/kocky/pelisky/skrabadla/strana/* /kocky/skrabadla/strana/:splat 301\n")


class DoubledSlugs(unittest.TestCase):
    def test_child_slug_no_longer_repeats_parent(self):
        for old, new in U.MOVES.items():
            parts = old.strip("/").split("/")
            if len(parts) == 3 and parts[1] == parts[2]:
                self.assertNotEqual(new.strip("/").split("/")[-1], parts[2])
        self.assertEqual(U.public("/psi/klece/klece/"), "/psi/klece/klece-pro-psy/")
        self.assertEqual(U.public("/psi/klece/"), "/psi/klece/")
        self.assertEqual(U.public("/psi/klece/ohradky/"), "/psi/klece/ohradky/")
        self.assertEqual(U.public_file("/psi/klece/klece/index.html"), "/psi/klece/klece-pro-psy/index.html")


class WetFoodAndSamples(unittest.TestCase):
    def test_pouches_and_pates_in_a_granule_branch_are_wet_food(self):
        for title in ("MONGE GRILL Dog PUPPY/JUNIOR Kapsička kuře/krůta 100g/24bal",
                      "ANIMONDA paštika Vom Feinsten MINI - kuře, husa pro psy 100g", "Petkult Konz. Junior Krůta - 400g"):
            self.assertEqual(T.classify("Psi | Krmivo | Granule pro psy", title)["category"], "mokre-krmivo", title)

    def test_dry_bags_with_a_free_pouch_stay_granules(self):
        for title in ("HILL'S Puppy Large Breed Chicken 14,5 kg + 4x370 g kapsička ZDARMA",
                      "Brit Care granule + paštika zdarma", "Calibra Dog Premium Line Junior Large 100g"):
            self.assertEqual(T.classify("Psi | Granule pro psy", title)["category"], "granule", title)

    def test_samples_do_not_set_the_lowest_price(self):
        def v(title, price, grams):
            return {"title": title, "min_h": price, "fresh": True, "category": "granule", "offers": [],
                    "size": {"unit": "g", "total": grams}}
        items = [v("Calibra Dog 100g", 2000, 100), v("RufRuf Vzorek (100g)", 3900, 100), v("Brit Premium 3kg", 18400, 3000)]
        self.assertEqual(L.facts(items)["min_h"], 18400)
        self.assertEqual(L.facts(items[:2])["min_h"], 2000)              # nothing else on offer: the sample counts
        self.assertEqual(L.facts([dict(items[0], category="mokre-krmivo")])["min_h"], 2000)


if __name__ == "__main__":
    unittest.main()


class ProductSummary(unittest.TestCase):
    def test_summary_uses_only_measured_figures_in_czech(self):
        from zv import seo as SEO
        s = SEO.product_summary("Brit Premium Adult M 3 kg", 3, 18400, 29500, "Zoohit", "61,33 Kč/kg",
                                better_pack=("15 kg", "48,93 Kč/kg"), other_sizes=["15 kg"],
                                history=[("2026-12-01", 19900)] + [("2026-12-0%d" % i, 18400) for i in range(2, 9)])
        self.assertIn("ve 3 obchodech za 184 Kč až 295 Kč", s.replace(" ", " "))
        self.assertIn("Nejlevnější nabídku má Zoohit, o 111 Kč méně", s.replace(" ", " "))
        self.assertIn("balení 15 kg (48,93 Kč/kg)", s)
        self.assertIn("nejnižší cena, kterou jsme zaznamenali", s)
        one = SEO.product_summary("Pelíšek", 1, 49900, 49900, "Fera24")
        self.assertTrue(one.startswith("Pelíšek teď nabízí Fera24 za 499"))
        self.assertIn("v 5 obchodech", SEO.product_summary("X", 5, 100, 200, "A"))
        d = SEO.fit_sentences(s)
        self.assertLessEqual(len(d), 155)
        self.assertTrue(d.endswith("."))


class BuyingGuideLinks(unittest.TestCase):
    def test_links_only_to_published_guides(self):
        from zv.category_content import buying_guide_links, BUYING_GUIDES
        published = {"/poradna/jak-vybrat-granule-pro-psa/"}
        html = buying_guide_links("pes", "granule", None, published)
        self.assertIn('href="/poradna/jak-vybrat-granule-pro-psa/"', html)
        self.assertNotIn("kolik-granuli", html)
        self.assertEqual(buying_guide_links("pes", "granule", None, set()), "")
        labels = [label for rows in BUYING_GUIDES.values() for _, label in rows]
        self.assertEqual(len(labels), len(set(labels)))
