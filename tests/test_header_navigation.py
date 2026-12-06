"""Navigation preserves published routes while grouping a full pet catalogue."""
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv.html import Site
from zv import listings as L, taxonomy as T

HELP_LINKS = [("Průvodce výběrem", "/pruvodce/"), ("Blog a rady", "/poradna/"),
              ("Výbava", "/vybava/"), ("Plemena", "/plemena/"), ("Nástroje", "/nastroje/")]
FULL_NAV = [(label, f"/{L.SPECIES_SLUG[species]}/") for species, label, _ in T.SPECIES] + HELP_LINKS
DIRECT_SPECIES = ["/psi/", "/kocky/", "/hlodavci/", "/ptaci/", "/akvaristika/"]
MORE_SPECIES = ["/teraristika/", "/kone/", "/drubez-a-hospodarska-zvirata/"]


def navigation_fixture(asset_v, built_iso):
    """Browser-only fixture: the real template and assets, never written to dist."""
    site = Site("local", "", FULL_NAV, asset_v, built_iso)
    return site.layout("/__checks/header-navigation/", "Kontrola navigace", "",
                       '<h1>Kontrola navigace</h1><p>Osm kategorií zvířat a všechny pomocné stránky.</p>'
                       '<button id="navigation-outside" type="button">Mimo navigaci</button>', index=False)


class Navigation(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.stack = []
        self.links = []
        self.groups = {}
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if not self.stack:
            if tag == "nav" and attrs.get("id") == "primary-nav":
                self.stack.append((tag, attrs))
            return
        if tag == "details":
            self.groups[attrs["id"]] = {"attrs": attrs, "summary": ""}
        group = next((a["id"] for t, a in reversed(self.stack) if t == "details"), None)
        if tag == "a":
            self.links.append({"attrs": attrs, "group": group, "text": ""})
        self.stack.append((tag, attrs))

    def handle_data(self, data):
        if any(tag == "a" for tag, _ in self.stack):
            self.links[-1]["text"] += data
        if any(tag == "summary" for tag, _ in self.stack):
            group = next(a["id"] for tag, a in reversed(self.stack) if tag == "details")
            self.groups[group]["summary"] += data

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break


class HeaderNavigation(unittest.TestCase):
    def render(self, nav=FULL_NAV, path="/"):
        return Navigation(Site("local", "", nav, "test", "").layout(path, "Test", "", "<h1>Test</h1>"))

    def test_all_published_destinations_survive_once_with_complete_labels(self):
        nav = self.render()
        self.assertEqual([(link["text"], link["attrs"]["href"]) for link in nav.links], FULL_NAV)
        self.assertEqual([link["attrs"]["href"] for link in nav.links if link["group"] is None], DIRECT_SPECIES)
        self.assertEqual([link["attrs"]["href"] for link in nav.links if link["group"] == "nav-more-animals"], MORE_SPECIES)
        self.assertEqual([link["attrs"]["href"] for link in nav.links if link["group"] == "nav-help"], [href for _, href in HELP_LINKS])
        self.assertEqual(nav.groups["nav-more-animals"]["summary"], "Další zvířata")
        self.assertEqual(nav.groups["nav-help"]["summary"], "Rady a nástroje")

    def test_unpublished_routes_and_empty_groups_are_not_invented(self):
        for links, expected_groups in [([], set()), ([FULL_NAV[0]], set()),
                                       ([FULL_NAV[5]], {"nav-more-animals"}),
                                       ([HELP_LINKS[0]], {"nav-help"})]:
            with self.subTest(links=links):
                nav = self.render(links)
                self.assertEqual([(link["text"], link["attrs"]["href"]) for link in nav.links], links)
                self.assertEqual(set(nav.groups), expected_groups)

    def test_nested_page_marks_its_category_and_containing_group(self):
        for path, current, group in [("/kone/krmivo/", "/kone/", "nav-more-animals"),
                                     ("/poradna/jak-vybrat/", "/poradna/", "nav-help"),
                                     ("/psi/granule/", "/psi/", None),
                                     ("/", None, None)]:
            with self.subTest(path=path):
                nav = self.render(path=path)
                active = [link["attrs"]["href"] for link in nav.links if "aria-current" in link["attrs"]]
                self.assertEqual(active, [current] if current else [])
                highlighted = [key for key, value in nav.groups.items() if "is-current" in value["attrs"].get("class", "").split()]
                self.assertEqual(highlighted, [group] if group else [])


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--fixture":
        print(navigation_fixture(sys.argv[2], sys.argv[3]))
    else:
        unittest.main()
