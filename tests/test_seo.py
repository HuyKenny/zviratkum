"""Search snippets, structured data, sitemap index with lastmod, retired-product redirects (production synthetic build)."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import seo as SEO  # noqa: E402
from zv import category_content as G  # noqa: E402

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

    def test_numeric_changes_count_but_offer_refreshes_do_not(self):
        html = '<li data-price-at="2026-12-01T10:00:00Z">500 g za 75 Kč</li>'
        self.assertEqual(SEO.page_signature(html), SEO.page_signature(html.replace("01T10", "02T11")))
        self.assertNotEqual(SEO.page_signature(html), SEO.page_signature(html.replace("500", "600")))
        self.assertNotEqual(SEO.page_signature(html), SEO.page_signature(html.replace("75", "80")))


class Retired(unittest.TestCase):
    pack = {"title": "Granule <test>", "gtin": "08595602526352", "brand": "Test", "pack": "1x3000g",
            "species": "pes", "category": "granule", "shops": 2, "price": 54900, "at": "2026-12-01"}

    def test_redirect_only_to_live_identical_pack(self):
        prev = {"published": {"old": self.pack, "legacy": "/psi/"}, "retired": {"older": ["/", "2026-11-30"]}}
        retired, rules, temp = B.R.transitions(prev, {"new": self.pack}, "2026-12-02", 14)
        self.assertEqual(rules, "/produkt/old/ /produkt/new/ 301\n")
        self.assertFalse(temp)
        for replacement in [dict(self.pack, pack="3x1000g"), dict(self.pack, gtin=None),
                            dict(self.pack, brand="Other"), dict(self.pack, shops=0)]:
            self.assertFalse(B.R.transitions(prev, {"new": replacement}, "2026-12-02", 14)[1])
        self.assertFalse(B.R.transitions(prev, {"x": self.pack, "y": self.pack}, "2026-12-02", 14)[1])
        self.assertEqual(B.R.transitions({"retired": retired}, {"old": self.pack}, "2026-12-03", 14), ({}, "", {}))

    def test_temporary_detail_has_no_current_offer_and_expires(self):
        prev = {"published": {"old": self.pack}}
        retired, rules, temp = B.R.transitions(prev, {}, "2026-12-02", 14)
        self.assertFalse(rules)
        html = B.R.temporary_page(B.Site("production", "", [], "a"), "old", temp["old"], {"/psi/granule/"})
        self.assertIn("Granule &lt;test&gt;", html)
        self.assertIn('href="/psi/granule/"', html)
        self.assertIn('content="noindex,follow"', html)
        self.assertIn("1. 12. 2026", html)
        self.assertNotIn("InStock", html)
        self.assertNotIn("AggregateOffer", html)
        self.assertEqual(B.R.transitions({"retired": retired}, {}, "2026-12-16", 14), ({}, "", {}))

    def test_static_rule_budget(self):
        prev = {"published": {f"p{i}": self.pack for i in range(10)}}
        _, rules, _ = B.R.transitions(prev, {"new": self.pack}, "2026-12-02", 14, limit=3)
        self.assertEqual(len(rules.splitlines()), 3)


class BuyingGuides(unittest.TestCase):
    def test_separate_guides_and_reciprocal_species_links(self):
        dog = G.guide_for("pes", "granule")
        cat = G.guide_for("kocka", "granule")
        for field in ("profile_id", "lead", "criteria", "comparison", "sections", "questions"):
            self.assertNotEqual(dog[field], cat[field])
        paths = {"/poradna/jak-krmit-kote/", "/poradna/jak-casto-krmit-stene/"}
        kitten = G.buying_guide_links("kocka", "granule", "pro-kotata", paths)
        self.assertIn('href="/poradna/jak-krmit-kote/"', kitten)
        self.assertNotIn("krmit-stene", kitten)

    def test_dry_food_comparisons_are_available_without_javascript(self):
        for species in ("pes", "kocka"):
            table = G.guide_for(species, "granule")["comparison"]
            html = G.render_guide("Granule", species, "granule")
            self.assertIn('class="category-comparison"', html)
            self.assertIn(table["title"], html)
            self.assertGreaterEqual(html.count('scope="row"'), 2)
            for label in table["columns"][1:]:
                self.assertEqual(html.count(f'data-label="{label}"'), len(table["rows"]))

    def test_unit_price_summary_ignores_stale_samples_and_unknown_sizes(self):
        base = dict(category="granule", fresh=True, size={"unit": "g", "total": 500}, title="Granule")
        packs = [dict(base, u_min=p) for p in (2700, 8700, 19000)]
        bad = [dict(base, u_min=1, fresh=False), dict(base, u_min=2, title="Vzorek"),
               dict(base, u_min=3, size=None), dict(base, u_min=4, size={"total": 150, "unit": "g"})]
        self.assertFalse(B.L.dry_price_summary("kocka", bad))
        html = B.L.dry_price_summary("pes", packs + bad)
        self.assertIn("87 Kč/kg", html.replace(chr(160), " "))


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

    def test_sitemap_canonical_and_visibility_match_every_public_url(self):
        seen = set()
        for f in self.dist.glob("sitemap-*.xml"):
            for loc in ET.parse(f).findall(".//{*}loc"):
                self.assertNotIn(loc.text, seen)
                seen.add(loc.text)
                path = loc.text.removeprefix(B.SITE).lstrip("/")
                html = (self.dist / path / "index.html").read_text()
                self.assertIn(f'<link rel="canonical" href="{loc.text}">', html)
                self.assertIn('content="index,follow,max-image-preview:large"', html)
        self.assertIn(B.SITE + "/redakce/", seen)
        self.assertNotIn(B.SITE + "/hledat/", seen)
        self.assertNotIn("Disallow: /hledat/", (self.dist / "robots.txt").read_text())

    def test_editorial_profile_and_rodent_budget(self):
        rodents = [item for item in B.load_editorial()["guides"] if item["species"] == "hlodavci"]
        home = B.home_latest_articles({"guides": rodents})
        self.assertIn("Hlodavci a králíci", home)
        self.assertNotIn("Život s kočkou", home)
        article = (self.dist / "poradna/kolik-stoji-krecek-a-morce/index.html").read_text()
        for n in (105 + 122, 169 + 4 * 86 + 2 * 122):
            self.assertIn(f"{n} Kč", article)
        self.assertIn('rel="author" href="/redakce/"', article)
        self.assertIn('"url":"https://zviratkum.cz/redakce/"', article)
        self.assertNotIn("reviewedBy", article)
        self.assertIn("veterinární revizi", (self.dist / "redakce/index.html").read_text())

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
        self.assertIn('content="index,follow,max-image-preview:large"', hub)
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
