"""Integration boundaries: public routes, cache-safe modules, CJ ownership and data eligibility."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
import build
import partners
from zv import taxonomy
from zv.recommendations import comparable_products, small_food_packs


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ("href", "src", "action"):
            if a.get(key, "").startswith("/") and not a[key].startswith("//"):
                self.urls.append(a[key])


class PublicBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.temp.name) / "dist"
        result = subprocess.run([sys.executable, str(APP / "scripts/build.py")],
                                env=dict(os.environ, ZV_SYNTHETIC="1", ZV_ENV="production", ZV_DIST=str(cls.dist)),
                                capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_all_local_html_links_have_a_real_destination(self):
        missing = []
        for file in self.dist.rglob("*.html"):
            parser = Links()
            parser.feed(file.read_text())
            for url in parser.urls:
                path = urlsplit(url).path
                target = self.dist / path.lstrip("/")
                if path.endswith("/"):
                    target = target / "index.html"
                if not target.is_file():
                    missing.append((str(file.relative_to(self.dist)), url))
        self.assertEqual(missing, [], missing[:20])

    def test_module_graph_and_styles_share_content_hash(self):
        home = (self.dist / "index.html").read_text()
        asset = re.search(r'src="(/assets/[0-9a-f]{12}/app.js)"', home)
        self.assertIsNotNone(asset)
        folder = self.dist / asset.group(1).lstrip("/")
        self.assertIn('"./lib.js"', folder.read_text())
        for name in ("lib.js", "site.css", "tools.css", "editorial.css"):
            self.assertTrue((folder.parent / name).is_file(), name)
        self.assertFalse((self.dist / "assets/lib.js").exists())

    def test_homepage_publishes_the_latest_article_section(self):
        home = (self.dist / "index.html").read_text()
        self.assertIn(build.home_latest_articles(build.load_editorial()), home)
        self.assertEqual(home.count('id="nejnovejsi-clanky"'), 1)

    def test_private_tools_are_not_indexed_and_have_real_app_roots(self):
        sitemap = "".join(p.read_text() for p in self.dist.glob("sitemap*.xml"))
        for path, app in (("vydaje", "expenses"), ("denik", "diary"), ("hlidani", "watch"),
                          ("skenovat", "scan"), ("zkusenosti", "notes")):
            html = (self.dist / path / "index.html").read_text()
            self.assertIn(f'data-app="{app}"', html)
            self.assertIn('content="noindex,follow"', html)
            self.assertNotIn(f"https://zviratkum.cz/{path}/</loc>", sitemap)
        self.assertIn("https://zviratkum.cz/poradna/</loc>", sitemap)
        self.assertIn("https://zviratkum.cz/nastroje/</loc>", sitemap)

    def test_ean_lookup_preserves_collisions_without_guessing_variant(self):
        eans = json.loads((self.dist / "data/ean.json").read_text())
        self.assertTrue(eans)
        products = {}
        for shard in (self.dist / "data/p").glob("*.json"):
            products.update(json.loads(shard.read_text()))
        for code, slugs in eans.items():
            self.assertRegex(code, r"^\d{14}$")
            self.assertTrue(slugs)
            for slug in slugs:
                self.assertEqual(products[slug]["gtin"], code)
                self.assertTrue((self.dist / "produkt" / slug / "index.html").is_file())

    def test_camera_is_scoped_and_tracking_copy_matches_opt_in(self):
        headers = (self.dist / "_headers").read_text()
        self.assertIn("Permissions-Policy: camera=()", headers)
        self.assertIn("/skenovat/*\n  ! Permissions-Policy\n  Permissions-Policy: camera=(self)", headers)
        home = (self.dist / "index.html").read_text()
        self.assertNotIn("Nejvíc srovnávané", home)
        self.assertNotIn("googletagmanager.com/gtag/js", home)


class ProductRules(unittest.TestCase):
    def product(self, **kw):
        return dict({"slug": "base", "species": "pes", "category": "granule", "food_type": "kompletni",
                     "life_stage": "adult", "dog_size": "small", "vet_diet": False, "fresh": True,
                     "size": {"unit": "g", "total": 400}, "min_h": 10000, "u_min": 25000}, **kw)

    def test_food_alternatives_exclude_wrong_type_stage_species_and_units(self):
        base = self.product()
        good = self.product(slug="good")
        bad = [self.product(slug="kitten", species="kocka"), self.product(slug="puppy", life_stage="junior"),
               self.product(slug="extra", food_type="doplnkove"), self.product(slug="unknown", food_type=None),
               self.product(slug="vet", vet_diet=True), self.product(slug="stale", fresh=False),
               self.product(slug="litres", size={"unit": "ml", "total": 400}), self.product(slug="big", dog_size="large")]
        self.assertEqual(comparable_products(base, [base, good] + bad), [good])
        self.assertEqual(comparable_products(self.product(food_type=None), [good]), [])
        self.assertEqual(comparable_products(self.product(vet_diet=True), [good]), [])

    def test_small_packs_use_whole_multipack_weight(self):
        small = self.product()
        large = self.product(slug="multi", size={"unit": "g", "each": 85, "count": 12, "total": 1020})
        treat = self.product(slug="treat", category="pamlsky")
        self.assertEqual(small_food_packs([small, large, treat]), [small])

    def test_litter_alternatives_do_not_rank_litres_against_kilograms(self):
        base = self.product(category="stelivo", species="kocka", food_type=None, size={"unit": "g", "total": 4000})
        same = dict(base, slug="same-kg")
        other = dict(base, slug="other-litres", size={"unit": "ml", "total": 5000}, u_min=1)
        self.assertEqual(comparable_products(base, [same, other]), [same])

    def test_marketing_word_does_not_make_a_veterinary_diet(self):
        self.assertFalse(taxonomy.classify("Psi | Granule", "Brit Care Adult Hypoallergenic")['vet_diet'])
        self.assertTrue(taxonomy.classify("Psi | Granule", "X Veterinary Diet Renal")['vet_diet'])


class PartnerVerification(unittest.TestCase):
    def record(self, **kw):
        return dict({"id": "101951839", "publisherId": "123", "name": "Zviratkum.cz", "status": "ACTIVE",
                     "propertyTypeDetails": {"type": "WEBSITE", "websiteUrl": "https://zviratkum.cz/"}}, **kw)

    def check(self, records):
        class Fake:
            def gql(self, query, **kwargs):
                return {"promotionalProperties": {"resultList": records, "totalCount": len(records)}}
        return partners.check_pid(Fake(), "123", "101951839")

    def test_matching_name_is_insufficient_for_identity(self):
        self.assertTrue(self.check([self.record()])["ok"])
        for url in ("https://zviratkum.cz.evil.example", "https://evil.example/zviratkum.cz", "https://zviratkum.cz@evil.example", "javascript:zviratkum.cz"):
            self.assertFalse(self.check([self.record(propertyTypeDetails={"type": "WEBSITE", "websiteUrl": url})])["ok"])
        self.assertFalse(self.check([self.record(publisherId="456")])["ok"])
        self.assertFalse(self.check([self.record(status="INACTIVE")])["ok"])

    def test_property_lookup_paginates(self):
        target = self.record()
        queries = []
        class Fake:
            def gql(self, query, **kwargs):
                queries.append(query)
                return {"promotionalProperties": {"totalCount": 101, "resultList":
                        [{"id": str(i)} for i in range(100)] if len(queries) == 1 else [target]}}
        self.assertTrue(partners.check_pid(Fake(), "123", "101951839")["ok"])
        self.assertIn("offset: 100", queries[1])

    def test_production_cannot_republish_withdrawn_partner_or_stale_verification(self):
        now = datetime.now(timezone.utc)
        shops = {"a": {"enabled": True, "advertiser": "1"}, "b": {"enabled": True, "advertiser": "2"},
                 "c": {"enabled": False, "advertiser": "3"}}
        rep = {"checked": now.isoformat(), "pid": {"id": "101951839", "ok": True},
               "advertisers": {"1": {"joined": True, "active": True}, "2": {"joined": False, "active": True}}}
        with tempfile.TemporaryDirectory() as temp, patch.object(build, "STATE", Path(temp)):
            file = Path(temp) / "partners.json"
            with self.assertRaises(SystemExit):
                build.approved_shops(shops, env="production", now=now)
            file.write_text(json.dumps(rep))
            self.assertEqual(set(build.approved_shops(shops, env="production", now=now)), {"a"})
            for changed in ({"checked": (now - timedelta(days=2)).isoformat()},
                            {"checked": (now + timedelta(hours=1)).isoformat()}, {"pid": {"id": "101", "ok": True}}):
                bad = dict(rep, **changed)
                file.write_text(json.dumps(bad))
                with self.assertRaises(SystemExit):
                    build.approved_shops(shops, env="production", now=now)


if __name__ == "__main__":
    unittest.main()
