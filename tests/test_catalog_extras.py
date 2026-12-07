"""Capped-out products: no page of their own, only a card (cheapest current offer + our tracking link) in listing data."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
sys.path.insert(0, str(APP / "tests"))
from zv import catalog as C  # noqa: E402
from test_core import LIMITS, NOW, SHOPS, offer, raw  # noqa: E402

spec = importlib.util.spec_from_file_location("zv_build_extras", APP / "scripts/build.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


class Extras(unittest.TestCase):
    def build(self, cap):
        offers = [offer("a", str(i), f"Brit granule {i} 3 kg", 40000 + i) for i in range(6)]
        offers += [offer("a", "m", "Acana Adult 2 kg", 50000, "08595602581887"), offer("b", "m2", "Acana Adult 2kg", 48000, "08595602581887")]
        offers += [offer("a", "old", "Ontario 2 kg", 30000, av="out_of_stock")]
        extras = []
        variants, _, report = C.build(raw(*offers), {}, dict(LIMITS, max_products=cap), SHOPS, NOW, extras=extras)
        return variants, extras, report

    def test_capped_products_become_extras_only_with_a_current_offer(self):
        variants, extras, report = self.build(3)
        self.assertEqual(len(variants), 3)
        self.assertEqual(report["variants_capped"], 5)
        self.assertEqual(len(extras), 4)                       # the out-of-stock one is not shown anywhere
        self.assertTrue(all(v["fresh"] for v in extras))
        self.assertFalse({v["key"] for v in variants} & {v["key"] for v in extras})
        self.assertTrue(any(v["n_shops"] == 2 for v in variants))       # comparable products keep their page

    def test_no_extras_under_the_cap(self):
        _, extras, _ = self.build(100)
        self.assertEqual(extras, [])

    def test_extra_row_has_no_page_link_and_the_cheapest_offer(self):
        _, extras, _ = self.build(3)
        row = B.extra_row(extras[0])
        self.assertEqual(row["x"], 1)
        self.assertNotIn("s", row)                             # no slug -> the client cannot link to a missing /produkt/ page
        self.assertEqual(len(row["o"]), 1)
        self.assertTrue(row["o"][0]["g"].startswith("https://www.tkqlhce.com/click-"))
        self.assertEqual(row["m"], row["o"][0]["p"])

    def test_listing_writes_parts_and_announces_them(self):
        variants, extras, _ = self.build(3)
        written = {}

        class Out:
            def write(self, rel, text):
                written[rel] = text

            def page(self, path, html, index=False, sig=None):
                written[path] = html

        class Site:
            def layout(self, p, title, desc, body, **kw):
                return body
        old = B.EXTRA_CHUNK
        B.EXTRA_CHUNK = 3
        try:
            B.listing_pages(Site(), Out(), "/psi/granule/", "Granule", "", variants, {}, [], "psi-granule", extra=extras)
        finally:
            B.EXTRA_CHUNK = old
        self.assertEqual(sorted(k for k in written if "-x" in k), ["/data/l/psi-granule-x1.json", "/data/l/psi-granule-x2.json"])
        self.assertEqual(sum(len(json.loads(written[k])) for k in written if "-x" in k), len(extras))
        self.assertIn('data-extra="4" data-extra-parts="2"', written["/psi/granule/"])
        for v in extras:                                       # crawlable HTML never links to products without a page
            self.assertNotIn(f'/produkt/{v["slug"]}/', written["/psi/granule/"])

    def test_byte_budget_trims_every_list_by_the_same_share(self):
        _, extras, _ = self.build(3)
        lists = {"a": extras, "b": extras[:2]}
        self.assertIs(B.fit_extras(lists, 10**9), lists)
        row = len(json.dumps(B.extra_row(extras[0]), ensure_ascii=False, separators=(",", ":")).encode()) + 1
        fitted = B.fit_extras(lists, row * 3)
        self.assertEqual([v["key"] for v in fitted["a"]], [v["key"] for v in extras[:len(fitted["a"])]])   # best rows stay
        self.assertLessEqual(len(fitted["a"]) + len(fitted["b"]), 3)
        self.assertGreaterEqual(len(fitted["b"]), 1)


if __name__ == "__main__":
    unittest.main()
