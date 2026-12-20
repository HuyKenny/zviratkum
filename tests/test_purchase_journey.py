"""The primary purchase action must use the cheapest eligible existing CJ offer."""
import copy
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
import build


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


class PurchaseJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shops = build.S.all_shops()
        cls.limits = build.S.limits()
        variants, _, _ = build.C.build(build.load_raw(True), {}, cls.limits, cls.shops)
        cls.base = next(v for v in variants if v["species"] == "pes" and v["category"] == "granule"
                        and len([o for o in v["offers"] if o["eligible"]]) >= 2)
        cls.site = build.Site("production", "", [], "test", cls.base["offers"][0]["at"])

    def render(self, product, category_paths=None):
        return build.product_page(self.site, product, self.shops, self.limits, {},
                                  {product["slug"]: product}, product["offers"][0]["at"],
                                  ["pes"], category_paths)

    @staticmethod
    def links(html, placement=None):
        parser = Links()
        parser.feed(html)
        return [a for a in parser.links if placement is None or a.get("data-placement") == placement]

    def test_primary_and_mobile_action_use_cheapest_eligible_offer_and_keep_cj_link(self):
        product = copy.deepcopy(self.base)
        cheapest, dearer = sorted(product["offers"], key=lambda o: o["p"])[:2]
        stale = dict(cheapest, shop="expired", p=100, eligible=False, stale=True, at="2020-01-01T00:00:00Z")
        unavailable = dict(cheapest, shop="unavailable", p=200, eligible=False, av="out_of_stock")
        # A lower stale or unavailable price, and feed order, must not choose the CTA.
        product["offers"] = [dearer, stale, unavailable, cheapest]
        html = self.render(product)
        for placement in ("product_primary", "product_sticky"):
            links = self.links(html, placement)
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0]["href"], cheapest["go"])
            self.assertEqual(links[0]["data-shop"], cheapest["shop"])
            self.assertIn("101951839", links[0]["href"])
            self.assertEqual(set(links[0]["rel"].split()), {"sponsored", "nofollow", "noopener"})
            self.assertEqual(links[0]["target"], "_blank")
        self.assertIn(f'data-primary-offer data-price-at="{cheapest["at"]}"', html)
        self.assertIn('hidden aria-label="Nabídka produktu"', html)
        self.assertIn("Cena bez dopravy.", html)
        self.assertIn("Všechny nabídky (4)", html)
        self.assertEqual(sorted(map(int, re.findall(r'data-price-h="(\d+)"', html))), [cheapest["p"], dearer["p"]])
        self.assertEqual(len(self.links(html, "product_offer")), 4)

    def test_no_eligible_offer_keeps_comparison_without_a_primary_purchase_claim(self):
        product = copy.deepcopy(self.base)
        for offer in product["offers"]:
            offer.update(eligible=False, stale=True, at="2020-01-01T00:00:00Z")
        product.update(fresh=False, min_h=None, u_min=None)
        html = self.render(product)
        self.assertNotIn("data-primary-offer", html)
        self.assertNotIn("data-purchase-dock", html)
        self.assertFalse(self.links(html, "product_primary"))
        self.assertFalse(self.links(html, "product_sticky"))
        self.assertIn("Neuvádíme proto nejnižší cenu.", html)
        self.assertTrue(any(a.get("href") == "#nabidky" for a in self.links(html)))
        self.assertEqual(len(self.links(html, "product_offer")), len(product["offers"]))

    def test_breadcrumb_links_category_only_when_that_category_is_published(self):
        for paths, expected in ((None, False), (set(), False), ({("pes", "granule")}, True)):
            html = self.render(copy.deepcopy(self.base), paths)
            crumbs = re.search(r'<nav class="crumbs".*?</nav>', html).group()
            self.assertEqual('href="/psi/granule/"' in crumbs, expected)
            self.assertIn('href="/psi/"', crumbs)

    def test_tool_breadcrumb_returns_to_the_directory(self):
        html = build.app_page(self.site, "/kalkulacka-krmeni/", "Kalkulačka krmení", "Popis",
                              "Kalkulačka krmení", "Úvod", "calc", "Kalkulačka krmení", "Zapněte JavaScript.")
        crumbs = re.search(r'<nav class="crumbs".*?</nav>', html).group()
        self.assertEqual([a["href"] for a in self.links(crumbs)], ["/", "/nastroje/"])
        self.assertIn('aria-current="page">Kalkulačka krmení', crumbs)


if __name__ == "__main__":
    unittest.main()
