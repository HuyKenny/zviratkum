"""Compact pager, Alza-style hub tiles, live category facts and the cached CJ partner fallback."""
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import listings as L  # noqa: E402
from test_listings import Elements, product  # noqa: E402

spec = importlib.util.spec_from_file_location("zv_build", APP / "scripts/build.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
spec = importlib.util.spec_from_file_location("zv_partners", APP / "scripts/partners.py")
PT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PT)


class Pager(unittest.TestCase):
    def test_window_keeps_first_current_and_last(self):
        self.assertEqual(B.pager_items(1, 1), [1])
        self.assertEqual(B.pager_items(1, 2), [1, 2])
        self.assertEqual(B.pager_items(1, 30), [1, 2, None, 30])
        self.assertEqual(B.pager_items(5, 30), [1, None, 4, 5, 6, None, 30])
        self.assertEqual(B.pager_items(3, 30), [1, 2, 3, 4, None, 30])     # no "…" for a single hidden page
        self.assertEqual(B.pager_items(30, 30), [1, None, 29, 30])
        for n in range(1, 31):
            self.assertLessEqual(len(B.pager_items(n, 30)), 7)

    def test_html_links_page_one_by_its_root_url(self):
        html = B.pager_html("/psi/", 2, 23)
        self.assertIn('href="/psi/" rel="prev"', html)
        self.assertIn('href="/psi/strana/23/"', html)
        self.assertNotIn("/strana/1/", html)
        self.assertIn('aria-current="page">2<', html)
        self.assertEqual(B.pager_html("/psi/", 1, 1), "")


class HubTiles(unittest.TestCase):
    def setUp(self):
        rows = [product(f"collar-{n}", "venceni", title=f"Obojek pro psy {n}") for n in range(7)]
        rows += [product(f"harness-{n}", "venceni", title=f"Postroj pro psy {n}") for n in range(6)]
        rows += [product(f"adult-{n}") for n in range(6)] + [product(f"puppy-{n}", life_stage="mlady") for n in range(6)]
        self.lists = L.primary_lists(rows)
        self.children = L.child_lists("pes", self.lists)

    def test_hub_shows_main_categories_and_children_are_reached_from_the_parent(self):
        entries = L.category_entries("pes", self.lists, self.children)
        self.assertEqual({e["path"] for e in entries}, {"/psi/venceni/", "/psi/granule/"})
        granule = next(e for e in entries if e["path"] == "/psi/granule/")
        html = L.category_navigation(entries, "Kategorie")
        self.assertEqual({attrs["href"] for tag, attrs in Elements(html).tags if tag == "a"},
                         {entry["path"] for entry in entries})
        parent_html = L.category_navigation(L.category_entries("pes", self.lists, self.children, "granule"), "Podkategorie")
        self.assertIn('href="/psi/granule/pro-stenata/"', parent_html)
        with_img = L.category_navigation([dict(granule, items=[product("p", img="https://shop.cz/a.jpg")])], "Kategorie")
        self.assertIn('width="48" height="48"', with_img)
        self.assertNotIn("<a class=\"category-tile\" href=\"/psi/venceni/\"><a", html)   # never nested links

    def test_facts_and_titles_use_only_fresh_visible_offers(self):
        items = [product("a", brand="Brit", min_h=18900, offers=[{"eligible": True, "shop": "x"}]),
                 product("b", brand="Brit", min_h=49900, offers=[{"eligible": True, "shop": "y"}]),
                 product("c", brand="Acana", min_h=100, fresh=False)]
        f = L.facts(items)
        self.assertEqual((f["fresh"], f["shops"], f["min_h"], f["max_h"]), (2, 2, 18900, 49900))
        self.assertEqual(L.page_title("Granule pro psy", f), "Granule pro psy: srovnání cen od 189 Kč")
        self.assertIn("od 189 Kč do 499 Kč", L.facts_sentence("Granule pro psy", f))
        self.assertIn("2 produktů ze 2 obchodů", L.description("pes", "granule", f=f))
        self.assertEqual([L._z(n) for n in (1, 4, 5, 6, 11, 40)], ["z", "ze", "z", "ze", "z", "ze"])

    def test_prices_in_titles_do_not_round_down_to_an_unavailable_price(self):
        f = L.facts([product("a", min_h=18990)])
        self.assertIn("189,90 Kč", L.page_title("Granule pro psy", f))


class ShopLogo(unittest.TestCase):
    def test_logo_balances_square_and_wide_marks_and_escapes(self):
        self.assertIn('height="28"', B.shop_logo({"logo": "/img/shops/a.webp", "lw": 120, "lh": 120, "name": "A"}))
        wide = B.shop_logo({"logo": "/img/shops/b.webp", "lw": 360, "lh": 120, "name": 'B"<'})
        self.assertIn('width="66" height="22"', wide)
        self.assertNotIn('B"<', wide)
        self.assertEqual(B.shop_logo({"name": "no logo"}), "")


class PartnersFallback(unittest.TestCase):
    def report(self, hours_ago, ok=True, pid="101951839"):
        checked = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"checked": checked, "pid": {"id": pid, "ok": ok, "status": "ACTIVE", "type": "WEBSITE",
                                          "website": "https://zviratkum.cz/"}, "advertisers": {}}

    def test_recent_verified_report_is_used_only_for_the_same_pid(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "partners.json"
            p.write_text(json.dumps(self.report(20)))
            self.assertIsNotNone(PT.cached_report(p, "101951839")[0])
            self.assertIsNone(PT.cached_report(p, "999")[0])
            p.write_text(json.dumps(self.report(200)))
            self.assertIsNone(PT.cached_report(p, "101951839")[0])
            p.write_text(json.dumps(self.report(1, ok=False)))
            self.assertIsNone(PT.cached_report(p, "101951839")[0])
            self.assertIsNone(PT.cached_report(Path(d) / "missing.json", "101951839")[0])


if __name__ == "__main__":
    unittest.main()
