"""Large category menus retain crawlable links and usable native disclosures."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zv import listings as L
from zv.html import Site
from test_listings import Elements, product


def entries():
    types = [dict(title=f"Granule pro konkrétní potřebu {n}", path=f"/psi/granule/typ-{n}/",
                  icon="food", items=[product(str(n))], subs=[]) for n in range(13)]
    brands = [dict(title=f"Granule značky {n} a její produktové řady", path=f"/psi/granule/znacka-{n}/",
                   icon="food", items=[product(str(n))], subs=[], brand=True) for n in range(25)]
    return types + brands


def fixture(asset_v, built_iso):
    # Browser-only stress fixture uses the real production renderer and assets.
    nav = L.category_navigation(entries(), "Podkategorie granulí", max_visible=8)
    body = ('<header class="catalog-header"><h1>Kontrola rozsáhlých kategorií</h1>'
            '<p class="lead">Testovací nabídka se třinácti typy a pětadvaceti značkami.</p>'
            '<a class="catalog-skip" href="#produkty">Přejít na produkty</a></header>'
            + nav + '<section><h2 id="produkty">Produkty</h2><p>Začátek nabídky produktů.</p></section>')
    return Site("local", "", [("Psi", "/psi/")], asset_v, built_iso).layout(
        "/__checks/category-navigation/", "Kontrola kategorií", "", body, index=False, page_class="pg-list")


class CategoryNavigation(unittest.TestCase):
    def test_long_navigation_keeps_every_destination_in_published_html(self):
        rows = entries()
        html = L.category_navigation(rows, "Podkategorie", max_visible=8)
        tags = Elements(html).tags
        self.assertEqual({a["href"] for tag, a in tags if tag == "a"}, {e["path"] for e in rows})
        self.assertEqual(sum(a.get("class") == "category-tile" for _, a in tags), 8)
        disclosures = [a for tag, a in tags if tag == "details"]
        self.assertEqual(len(disclosures), 2)
        self.assertTrue(all("open" not in a for a in disclosures))
        self.assertIn("Další podkategorie (5)", html)
        # 12 most relevant brands stay visible as plain links, the other 13 are folded
        self.assertEqual(html.split('class="brand-chips"', 1)[1].split("</ul>", 1)[0].count("<a "), 12)
        self.assertIn("Všechny značky a řady (25)", html)

    def test_small_navigation_does_not_add_empty_controls(self):
        html = L.category_navigation(entries()[:3], "Podkategorie", max_visible=8)
        self.assertNotIn("<details", html)
        self.assertEqual(html.count('class="category-tile"'), 3)
        self.assertEqual(L.category_navigation([], "Podkategorie", max_visible=8), "")

    def test_labels_and_destinations_are_escaped_in_compact_links(self):
        row = dict(entries()[-1], title='<img src=x onerror="bad">', path='/psi/granule/test/?a="')
        html = L.category_navigation([row], "<Značky>", max_visible=8)
        tags = Elements(html).tags
        self.assertFalse(any(tag == "img" for tag, _ in tags))
        self.assertIn("&lt;img", html)
        self.assertIn("&lt;Značky&gt;", html)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--fixture":
        print(fixture(sys.argv[2], sys.argv[3]))
    else:
        unittest.main()
