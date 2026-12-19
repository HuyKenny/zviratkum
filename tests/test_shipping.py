"""Public shipping tariffs, their product-page rendering, and researched data integrity."""
import copy
import json
import re
import sys
import unittest
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
import build
from zv import shipping


def load_shops():
    return {s["id"]: s for s in json.loads((APP / "data/shops.json").read_text())["shops"]}


class Fragment(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)

    def plain_text(self):
        return " ".join(" ".join(self.text).split())


class ShippingData(unittest.TestCase):
    def test_published_tariffs_have_valid_dates_patterns_sources_and_integer_amounts(self):
        shops = load_shops()
        self.assertTrue(shops)
        for sid, shop in shops.items():
            with self.subTest(shop=sid):
                tariff = shop["shipping"]
                if tariff is None:          # unverified (data/shops.json _doc): the site says "dopravu ověřte v obchodě"
                    continue
                self.assertRegex(tariff["verified"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertEqual(date.fromisoformat(tariff["verified"]).isoformat(), tariff["verified"])
                for source in [tariff["sourceUrl"], *tariff.get("sourceUrls", [])]:
                    parsed = urlsplit(source)
                    self.assertEqual(parsed.scheme, "https")
                    self.assertTrue(parsed.hostname)
                    self.assertIsNone(parsed.username)
                    self.assertIsNone(parsed.password)
                    self.assertEqual(shipping.source_url(source), source)
                if "excludedTitlePattern" in tariff:
                    self.assertIsInstance(tariff["excludedTitlePattern"], str)
                    self.assertTrue(tariff["excludedTitlePattern"])
                    re.compile(tariff["excludedTitlePattern"])
                for record in [tariff, *tariff["methods"]]:
                    for field in ("priceH", "freeFromH", "minOrderH", "minGoodsH", "maxGoodsH",
                                  "minWeightG", "maxWeightG"):
                        if record.get(field) is not None:
                            self.assertIs(type(record[field]), int, (sid, field, record[field]))
                            self.assertGreaterEqual(record[field], 0)
                    if "freeAbove" in record:
                        self.assertIs(type(record["freeAbove"]), bool)
                    for lower, upper in (("minWeightG", "maxWeightG"), ("minGoodsH", "maxGoodsH")):
                        if lower in record and upper in record:
                            self.assertLessEqual(record[lower], record[upper])
                    for surcharge in record.get("surcharges", []):
                        for field in ("aboveG", "priceH"):
                            self.assertIs(type(surcharge[field]), int)
                            self.assertGreaterEqual(surcharge[field], 0)


class ShippingQuotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shops = load_shops()

    def quote(self, shop, goods_h=None, weight_g=None, title="Granule pro psy"):
        result = shipping.quote(self.shops[shop]["shipping"], goods_h, weight_g, title)
        self.assertFalse(result["known"], "A public from-price is not a guaranteed delivery quote")
        self.assertIsNone(result["h"], "Do not expose an exact amount for delivered-total calculations")
        return result

    def test_weight_changes_the_cheapest_eligible_carrier(self):
        cases = (("rufruf", 8900), ("granulebardog", 9800), ("akinu", 8900),
                 ("bezednamiska", 4900), ("brit", 3900), ("yoggies", 7500),
                 ("rawbark", 4900), ("cleverhorse", 8900), ("fionshop", 0))
        for sid, expected in cases:
            with self.subTest(shop=sid):
                self.assertEqual(self.quote(sid, 50000, 15000)["fromH"], expected)

    def test_zoohit_minimum_and_order_value_bands(self):
        below_minimum = self.quote("zoohit", 29899, 1000)
        self.assertIsNone(below_minimum["fromH"])
        self.assertEqual(below_minimum["minOrderH"], 29900)
        for goods, expected in ((29900, 4900), (59899, 4900), (59900, 3900),
                                (79899, 3900), (79900, 0)):
            with self.subTest(goods_h=goods):
                self.assertEqual(self.quote("zoohit", goods, 1000)["fromH"], expected)

    def test_zoohit_15kg_needs_a_more_expensive_carrier(self):
        self.assertEqual(self.quote("zoohit", 65000, 14999)["fromH"], 3900)
        self.assertEqual(self.quote("zoohit", 65000, 15000)["fromH"], 5900)

    def test_heavy_zvireci_potreby_order_keeps_its_delivery_charge(self):
        self.assertEqual(self.quote("zvireci-potreby", 189900, 40000)["fromH"], 14900)
        self.assertEqual(self.quote("zvireci-potreby", 189901, 40000)["fromH"], 9900)
        self.assertEqual(self.quote("zvireci-potreby", 189900, 1000)["fromH"], 0)

    def test_cleverhorse_free_delivery_covers_the_15_to_16kg_price_band_gap(self):
        for grams in (15000, 15500, 15999, 16000):
            with self.subTest(weight_g=grams):
                self.assertEqual(self.quote("cleverhorse", 300000, grams)["fromH"], 0)
        self.assertEqual(self.quote("cleverhorse", 249000, 15000)["fromH"], 8900)

    def test_strict_and_inclusive_free_delivery_thresholds(self):
        for sid, boundary, paid in (("rufruf", 200000, 5900), ("brit", 99900, 3900),
                                   ("yoggies", 150000, 7500)):
            with self.subTest(shop=sid):
                self.assertEqual(self.quote(sid, boundary, 1000)["fromH"], paid)
                self.assertEqual(self.quote(sid, boundary + 1, 1000)["fromH"], 0)
        self.assertEqual(self.quote("rawbark", 249999, 1000)["fromH"], 4900)
        self.assertEqual(self.quote("rawbark", 250000, 1000)["fromH"], 0)

    def test_unknown_tariffs_are_not_replaced_with_zero_or_wholesale_prices(self):
        for sid in ("rossmann", "magnumdogfood", "vase-krmivo"):
            for goods in (50000, 1000000, None):
                with self.subTest(shop=sid, goods_h=goods):
                    self.assertIsNone(self.quote(sid, goods, 15000)["fromH"])
        for missing in (None, {}, {"verified": "not-a-date", "methods": [{"priceH": 0}]}):
            with self.subTest(missing=missing):
                result = shipping.quote(missing, 50000, 1000)
                self.assertIsNone(result["fromH"])
                self.assertFalse(result["known"])

    def test_partial_svet_chovatelu_tariff_only_promises_supported_free_shipping(self):
        at_boundary = self.quote("svetchovatelu", 129900, 1000)
        self.assertIsNone(at_boundary["fromH"])
        self.assertEqual(at_boundary["freeFromH"], 129900)
        self.assertTrue(at_boundary["freeAbove"])
        self.assertEqual(self.quote("svetchovatelu", 129901, 1000)["fromH"], 0)
        self.assertIsNone(self.quote("svetchovatelu", 200000, 31000)["fromH"])
        self.assertIsNone(self.quote("svetchovatelu", 200000, 1000, "Akvárium 60 l")["fromH"])

    def test_frozen_yoggies_products_do_not_receive_the_regular_or_free_tariff(self):
        for title in ("Yoggies mražené maso 1 kg", "Yoggies chlazené maso 1 kg",
                      "Yoggies BARF kuřecí žaludky 1 kg", "Yoggies B.A.R.F. kuřecí žaludky 1 kg"):
            with self.subTest(title=title):
                result = self.quote("yoggies", 200000, 1000, title)
                self.assertIsNone(result["fromH"])
                self.assertIn("příplatek", result["note"])

    def test_unknown_weight_keeps_a_from_price_and_its_published_limit(self):
        result = self.quote("rufruf", 50000)
        self.assertEqual(result["fromH"], 5900)
        self.assertEqual(result["maxWeightG"], 5000)
        self.assertIn("5 kg", result["note"])

    def test_no_public_tariff_becomes_an_exact_delivered_total(self):
        for sid in self.shops:
            with self.subTest(shop=sid):
                self.quote(sid, 50000, 15000)


class ShippingHTML(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shops = load_shops()

    def test_rendered_prices_distinguish_from_unknown_and_minimum_order(self):
        cases = (("rufruf", 50000, 15000, "od 89 Kč"),
                 ("fionshop", 50000, 1000, "od 0 Kč"),
                 ("magnumdogfood", 50000, 1000, "Ověřte v obchodě"),
                 ("zoohit", 29899, 1000, "Objednávka od 299 Kč"))
        for sid, goods, grams, expected in cases:
            with self.subTest(shop=sid):
                fragment = Fragment(build.shipping_html(self.shops[sid], goods, grams))
                self.assertTrue(fragment.plain_text().startswith(expected), fragment.plain_text())
                links = [attrs for tag, attrs in fragment.tags if tag == "a"]
                self.assertEqual(len(links), 1)
                self.assertEqual(links[0]["href"], self.shops[sid]["shipping"]["sourceUrl"])
                self.assertEqual(links[0]["target"], "_blank")
                self.assertIn("noopener", links[0]["rel"].split())

    def test_html_escapes_tariff_text_and_source_url_attributes(self):
        payload = '<img src=x onerror="alert(1)"><script>alert(1)</script>'
        source = 'https://example.test/doprava?q="<img src=x onerror=alert(1)>&safe=1'
        shop = {"shipping": {"verified": "2026-12-06", "sourceUrl": source,
                             "note": payload, "methods": [{"label": payload, "priceH": 4900}]}}
        fragment = Fragment(build.shipping_html(shop, 50000, 1000))
        self.assertFalse(any(tag in ("img", "script") for tag, _ in fragment.tags))
        self.assertFalse(any(key.startswith("on") for _, attrs in fragment.tags for key in attrs))
        links = [attrs for tag, attrs in fragment.tags if tag == "a"]
        self.assertEqual(links[0]["href"], source)
        self.assertIn(payload, "".join(fragment.text))

    def test_non_https_and_credentialed_sources_never_render_as_links(self):
        for source in ("javascript:alert(1)", "http://example.test/doprava", "//example.test/doprava",
                       "https://user:secret@example.test/doprava"):
            with self.subTest(source=source):
                shop = {"shipping": {"verified": "2026-12-06", "sourceUrl": source,
                                     "methods": [{"priceH": 4900}]}}
                html = build.shipping_html(shop, 50000, 1000)
                self.assertEqual(shipping.source_url(source), "")
                self.assertFalse(any(tag == "a" for tag, _ in Fragment(html).tags))
                self.assertNotIn(source, html)

    def test_product_description_heading_is_popis_and_the_description_is_escaped(self):
        limits = build.S.limits()
        variants, _, _ = build.C.build(build.load_raw(True), {}, limits, self.shops)
        product = copy.deepcopy(next(v for v in variants if v["species"] == "pes"))
        product.update(desc='Krmivo <img src=x onerror="alert(1)">', desc_shop="zvireci-potreby")
        built = product["offers"][0]["at"]
        site = build.Site("production", "", [], "test", built)
        html = build.product_page(site, product, self.shops, limits, {}, {product["slug"]: product}, built)
        description = re.search(r'<section class="prose">.*?</section>', html, re.S).group()
        self.assertIn("<h2>Popis</h2>", description)
        self.assertNotIn("Popis od obchodu", html)
        self.assertIn("&lt;img", description)
        self.assertFalse(any(tag == "img" for tag, _ in Fragment(description).tags))


if __name__ == "__main__":
    unittest.main()
