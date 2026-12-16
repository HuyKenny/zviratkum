"""Meaningful editorial data, recommendation and publishing checks; no network."""
import copy
import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import editorial as E  # noqa: E402
from zv.html import Site  # noqa: E402


def product(slug, category="hracky", species="pes", fresh=True, eligible=True, title=None, price=10000, vet=False):
    return {"slug": slug, "title": title or f"Hračka {slug}", "species": species, "category": category,
            "fresh": fresh, "min_h": price, "vet_diet": vet, "offers": [{"eligible": eligible}]}


class MemoryOut:
    def __init__(self):
        self.pages = {}
        self.sitemap = []

    def page(self, path, html, index=False):
        self.pages[path] = html
        if index:
            self.sitemap.append(path)


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class Editorial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = E.load_editorial()

    def test_curated_pages_have_sources_and_real_crosslinks(self):
        self.assertGreaterEqual(len(self.data["guides"]), 28)
        self.assertEqual(len(self.data["checklists"]), 2)
        self.assertGreaterEqual(len(self.data["breeds"]), 33)
        for key in E.COLLECTIONS:
            for item in self.data[key]:
                self.assertTrue(E.used_sources(item), item["slug"])
                self.assertTrue(item.get("sections") or item.get("items"), item["slug"])
        for item in self.data["breeds"]:
            self.assertTrue(any(source_id.startswith(("fci_", "fife_")) for source_id in item["sources"]))
            self.assertFalse(set(item["categories"]) & E.T.FOOD_CATS)

    def test_latest_articles_follow_publication_not_file_order_or_update_date(self):
        guides = [
            {"slug": "legacy", "updated": "2026-12-09"},
            {"slug": "old", "published": "2026-12-01", "updated": "2026-12-09"},
            {"slug": "z-topic", "published": "2026-12-07"},
            {"slug": "a-topic", "published": "2026-12-07"},
            {"slug": "newest", "published": "2026-12-08"},
        ]
        for order in (guides, list(reversed(guides))):
            self.assertEqual([item["slug"] for item in E.latest_guides(order)], ["newest", "a-topic", "z-topic"])
            self.assertEqual(E.latest_guides(order, 5)[-1]["slug"], "legacy")

    def test_all_articles_have_distinct_local_responsive_cover_assets(self):
        covers = set()
        for item in self.data["guides"]:
            with self.subTest(slug=item["slug"]):
                image = item["image"]
                self.assertEqual((image["width"], image["height"]), (1200, 800))
                self.assertTrue(image["alt"].strip())
                # AI illustrations say so; stock photos name the photographer and the library (Pexels licence).
                self.assertRegex(image["credit"], r"AI|^Foto: .+ / (Pexels|Pixabay)$")
                for field in ("src", "thumbnail"):
                    content = (APP / "static" / image[field].lstrip("/")).read_bytes()
                    self.assertEqual(content[:4], b"RIFF")
                    self.assertEqual(content[8:12], b"WEBP")
                    self.assertLess(len(content), 180_000 if field == "src" else 70_000)
                    if field == "src":
                        self.assertNotIn(content, covers, "Articles must not reuse a generic cover")
                        covers.add(content)

    def test_homepage_latest_cards_link_to_new_articles_with_their_own_covers(self):
        html = E.home_latest_articles(self.data)
        self.assertIn('id="nejnovejsi-clanky"', html)
        self.assertIn("Nejnovější články", html)
        elements = Elements(html).elements
        links = [attrs["href"] for tag, attrs in elements if tag == "a" and attrs.get("class", "").startswith("advice-card ")]
        newest = E.latest_guides(self.data["guides"])
        self.assertEqual(links, [f'/poradna/{item["slug"]}/' for item in newest])
        dated = sorted((item["published"] for item in self.data["guides"] if item.get("published")), reverse=True)
        self.assertEqual([item.get("published") for item in newest], dated[:3])
        for item in newest:
            self.assertIn(f'src="{item["image"]["src"]}"', html)
            self.assertIn(item["image"]["thumbnail"] + " 600w", html)
            self.assertIn('datetime="' + item["published"] + '"', html)
        self.assertNotIn("hero-pets.webp", html)

    def test_missing_cover_file_stops_publication(self):
        data = copy.deepcopy(self.data)
        data["guides"][0]["image"]["thumbnail"] = "/img/editorial/missing-file.webp"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "editorial.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "image asset is missing"):
                E.load_editorial(path)

    def test_build_rejects_bad_sources_and_crosslinks(self):
        for change in ("source", "link", "slug"):
            data = copy.deepcopy(self.data)
            if change == "source":
                data["sources"]["dog_toys"]["url"] = "javascript:alert(1)"
            elif change == "link":
                data["guides"][0]["related"].append("poradna/nonexistent")
            else:
                data["guides"][0]["slug"] = "../../outside"
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "editorial.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    E.load_editorial(path)

    def test_in_text_links_are_allow_listed_and_escaped(self):
        html = E.inline_html('A <b> [dárky](https://pranicky.cz/x) a [rada](/poradna/jak-zabavit-kocku/).')
        self.assertIn('<a href="https://pranicky.cz/x">dárky</a>', html)
        self.assertIn('<a href="/poradna/jak-zabavit-kocku/">rada</a>', html)
        self.assertIn("&lt;b&gt;", html)
        self.assertEqual(E.plain_text("[dárky](https://pranicky.cz/x)"), "dárky")
        for target, field in (("https://example.com/", "paragraphs"), ("http://pranicky.cz/", "paragraphs"),
                              ("/poradna/neexistuje/", "paragraphs"), ("https://pranicky.cz/", "takeaway")):
            with self.subTest(target=target, field=field), tempfile.TemporaryDirectory() as tmp:
                data = copy.deepcopy(self.data)
                guide = data["guides"][0]
                if field == "takeaway":
                    guide["takeaway"] = [f"[odkaz]({target})"]
                else:
                    guide["sections"][0]["paragraphs"] = [f"Text [odkaz]({target})."]
                path = Path(tmp) / "editorial.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    E.load_editorial(path)

    def test_batch_merge_refuses_replaced_sources_and_duplicate_routes(self):
        base = json.loads(E.DATA.read_text(encoding="utf-8"))
        guide = copy.deepcopy(base["guides"][0])
        for kind in ("source", "route"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                batch = {"version": 1, "sources": {}, "guides": [guide]}
                if kind == "source":
                    batch["sources"]["dog_toys"] = base["sources"]["dog_toys"]
                root.joinpath("batch.json").write_text(json.dumps(batch), encoding="utf-8")
                with patch.object(E, "GUIDE_DATA", root), self.assertRaises(ValueError):
                    E.load_editorial()

    def test_new_articles_have_distinct_complete_content_and_real_dates(self):
        new = [item for item in self.data["guides"] if item.get("published")]
        self.assertGreaterEqual(len(new), 24)
        self.assertGreaterEqual(sum(item["species"] == "pes" for item in new), 12)
        self.assertGreaterEqual(sum(item["species"] == "kocka" for item in new), 12)
        paragraphs = set()
        for item in new:
            with self.subTest(article=item["slug"]):
                self.assertRegex(item["published"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertGreaterEqual(item["reviewed"], item["published"])
                self.assertTrue(item.get("meta_description"))
                self.assertGreaterEqual(len(item["sections"]), 5)
                self.assertGreaterEqual(len(item["faq"]), 3)
                self.assertGreaterEqual(len(E.used_sources(item)), 3)
                self.assertGreaterEqual(len({self.data["sources"][source_id]["url"] for source_id in E.used_sources(item)}), 3)
                for section in item["sections"]:
                    for block in (section, *section.get("subsections", [])):
                        for text in block.get("paragraphs", []):
                            self.assertNotIn(text, paragraphs, "Repeated full paragraph in new articles")
                            paragraphs.add(text)

    def test_article_validation_rejects_missing_faq_sources_and_broken_tables(self):
        for kind in ("faq", "table", "date"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                data = copy.deepcopy(self.data)
                guide = data["guides"][0]
                if kind == "faq":
                    guide["faq"][0]["sources"] = ["missing_source"]
                elif kind == "table":
                    guide["sections"][0]["table"] = {"headers": ["A", "B"], "rows": [["A"]]}
                else:
                    guide["published"] = "2026-12-07"
                    guide["updated"] = "2026-12-06"
                path = Path(tmp) / "editorial.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    E.load_editorial(path)

    def test_examples_are_fresh_correct_species_and_not_food(self):
        item = self.data["guides"][0]
        variants = [product("ok"), product("old", fresh=False), product("unavailable", eligible=False),
                    product("cat", species="kocka"), product("food", category="granule"), product("vet", vet=True)]
        for variant in variants:
            variant["title"] = "Odolná hračka pro psa"
        self.assertEqual([v["slug"] for v in E.select_products(item, variants)], ["ok"])

    def test_durable_toy_article_requires_declared_durability_and_caps_offers(self):
        item = self.data["guides"][0]
        variants = [product("latex-ball", title="Latexová hračka míček"),
                    product("ordinary-ball", title="Míček pro psa"),
                    product("chew", title="Kousací hračka pro psa")]
        html = E.product_examples(item, variants, {}, E.fallback_card, {"/psi/hracky/"}, article=True)
        self.assertNotIn('data-list="', html)
        self.assertIn('href="/psi/hracky/"', html)
        variants += [product(f"durable-{i}", title=f"Odolná hračka Extreme {i}") for i in range(7)]
        html = E.product_examples(item, variants, {}, E.fallback_card, {"/psi/hracky/"}, article=True)
        self.assertEqual(html.count('data-list="'), 3)
        self.assertNotIn('data-list="latex-ball"', html)
        self.assertNotIn('data-list="ordinary-ball"', html)
        self.assertIn("Nejde o naše testování", html)

    def test_scratching_guide_does_not_show_beds_or_dog_products(self):
        item = next(i for i in self.data["guides"] if i["slug"] == "jak-vybrat-skrabadlo")
        variants = [product("bed", "pelisky", "kocka", title="Pelíšek pro kočky"),
                    product("scratch", "pelisky", "kocka", title="Škrabadlo pro kočky"),
                    product("wrong", "pelisky", "pes", title="Škrabadlo")]
        self.assertEqual([v["slug"] for v in E.select_products(item, variants)], ["scratch"])

    def test_fountain_examples_exclude_replacement_parts(self):
        item = {"species": "kocka", "categories": ["misky"], "product_terms": ["fontán"],
                "product_exclude_terms": ["filtr", "čerpadl"]}
        variants = [product("fountain", "misky", "kocka", title="Fontána pro kočky"),
                    product("filter", "misky", "kocka", title="Filtr do fontány"),
                    product("pump", "misky", "kocka", title="Čerpadlo do fontány")]
        self.assertEqual([v["slug"] for v in E.select_products(item, variants)], ["fountain"])

    def test_examples_are_capped_and_include_several_categories(self):
        item = self.data["checklists"][0]
        variants = [product(f"toy-{i}", price=1000 + i) for i in range(10)]
        variants += [product("bowl", "misky", price=30000), product("bed", "pelisky", price=40000)]
        selected = E.select_products(item, variants)
        self.assertEqual(len(selected), 6)
        self.assertEqual({v["category"] for v in selected}, {"misky", "pelisky", "hracky"})
        self.assertEqual(len({v["slug"] for v in selected}), 6)

    def test_category_links_use_only_actual_published_paths(self):
        item = self.data["checklists"][0]
        html = E.category_links(item, {"/psi/hracky/"})
        self.assertIn('href="/psi/hracky/"', html)
        self.assertNotIn('href="/psi/misky/"', html)
        self.assertEqual(E.category_links(item, set()), "")
        variants = [product(str(i)) for i in range(5)]
        self.assertNotIn("/psi/hracky/", E.listing_paths_for(variants))
        self.assertIn("/psi/hracky/", E.listing_paths_for(variants + [product("six")]))

    def test_specific_category_links_fall_back_when_not_published(self):
        item = {"species": "kocka", "categories": ["misky"], "category_paths": ["/kocky/misky/fontany/"]}
        html = E.category_links(item, {"/kocky/misky/", "/kocky/misky/fontany/"})
        self.assertIn('href="/kocky/misky/fontany/"', html)
        self.assertNotIn('href="/kocky/misky/"', html)
        html = E.category_links(item, {"/kocky/misky/"})
        self.assertIn('href="/kocky/misky/"', html)
        self.assertNotIn('href="/kocky/misky/fontany/"', html)

    def test_full_library_is_ssr_indexable_and_sourced(self):
        out = MemoryOut()
        site = Site("production", "", [], "test")
        report = E.build_editorial_pages(out, site, [product("real-toy", title="Odolná hračka Extreme")], {}, listing_paths=set())
        self.assertEqual(len(out.pages), sum(len(self.data[key]) + 1 for key in E.COLLECTIONS) + len(E.GUIDE_HUBS))
        self.assertEqual(set(report["pages"]), set(out.sitemap))
        guide = out.pages["/poradna/odolne-hracky-pro-psa/"]
        self.assertIn('content="index,follow"', guide)
        self.assertIn('href="https://zviratkum.cz/poradna/odolne-hracky-pro-psa/"', guide)
        self.assertIn('id="section-1"', guide)
        self.assertIn('data-list="real-toy"', guide)
        self.assertIn('href="https://www.dogstrust.org.uk/', guide)
        self.assertIn('"@type": "Article"', guide)
        self.assertNotIn('"reviewRating"', guide)
        schemas = [json.loads(value) for value in re.findall(r'<script type="application/ld\+json">(.*?)</script>', guide)]
        article = next(value for value in schemas if value["@type"] == "Article")
        self.assertEqual(article["author"]["@type"], "Organization")
        self.assertEqual(article["author"]["name"], "Redakce Zvířátkům")
        self.assertEqual(article["image"]["url"], "https://zviratkum.cz/img/editorial/odolne-hracky-pro-psa.webp")
        self.assertNotIn("datePublished", article)  # Do not invent a publication history.
        self.assertIn("https://www.kongcompany.com/faq/", article["citation"])
        self.assertIn('property="og:type" content="article"', guide)
        self.assertIn('href="#section-1"', guide)
        self.assertIn('class="blog-article-cover"', guide)
        self.assertIn('class="tbl-wrap article-table"', guide)
        self.assertEqual(sum(tag == "h1" for tag, _ in Elements(guide).elements), 1)
        index = out.pages["/poradna/"]
        self.assertIn('href="/poradna/psi/"', index)
        self.assertIn('href="/poradna/kocky/"', index)
        self.assertLessEqual(index.count('class="blog-story-link"'), 6 * len(E.GUIDE_HUBS))
        self.assertIn('href="/poradna/dalsi-zvirata/"', index)
        self.assertEqual(index.count('class="blog-story-image"'), index.count('class="blog-story-link"'))
        for species, hub in E.GUIDE_HUBS.items():
            path = f'/poradna/{hub["slug"]}/'
            self.assertIn(path, out.sitemap)
            hub_html = out.pages[path]
            for item in self.data["guides"]:
                self.assertEqual(f'class="blog-story-link" href="/poradna/{item["slug"]}/"' in hub_html,
                                 E.hub_of(item["species"]) == species)
        for item in self.data["guides"]:
            article_html = out.pages[f'/poradna/{item["slug"]}/']
            self.assertIn('class="blog-article-cover"', article_html)
            self.assertIn('src="' + item["image"]["src"] + '"', article_html)
            self.assertIn('property="og:image" content="https://zviratkum.cz' + item["image"]["src"] + '"', article_html)
            self.assertIn(item["image"]["thumbnail"] + " 600w", article_html)
            if item.get("published"):
                schemas = [json.loads(value) for value in re.findall(r'<script type="application/ld\+json">(.*?)</script>', article_html)]
                article = next(value for value in schemas if value["@type"] == "Article")
                self.assertEqual(article["datePublished"], item["published"])
                self.assertIn('content="' + E.esc(item["meta_description"]) + '"', article_html)
                self.assertNotIn('<div class="blog-story-image"></div>', article_html)
        self.assertIn("Plemeno není předpis krmiva", out.pages["/plemena/jorksirsky-terier/"])
        cat_page = out.pages["/plemena/ragdoll/"]
        self.assertIn("Základ podle standardu FIFe", cat_page)
        self.assertIn("zdravotní potřeby kočky", cat_page)
        self.assertNotIn("zdravotní potřeby psa", cat_page)
        self.assertIn("<title>Cane corso: velikost, váha a srst podle FCI | Zvířátkům</title>", out.pages["/plemena/cane-corso/"])
        index = out.pages["/plemena/"]
        self.assertLess(index.index("<h2>Psi</h2>"), index.index("<h2>Kočky</h2>"))

    def test_food_guides_link_to_available_categories_without_claiming_no_offers(self):
        item = {"slug": "feeding", "species": "pes", "categories": ["granule"],
                "selection_note": "Porovnejte balení již zvoleného kompletního krmiva."}
        html = E.product_examples(item, [product("food", category="granule")], {}, E.fallback_card,
                                  {"/psi/granule/"}, article=True)
        self.assertIn('href="/psi/granule/"', html)
        self.assertNotIn("teď nemáme", html)
        self.assertNotIn('class="card"', html)

    def test_empty_catalogue_keeps_useful_content_without_fake_products(self):
        out = MemoryOut()
        E.build_editorial_pages(out, Site("staging", "", [], "test"), [], {}, listing_paths=set())
        guide = out.pages["/poradna/jak-vybrat-skrabadlo/"]
        self.assertIn("teď nemáme vhodné aktuální nabídky", guide)
        self.assertNotIn('data-list="', guide)
        self.assertIn('content="noindex,follow"', guide)

    def test_empty_examples_fall_back_only_to_an_existing_species_hub(self):
        item = self.data["guides"][0]
        for paths, expected in ((set(), False), ({"/kocky/"}, False), ({"/psi/"}, True),
                                ({"/psi/", "/psi/hracky/"}, False)):
            html = E.product_examples(item, [], {}, E.fallback_card, paths)
            self.assertEqual('href="/psi/"' in html, expected)
            self.assertNotIn('href="/kocky/"', html)
            self.assertEqual('href="/psi/hracky/"' in html, "/psi/hracky/" in paths)
            self.assertNotIn('class="card"', html)

    def test_checklists_have_no_presets_and_persistence_is_opt_in(self):
        html = E.render_checklist(self.data["checklists"][0], set())
        inputs = [attrs for tag, attrs in Elements(html).elements if tag == "input"]
        checkboxes = [attrs for attrs in inputs if attrs.get("type") == "checkbox"]
        self.assertEqual(len(checkboxes), 8)  # 7 real checklist items + persistence opt-in
        self.assertFalse(any("checked" in attrs for attrs in checkboxes))
        self.assertEqual(sum("data-checklist-persist" in attrs for attrs in inputs), 1)
        self.assertEqual(sum("data-checklist-note" in attrs for attrs in inputs), 7)
        self.assertNotIn("<script", html)

    def test_untrusted_catalogue_text_is_escaped(self):
        variant = product('slug" onclick="bad', title="<img src=x onerror=bad>")
        html = E.fallback_card(variant, {})
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)
        self.assertNotIn('onclick="bad', html)


if __name__ == "__main__":
    unittest.main()
