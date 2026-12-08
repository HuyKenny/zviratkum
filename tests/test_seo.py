"""Search snippets, structured data, sitemap index with lastmod, retired-product redirects (production synthetic build)."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import seo as SEO  # noqa: E402

spec = importlib.util.spec_from_file_location("zv_build_seo", APP / "scripts/build.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


class Snippets(unittest.TestCase):
    def test_clip_never_cuts_a_word(self):
        self.assertEqual(SEO.clip_words("krátký text", 50), "krátký text")
        out = SEO.clip_words("Royal Canin Maxi Adult granule pro dospělé psy velkých plemen", 30)
        self.assertLessEqual(len(out), 30)
        self.assertTrue(out.endswith("…"))
        self.assertIn(out[:-1], "Royal Canin Maxi Adult granule pro dospělé psy velkých plemen")
        self.assertFalse(out[:-1].endswith(" "))

    def test_product_title_keeps_name_and_price_within_limit(self):
        self.assertEqual(SEO.product_title("BRIT Premium Adult M 3kg", 17250, 11),
                         "BRIT Premium Adult M 3kg: cena od 172,50 Kč (11 obchodů)")
        # the shop count does not fit -> the shorter brand suffix still does
        self.assertEqual(SEO.product_title("BRIT Premium by Nature Adult M 3kg", 17250, 11),
                         "BRIT Premium by Nature Adult M 3kg: cena od 172,50 Kč | Zvířátkům")
        long = SEO.product_title("Josera Kids granule pro štěňata středních a velkých plemen s drůbežím 15 kg", 129000, 3)
        self.assertLessEqual(len(long), SEO.TITLE_MAX)
        self.assertTrue(long.endswith(": cena od 1 290 Kč"), long)
        self.assertEqual(SEO.product_title("Miska", None), "Miska – srovnání cen")

    def test_shop_plural(self):
        self.assertEqual([SEO.shops_count(n) for n in (1, 2, 4, 5, 11)], ["1 obchod", "2 obchody", "4 obchody", "5 obchodů", "11 obchodů"])

    def test_description_fits_and_ends_with_a_sentence(self):
        d = SEO.product_description("BRIT Premium by Nature Adult M 3kg", 11, 17250, 29500, "57,50 Kč/kg", "Zoohit")
        self.assertLessEqual(len(d), SEO.DESC_MAX)
        self.assertTrue(d.endswith("."))
        self.assertIn("od 172,50 Kč do 295 Kč", d)

    def test_gtin_uses_the_real_length(self):
        self.assertEqual(SEO.gtin_fields("08595602526352"), {"gtin13": "8595602526352"})
        self.assertEqual(SEO.gtin_fields("00012345678905"), {"gtin12": "012345678905"})
        self.assertEqual(SEO.gtin_fields("00000012345670"), {"gtin8": "12345670"})
        self.assertEqual(SEO.gtin_fields("18595602526359"), {"gtin14": "18595602526359"})
        self.assertEqual(SEO.gtin_fields(None), {})

    def test_plain_drops_markup(self):
        self.assertEqual(SEO.plain("<script>alert(1)</script><b>Stelivo</b> &lt;x"), "alert(1) Stelivo &lt;x")


class Lastmod(unittest.TestCase):
    def test_date_changes_only_with_content(self):
        prev = {"/a/": ["s1", "2026-12-01"]}
        self.assertEqual(SEO.lastmod(prev, "/a/", "s1", "2026-12-07"), "2026-12-01")
        self.assertEqual(SEO.lastmod(prev, "/a/", "s2", "2026-12-07"), "2026-12-07")
        self.assertEqual(SEO.lastmod(prev, "/new/", "s", "2026-12-07"), "2026-12-07")

    def test_page_signature_ignores_build_time_and_asset_version(self):
        a = '<meta name="zv-built" content="2026-12-06T01:00:00Z"><link href="/assets/0123456789ab/site.css"><p>Granule</p>'
        b = '<meta name="zv-built" content="2026-12-07T01:00:00Z"><link href="/assets/ba9876543210/site.css"><p>Granule</p>'
        self.assertEqual(SEO.page_signature(a), SEO.page_signature(b))
        self.assertNotEqual(SEO.page_signature(a), SEO.page_signature(a.replace("Granule", "Pamlsky")))

    def test_sitemap_index_splits_types_and_chunks(self):
        lm = {f"/produkt/p{i}/": ["x", "2026-12-0" + str(1 + i % 7)] for i in range(B.SITEMAP_CHUNK + 3)}
        lm["/psi/"] = ["x", "2026-12-05"]
        lm["/poradna/"] = ["x", "2026-12-02"]
        files = B.sitemap_files(lm, {"/psi/"})
        self.assertEqual(sorted(files), ["sitemap-content.xml", "sitemap-listings.xml", "sitemap-products-1.xml",
                                         "sitemap-products-2.xml", "sitemap.xml"])
        self.assertEqual(files["sitemap-products-1.xml"].count("<url>"), B.SITEMAP_CHUNK)
        self.assertIn("<loc>https://zviratkum.cz/psi/</loc><lastmod>2026-12-05</lastmod>", files["sitemap-listings.xml"])
        self.assertIn("<sitemapindex", files["sitemap.xml"])
        self.assertEqual(files["sitemap.xml"].count("<sitemap>"), 4)


class Retired(unittest.TestCase):
    def test_dropped_products_redirect_and_returning_ones_leave(self):
        prev_pub = {"a": "/psi/granule/", "b": "/kocky/", "c": "/psi/"}
        prev_ret = {"old": ["/psi/", "2026-12-01"], "c": ["/psi/", "2026-11-30"]}
        r = B.retire_products(prev_pub, prev_ret, {"a": "/psi/granule/", "c": "/psi/"}, "2026-12-07")
        self.assertEqual(r, {"b": ["/kocky/", "2026-12-07"], "old": ["/psi/", "2026-12-01"]})

    def test_limit_keeps_the_newest(self):
        prev_ret = {f"p{i}": ["/", f"2026-11-{10 + i:02d}"] for i in range(10)}
        r = B.retire_products({}, prev_ret, {}, "2026-12-07", limit=3)
        self.assertEqual(sorted(r), ["p7", "p8", "p9"])


class ProductionBuild(unittest.TestCase):
    """Synthetic production build: robots, sitemap index, JSON-LD and listing links."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.tmp.name) / "dist"
        brands = Path(cls.tmp.name) / "brands.json"
        brands.write_text(json.dumps({"minimum": 3, "brands": [
            {"slug": "testfixture", "name": "Testfixture", "prefixes": ["testfixture"], "demand": {"keyword": "x", "volume": 10}},
            {"slug": "nobody", "name": "Nobody", "prefixes": ["nobodyatall"], "demand": {"keyword": "y", "volume": 99}}]}))
        env = dict(os.environ, ZV_SYNTHETIC="1", ZV_ENV="production", ZV_DIST=str(cls.dist), ZV_BRANDS=str(brands))
        cls.r = subprocess.run([sys.executable, str(APP / "scripts/build.py")], env=env, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_build_ok(self):
        self.assertEqual(self.r.returncode, 0, self.r.stderr[-800:])

    def test_sitemap_index_lists_existing_files_with_lastmod(self):
        index = (self.dist / "sitemap.xml").read_text()
        names = re.findall(r"<loc>https://zviratkum.cz/([^<]+)</loc>", index)
        self.assertTrue(names)
        for name in names:
            body = (self.dist / name).read_text()
            self.assertEqual(body.count("<url>"), body.count("<lastmod>"))
        self.assertIn("Sitemap: https://zviratkum.cz/sitemap.xml", (self.dist / "robots.txt").read_text())

    def test_every_json_ld_block_parses(self):
        types = set()
        for f in self.dist.rglob("index.html"):
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', f.read_text(), re.S):
                d = json.loads(block)
                for node in d.get("@graph", [d]):
                    types.add(node["@type"])
                    if node["@type"] == "Product":
                        self.assertIn("description", node)
                        self.assertNotIn("<", node["description"])
                        if "gtin14" in node:
                            self.assertFalse(node["gtin14"].startswith("0"), node["gtin14"])
                        self.assertEqual(node["offers"]["@type"], "AggregateOffer")
                        self.assertGreaterEqual(node["offers"]["offerCount"], 1)
                        self.assertLessEqual(float(node["offers"]["lowPrice"]), float(node["offers"]["highPrice"]))
        self.assertTrue({"Product", "BreadcrumbList", "ItemList", "Organization", "WebSite"} <= types, types)

    def test_listings_link_only_products_with_a_current_offer(self):
        # single-shop products are noindex,follow but useful to visitors; stale ones (no current offer) are never linked
        noindex = {f.parent.name for f in (self.dist / "produkt").glob("*/index.html")
                   if 'content="noindex' in f.read_text() and "Žádná nabídka teď není aktuální" in f.read_text()}
        for f in self.dist.glob("*/index.html"):
            linked = set(re.findall(r'href="/produkt/([^/]+)/"', f.read_text().split('id="grid"', 1)[-1].split("</ul>", 1)[0]))
            self.assertFalse(linked & noindex, f)

    def test_single_shop_products_are_noindex_and_out_of_the_sitemap(self):
        sitemap = "".join(f.read_text() for f in self.dist.glob("sitemap-products-*.xml"))
        checked = 0
        for f in (self.dist / "produkt").glob("*/index.html"):
            html = f.read_text()
            shops = len(set(re.findall(r'data-placement="product_offer"[^>]*data-shop="([^"]+)"|data-shop="([^"]+)"[^>]*data-placement="product_offer"', html)))
            if "Žádná nabídka teď není aktuální" in html or shops != 1:
                continue
            checked += 1
            self.assertIn('content="noindex,follow"', html, f)
            self.assertNotIn(f"/produkt/{f.parent.name}/<", sitemap)
        self.assertTrue(checked)

    def test_brand_hub_lists_the_brand_and_links_products_to_it(self):
        hub = (self.dist / "znacky/testfixture/index.html").read_text()
        self.assertIn("<h1>Testfixture</h1>", hub)
        self.assertIn('content="index,follow"', hub)
        self.assertTrue(re.findall(r'href="/produkt/testfixture-[^"]+/"', hub))
        self.assertFalse((self.dist / "znacky/nobody").exists())
        self.assertIn('href="/znacky/testfixture/"', (self.dist / "znacky/index.html").read_text())
        self.assertIn("/znacky/testfixture/</loc>", (self.dist / "sitemap-listings.xml").read_text())

    def test_titles_fit_and_internal_links_keep_the_slash(self):
        for f in list(self.dist.rglob("index.html"))[:400]:
            html = f.read_text()
            title = re.search(r"<title>(.*?)</title>", html).group(1)
            self.assertLessEqual(len(title), 80, title)
            for href in re.findall(r'href="(/[^"#?]*)"', html):
                if "." not in href.rsplit("/", 1)[-1]:
                    self.assertTrue(href.endswith("/"), (f, href))

    def test_redirects_stay_within_the_static_limit(self):
        p = self.dist / "_redirects"
        if p.exists():
            self.assertLessEqual(len(p.read_text().splitlines()), 2000)


if __name__ == "__main__":
    unittest.main()
