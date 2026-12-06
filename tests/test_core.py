"""python3 -m unittest discover -s tests   (stdlib only; synthetic data, never the network)"""
import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import catalog as C, cj, offers as OF, settings as S, taxonomy as T, units as U  # noqa: E402

LIMITS = S.limits()
SHOPS = {"a": {"id": "a", "name": "A", "domain": "a.cz"}, "b": {"id": "b", "name": "B", "domain": "b.cz"}}
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
ISO = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
PID = "101951839"


def offer(shop, oid, title, p, gtin=None, av="in_stock", mpn="", brand="X", cat="Psi | Granule pro psy"):
    return {"shop": shop, "oid": oid, "t": title, "b": brand, "gtin": gtin, "mpn": mpn, "p": p, "was": None, "av": av,
            "go": f"https://www.tkqlhce.com/click-{PID}-1?url=x", "img": "", "cat": cat, "d": "", "ship": None, "unit": None, "upd": None, "at": ISO}


def raw(*offs, at=ISO):
    out = {}
    for o in offs:
        out.setdefault(o["shop"], {"fetched_at": at, "offers": []})["offers"].append(o)
    return out


class Units(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(U.parse_size("Brit Care 3 kg")["total"], 3000)
        self.assertEqual(U.parse_size("Brit 1,5kg")["total"], 1500)
        self.assertEqual(U.parse_size("Tetra 250 ml")["unit"], "ml")
        self.assertEqual(U.parse_size("stelivo 10 l")["total"], 10000)

    def test_multipack_keeps_count_and_each(self):
        s = U.parse_size("Kapsička 12 x 85 g")
        self.assertEqual((s["count"], s["each"], s["total"]), (12, 85, 1020))
        s = U.parse_size("Felix 85g × 24")
        self.assertEqual((s["count"], s["each"], s["total"]), (24, 85, 2040))

    def test_ambiguous_or_missing_is_unknown(self):
        self.assertIsNone(U.parse_size("Brit 2 kg + 400 g zdarma"))
        self.assertIsNone(U.parse_size("Hračka pro psa"))
        self.assertIsNone(U.parse_size(""))
        self.assertIsNone(U.parse_size("0 g"))

    def test_litres_never_become_kilograms(self):
        s = U.parse_size("Stelivo Silica 10 l / 4,2 kg")
        self.assertEqual((s["unit"], s["total"], s["alt"]["unit"], s["alt"]["total"]), ("g", 4200, "ml", 10000))
        s = U.parse_size("Stelivo 18 l")
        self.assertEqual(s["unit"], "ml")
        self.assertNotIn("alt", s)

    def test_money_and_rounding(self):
        self.assertEqual(U.money_h("209.00"), 20900)
        self.assertEqual(U.money_h("1 299,90"), 129990)
        self.assertEqual(U.money_h("0.005"), 1)            # half up
        for bad in (None, "", "0", "-5", "abc"):
            self.assertIsNone(U.money_h(bad))
        self.assertEqual(U.czk(129990), "1 299,90 Kč")
        self.assertEqual(U.czk(20900), "209 Kč")
        self.assertEqual(U.czk(None), "neuvedeno")

    def test_unit_price(self):
        self.assertEqual(U.unit_price_h(49900, U.parse_size("3 kg")), 16633)
        self.assertEqual(U.unit_price_h(21900, U.parse_size("12 x 85 g")), 21471)
        self.assertIsNone(U.unit_price_h(None, U.parse_size("3 kg")))
        self.assertIsNone(U.unit_price_h(1000, None))

    def test_feeding_cost(self):
        r = U.feeding_cost(49900, 3000, 60)
        self.assertEqual((r["day_h"], r["month_h"], r["year_h"], r["lasts_days"]), (998, 29940, 364270, 50.0))
        for args in ((0, 3000, 60), (49900, 0, 60), (49900, 3000, 0), (49900, 3000, -1), (None, 3000, 60)):
            self.assertIsNone(U.feeding_cost(*args))

    def test_gtin(self):
        self.assertEqual(U.valid_gtin("8595602581887"), "08595602581887")
        self.assertIsNone(U.valid_gtin("8595602581888"))   # wrong check digit
        self.assertIsNone(U.valid_gtin("0000000000000"))
        self.assertIsNone(U.valid_gtin("12345"))


class Taxonomy(unittest.TestCase):
    def test_deepest_segment_wins(self):
        self.assertEqual(T.classify("Psi | Krmivo a pamlsky pro psy | Granule pro psy", "CARNILOVE 1,5 kg")["category"], "granule")
        self.assertEqual(T.classify("Chovatelství > Hračky > Hračky na pamlsky", "Tug-a-Jug")["category"], "hracky")
        self.assertEqual(T.classify("Kočky | Potřeby | Vodní fontány a dávkovače krmiva", "Fontána ZEUS")["category"], "misky")

    def test_food_type_only_from_text(self):
        self.assertEqual(T.classify("Psi | Granule", "X", "Kompletní krmivo pro psy")["food_type"], "kompletni")
        self.assertEqual(T.classify("Psi | Granule", "X", "Doplňkové krmivo")["food_type"], "doplnkove")
        self.assertIsNone(T.classify("Psi | Granule", "X", "Chutné granule")["food_type"])

    def test_title_first_for_unreliable_trees(self):
        self.assertEqual(T.classify("Psi > Misky a zásobníky na krmivo", "Postroj pro psy (L)", title_first=True)["category"], "venceni")


class Catalog(unittest.TestCase):
    def test_gtin_merges_across_shops(self):
        v, _, _ = C.build(raw(offer("a", "1", "Brit 3 kg", 50000, "08595602581887"), offer("b", "2", "Brit Care 3kg", 47000, "08595602581887")), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["min_h"], 47000)
        self.assertEqual(v[0]["n_shops"], 2)

    def test_different_sizes_never_merge(self):
        # same (wrong) GTIN with different stated sizes -> split; similar titles without GTIN -> never merged across shops
        v, _, rep = C.build(raw(offer("a", "1", "Brit 3 kg", 50000, "08595602581887"), offer("b", "2", "Brit 12 kg", 150000, "08595602581887"),
                                offer("a", "3", "Felix Kuře 12 x 85 g", 20000), offer("b", "4", "Felix Kuře 12 x 85 g", 21000)), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(rep["split_gtin_groups"], 1)
        self.assertEqual(len(v), 4)

    def test_flavour_and_multipack_stay_apart(self):
        v, _, _ = C.build(raw(offer("a", "1", "Felix Kuře 12 x 85 g", 20000), offer("a", "2", "Felix Hovězí 12 x 85 g", 20000),
                              offer("a", "3", "Felix Kuře 24 x 85 g", 38000)), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(len(v), 3)

    def test_idempotent_second_import(self):
        r = raw(offer("a", "1", "Brit 3 kg", 50000, "08595602581887"))
        v1, s1, _ = C.build(r, {}, LIMITS, SHOPS, NOW)
        v2, s2, _ = C.build(r, s1, LIMITS, SHOPS, NOW)
        self.assertEqual(s1, s2)
        self.assertEqual([x["slug"] for x in v1], [x["slug"] for x in v2])
        self.assertEqual(len(s2["history"][v2[0]["key"]]), 1)     # one point per day, not per run

    def test_stale_offers_leave_lowest_price(self):
        old = (NOW - timedelta(hours=LIMITS["stale_after_hours"] + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = raw(offer("a", "1", "Brit 3 kg", 40000, "08595602581887"), at=old)
        r.update(raw(offer("b", "2", "Brit 3 kg", 50000, "08595602581887")))
        v, _, _ = C.build(r, {}, LIMITS, SHOPS, NOW)
        self.assertEqual(v[0]["min_h"], 50000)
        self.assertTrue(next(o for o in v[0]["offers"] if o["shop"] == "a")["stale"])

    def test_outage_keeps_catalogue_until_drop_age(self):
        old = (NOW - timedelta(days=LIMITS["drop_after_days"] - 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        v, _, _ = C.build(raw(offer("a", "1", "Brit 3 kg", 40000, "08595602581887"), at=old), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(len(v), 1)
        self.assertFalse(v[0]["fresh"])                          # page stays, but no "current lowest price"
        older = (NOW - timedelta(days=LIMITS["drop_after_days"] + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        v, _, rep = C.build(raw(offer("a", "1", "Brit 3 kg", 40000, "08595602581887"), at=older), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(v, [])
        self.assertEqual(rep["offers_dropped_old"], 1)

    def test_out_of_stock_is_not_lowest(self):
        v, _, _ = C.build(raw(offer("a", "1", "Brit 3 kg", 30000, "08595602581887", av="out_of_stock"), offer("b", "2", "Brit 3 kg", 50000, "08595602581887")), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(v[0]["min_h"], 50000)

    def test_product_cap(self):
        lim = dict(LIMITS, max_products=2)
        v, _, rep = C.build(raw(*[offer("a", str(i), f"Produkt {i} 1 kg", 1000 + i) for i in range(5)]), {}, lim, SHOPS, NOW)
        self.assertEqual(len(v), 2)
        self.assertEqual(rep["variants_capped"], 3)


class Offers(unittest.TestCase):
    shop = {"id": "a", "domain": "a.cz"}

    def rec(self, **kw):
        r = {"id": "1", "title": "Brit 3 kg", "price": {"amount": "499.00", "currency": "CZK"}, "availability": "in stock",
             "linkCode": {"clickUrl": f"https://www.tkqlhce.com/click-{PID}-123?url=https%3A%2F%2Fa.cz%2Fx"}, "gtin": "8595602581887",
             "imageLink": "https://a.cz/i.jpg", "productType": ["Psi", "Granule"], "description": "ok"}
        r.update(kw)
        return r

    def test_verified_pid_only(self):
        self.assertTrue(OF.cj_click_ok(f"https://www.anrdoezrs.net/click-{PID}-5", PID))
        self.assertFalse(OF.cj_click_ok("https://www.anrdoezrs.net/click-100709380-5", PID))      # another site's PID
        self.assertFalse(OF.cj_click_ok(f"http://www.anrdoezrs.net/click-{PID}-5", PID))         # not https
        self.assertFalse(OF.cj_click_ok(f"https://evil.example/click-{PID}-5", PID))              # not a CJ host
        o, why = OF.normalize_cj(self.rec(linkCode={"clickUrl": "https://www.tkqlhce.com/click-1-2"}), self.shop, PID, ISO)
        self.assertIsNone(o)
        self.assertEqual(why, "tracking_link")

    def test_no_personal_data_in_sid(self):
        self.assertTrue(OF.sid_ok("zviratkum"))
        for bad in ("jan.novak@email.cz", "Micka-kocka-alergie kure", "a" * 40, "", "tel 777"):
            self.assertFalse(OF.sid_ok(bad))
        o, _ = OF.normalize_cj(self.rec(), self.shop, PID, ISO)
        self.assertNotIn("sid=", o["go"])

    def test_malicious_description_is_plain_text(self):
        o, _ = OF.normalize_cj(self.rec(description='<script>alert(1)</script><b>Granule</b> &lt;img src=x onerror=alert(2)&gt;',
                                        title="<i>Brit</i> 3 kg"), self.shop, PID, ISO)
        self.assertNotIn("<", o["d"])
        self.assertNotIn("alert(1)", o["d"])
        self.assertEqual(o["t"], "Brit 3 kg")

    def test_foreign_image_host_dropped(self):
        o, _ = OF.normalize_cj(self.rec(imageLink="https://tracker.example/pixel.gif"), self.shop, PID, ISO)
        self.assertEqual(o["img"], "")
        o, _ = OF.normalize_cj(self.rec(imageLink="javascript:alert(1)"), self.shop, PID, ISO)
        self.assertEqual(o["img"], "")

    def test_rejects(self):
        self.assertEqual(OF.normalize_cj(self.rec(price={"amount": "20", "currency": "EUR"}), self.shop, PID, ISO)[1], "currency")
        self.assertEqual(OF.normalize_cj(self.rec(price={"amount": "0", "currency": "CZK"}), self.shop, PID, ISO)[1], "price")


class Client(unittest.TestCase):
    def mk(self, responses, **lim):
        calls = []

        def transport(url, data, headers, timeout, max_bytes):
            calls.append(headers.get("Authorization"))
            return responses.pop(0)
        limits = dict(LIMITS, **lim)
        return cj.Client("TESTTOKEN-not-real", limits, transport=transport, sleep=lambda s: None), calls

    def test_429_is_retried_then_succeeds(self):
        c, calls = self.mk([(429, b"", {"Retry-After": "2"}), (200, b'{"data":{"x":1}}', {})])
        self.assertEqual(c.gql("{x}"), {"x": 1})
        self.assertEqual(len(calls), 2)

    def test_retries_are_bounded(self):
        c, calls = self.mk([(503, b"", {})] * 10, max_retries=2)
        with self.assertRaises(cj.ApiError):
            c.gql("{x}")
        self.assertEqual(len(calls), 3)

    def test_budget_stops_before_spending(self):
        c, calls = self.mk([(200, b'{"data":{}}', {})] * 5, max_api_calls=2)
        c.gql("{x}")
        c.gql("{x}")
        with self.assertRaises(cj.BudgetExceeded):
            c.gql("{x}")
        self.assertEqual(len(calls), 2)

    def test_errors_never_carry_token_or_body(self):
        c, _ = self.mk([(401, b'{"error":"bad token TESTTOKEN-not-real"}', {})])
        with self.assertRaises(cj.ApiError) as e:
            c.gql("{x}")
        self.assertNotIn("TESTTOKEN", str(e.exception))
        self.assertEqual(str(e.exception), "HTTP 401")

    def test_oversized_response_refused(self):
        c, _ = self.mk([(200, b"x" * 50, {})], max_response_bytes=10)
        with self.assertRaises(cj.ApiError):
            c.request("https://ads.api.cj.com/query", b"{}")


class Config(unittest.TestCase):
    def test_missing_limit_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "l.json"
            full = json.loads((APP / "config/limits.json").read_text())
            del full["max_api_calls"]
            p.write_text(json.dumps(full))
            with self.assertRaises(SystemExit):
                S.limits(str(p))

    def test_allowlist_only_cj_with_ids(self):
        for s in S.shops():
            self.assertTrue(s["advertiser"].isdigit())
            self.assertEqual(s["network"], "cj")


class Fetch(unittest.TestCase):
    """fetch.py against a fake CJ: partial failure keeps the previous file; an empty answer never wipes the catalogue."""

    def setUp(self):
        import fetch
        self.F = fetch
        self.tmp = tempfile.TemporaryDirectory()
        self.F.RAW = Path(self.tmp.name) / "raw"
        self.F.STATE = Path(self.tmp.name) / "state"
        self.F.RAW.mkdir()
        os.environ.update({"CJ_API_KEY": "TESTTOKEN-not-real", "CJ_CID": "1", "CJ_PID": PID, "ZV_CRED_FILE": "/nonexistent"})

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, answer):
        self.F.TRANSPORT, self.F.SLEEP = answer, (lambda s: None)
        try:
            return self.F.main(["superzoo"])
        finally:
            self.F.TRANSPORT, self.F.SLEEP = cj.urllib_transport, self.F.time.sleep

    def prod(self, n):
        return json.dumps({"data": {"shoppingProducts": {"resultList": [
            {"id": str(i), "title": f"Granule {i} 3 kg", "price": {"amount": "100", "currency": "CZK"}, "availability": "in stock",
             "productType": ["Psi", "Granule"], "linkCode": {"clickUrl": f"https://www.tkqlhce.com/click-{PID}-{i}"}} for i in range(n)]}}}).encode()

    def test_full_then_empty_keeps_previous(self):
        self.assertEqual(self.run_with(lambda *a: (200, self.prod(3), {})), 0)
        first = json.loads(gzip.decompress((self.F.RAW / "superzoo.json.gz").read_bytes()))
        self.assertEqual(first["count"], 3)
        self.assertEqual(self.run_with(lambda *a: (200, b'{"data":{"shoppingProducts":{"resultList":[]}}}', {})), 3)
        again = json.loads(gzip.decompress((self.F.RAW / "superzoo.json.gz").read_bytes()))
        self.assertEqual(again["fetched_at"], first["fetched_at"])

    def test_outage_keeps_previous(self):
        self.run_with(lambda *a: (200, self.prod(3), {}))
        before = (self.F.RAW / "superzoo.json.gz").read_bytes()
        self.run_with(lambda *a: (500, b"", {}))
        self.assertEqual((self.F.RAW / "superzoo.json.gz").read_bytes(), before)
        rep = json.loads((self.F.STATE / "fetch-report.json").read_text())
        self.assertTrue(rep["shops"]["superzoo"]["status"].startswith("kept_previous"))

    def test_dry_run_makes_no_call(self):
        self.assertEqual(self.F.main(["--dry-run"]), 0)


class SyntheticBuild(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    """Full build from fixtures: malicious text is escaped, PID links present, no token in output."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        env = dict(os.environ, ZV_SYNTHETIC="1", ZV_ENV="staging", CJ_API_KEY="TESTTOKEN-not-real-0123456789", ZV_DIST=cls.tmp.name + "/dist")
        cls.r = subprocess.run([sys.executable, str(APP / "scripts/build.py")], env=env, capture_output=True, text=True)

    def test_build_ok(self):
        self.assertEqual(self.r.returncode, 0, self.r.stderr[-800:])

    def test_output_is_safe(self):
        dist = Path(self.tmp.name) / "dist"
        text = "".join(p.read_text(errors="ignore") for p in dist.rglob("*") if p.is_file() and p.suffix in (".html", ".json", ".js", ".txt", ""))
        self.assertNotIn("TESTTOKEN", text)
        self.assertNotIn("<script>alert", text)
        self.assertIn(f"click-{PID}-", text)
        self.assertIn('rel="sponsored nofollow noopener"', text)
        self.assertIn("Disallow: /", (dist / "robots.txt").read_text())     # staging is never indexable
        self.assertIn("X-Robots-Tag: noindex", (dist / "_headers").read_text())


if __name__ == "__main__":
    unittest.main()
