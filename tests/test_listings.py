"""Publishing contracts for the finite category tree, not implementation snapshots."""
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import listings as L


def product(slug, category="granule", species="pes", **extra):
    return dict({"slug": slug, "title": f"Granule pro psy {slug}", "species": species, "category": category,
                 "fresh": True, "img": "", "life_stage": "dospely", "dog_size": None,
                 "offers": [{"eligible": True}], "u_min": 100, "min_h": 10000,
                 "brand": "Testbrand", "food_type": "kompletni", "vet_diet": False,
                 "size": None, "ulabel": None}, **extra)


class Elements(HTMLParser):
    def __init__(self, value):
        super().__init__()
        self.tags = []
        self.feed(value)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class CategoryPublishing(unittest.TestCase):
    def test_primary_food_hub_combines_only_real_food_without_duplicates(self):
        rows = [product(f"dry-{n}") for n in range(6)] + [product(f"wet-{n}", "mokre-krmivo") for n in range(6)]
        rows += [product(f"treat-{n}", "pamlsky") for n in range(6)]
        lists = L.primary_lists(rows)
        self.assertEqual(len(lists[("pes", "krmivo")]), 12)
        self.assertEqual(len(lists[("pes", "granule")]), 6)
        self.assertEqual(len(lists[("pes", None)]), 18)

    def test_empty_thin_and_entirely_stale_categories_are_not_published(self):
        self.assertEqual(L.primary_lists([product(str(n)) for n in range(5)]), {})
        self.assertEqual(L.primary_lists([product(str(n), fresh=False) for n in range(6)]), {})

    def test_former_category_temporarily_redirects_only_while_unpublished(self):
        rows = [product(f"terrarium-{n}", "akvaria", "teraristika", title=f"Terárium {n}") for n in range(6)]
        travel = [product(f"transport-{n}", "cestovani", "teraristika", title=f"Transportní box pro plazy {n}") for n in range(6)]
        thin = L.primary_lists(rows + travel[:5])
        self.assertNotIn(("teraristika", "cestovani"), thin)
        self.assertEqual(L.legacy_category_redirects(thin),
                         "/teraristika/cestovani /teraristika/ 302\n"
                         "/teraristika/cestovani/ /teraristika/ 302\n")
        self.assertEqual(L.legacy_category_redirects(L.primary_lists(rows + travel)), "")
        self.assertEqual(L.legacy_category_redirects({}), "")

    def test_explicit_shared_products_are_in_both_species_without_guessing(self):
        rows = [product(str(n), "misky", None, title=f"Fontána pro psy a kočky {n}") for n in range(6)]
        rows += [product("unknown", "misky", None, title="Basic neznámý model")]
        lists = L.primary_lists(rows)
        self.assertEqual(len(lists[("pes", "misky")]), 6)
        self.assertEqual(len(lists[("kocka", "misky")]), 6)
        self.assertNotIn("unknown", {v["slug"] for v in lists[("pes", None)]})

    def test_children_are_distinct_subsets_and_respect_structured_evidence(self):
        rows = [product(f"adult-{n}") for n in range(6)]
        rows += [product(f"puppy-{n}", life_stage="mlady") for n in range(6)]
        rows += [product("unknown", life_stage=None)]
        lists = L.primary_lists(rows)
        children = L.child_lists("pes", lists)
        by_slug = {x["slug"]: x for x in children}
        self.assertEqual(len(by_slug["pro-stenata"]["items"]), 6)
        self.assertEqual({v["life_stage"] for v in by_slug["pro-stenata"]["items"]}, {"mlady"})
        self.assertNotIn("pro-seniory", by_slug)
        self.assertFalse(L.child_lists("pes", L.primary_lists(rows[:6])))
        for child in children:
            self.assertLess(len(child["items"]), len(lists[("pes", child["parent"])]))
            self.assertIn(child["parent"], child["path"])

    def test_explicit_equipment_types_do_not_turn_parts_into_fountains(self):
        rows = [product(f"fountain-{n}", "misky", title=f"Fontána pro psy s filtrem {n}") for n in range(6)]
        rows += [product(f"filter-{n}", "misky", title=f"Náhradní filtr pro fontánu {n}") for n in range(6)]
        rows += [product("part", "misky", title="Miska pro fontánu")]
        children = L.child_lists("pes", L.primary_lists(rows))
        fountain = next(x for x in children if x["slug"] == "fontany")
        self.assertEqual({v["slug"].split("-")[0] for v in fountain["items"]}, {"fountain"})

    def test_hub_and_parent_links_point_to_known_emitted_nodes(self):
        rows = [product(f"collar-{n}", "venceni", title=f"Obojek pro psy {n}") for n in range(6)]
        rows += [product(f"harness-{n}", "venceni", title=f"Postroj pro psy {n}") for n in range(6)]
        lists = L.primary_lists(rows)
        children = L.child_lists("pes", lists)
        published = {f"/psi/{c}/" for sp, c in lists if c} | {x["path"] for x in children}
        for parent in (None, "venceni"):
            entries = L.category_entries("pes", lists, children, parent)
            html = L.category_navigation(entries, "Kategorie")
            hrefs = {attrs["href"] for tag, attrs in Elements(html).tags if tag == "a"}
            self.assertTrue(hrefs <= published)
            self.assertTrue(hrefs)
        self.assertIn("/psi/venceni/", published)
        self.assertIn("/psi/venceni/obojky/", published)

    def test_equipment_copy_does_not_claim_feeding_cost(self):
        self.assertEqual(L.category_title("pes", "pelisky"), "Pelíšky a deky pro psy")
        self.assertIn("škrabadla", L.category_title("kocka", "pelisky"))
        for category in ("hracky", "venceni", "pelisky", "obleceni", "cestovani"):
            self.assertNotIn("krmení", L.description("pes", category))
            self.assertNotIn("kilogram", L.description("pes", category))
        self.assertIn("kilogram", L.description("pes", "granule"))

    def test_catalogue_markup_escapes_titles_and_image_urls(self):
        entry = dict(title='<script>alert(1)</script>', path='/psi/test/', icon='food',
                     items=[product("p", img='https://example.cz/a" onerror="bad')])
        html = L.category_navigation([entry], "Kategorie")
        self.assertNotIn("<script", html)
        self.assertNotIn('onerror="', html)
        self.assertIn('alt=""', html)
        self.assertIn('class="category-tile"', html)


if __name__ == "__main__":
    unittest.main()
