"""Buying guidance covers published intents and cannot create unsafe or dead links."""
import copy
import json
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import category_content as G
from zv import listings as L
from zv.editorial import load_editorial


class Elements(HTMLParser):
    def __init__(self, value):
        super().__init__()
        self.tags = []
        self.feed(value)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class CategoryContent(unittest.TestCase):
    def test_every_registered_child_has_a_specific_guide(self):
        missing = []
        generic = []
        total = 0
        for sp in L.SPECIES_SLUG:
            for child in L.selections(sp):
                total += 1
                guide = G.guide_for(sp, child["parent"], child["slug"])
                if not guide:
                    missing.append(f'{sp}/{child["parent"]}/{child["slug"]}')
                elif guide["profile_id"] == G.guide_for(sp, child["parent"])["profile_id"]:
                    generic.append(f'{sp}/{child["parent"]}/{child["slug"]}')
        self.assertGreater(total, 100)
        self.assertFalse(missing, f"Missing reviewed child guides: {missing}")
        self.assertFalse(generic, f"Children repeating their parent guide: {generic}")

    def test_all_hubs_and_parent_topics_have_complete_guidance(self):
        for sp in L.SPECIES_SLUG:
            self.assertTrue(G.guide_for(sp, None), sp)
            for category in L.CATEGORY_ORDER:
                self.assertTrue(G.guide_for(sp, category), (sp, category))
        data = G.load_content()
        self.assertEqual(data['version'], 2)
        self.assertGreaterEqual(len(data["profiles"]), 100)
        for key, guide in data["profiles"].items():
            self.assertEqual(len(guide["criteria"]), 3, key)
            self.assertGreaterEqual(len(guide["questions"]), 3, key)
            self.assertLessEqual(len(guide["questions"]), 5, key)
            self.assertTrue(guide["lead"].strip(), key)
            self.assertLessEqual(len(guide["lead"]), 320, key)
            self.assertGreaterEqual(len(guide["sections"]), 2, key)

    def test_species_and_adjacent_intents_do_not_receive_the_same_advice(self):
        self.assertNotEqual(G.guide_for("pes", "krmivo")["profile_id"],
                            G.guide_for("hlodavci", "krmivo")["profile_id"])
        rodent = json.dumps(G.guide_for("hlodavci", "krmivo"), ensure_ascii=False)
        self.assertIn("seno", rodent.lower())
        self.assertNotIn("štěň", rodent.lower())
        for left, right in [
            (("kocka", "misky", "fontany"), ("kocka", "misky", "filtry-do-fontan")),
            (("kocka", "stelivo", "bentonitove"), ("kocka", "stelivo", "silikagelove")),
            (("kocka", "pece", "toalety"), ("kocka", "pece", "automaticke-toalety")),
            (("pes", "cestovani", "prepravky"), ("pes", "cestovani", "tasky")),
            (("ryby", "akvaria", "filtry"), ("ryby", "akvaria", "filtracni-naplne")),
            (("teraristika", "akvaria", "topeni"), ("teraristika", "akvaria", "termostaty-a-mereni")),
        ]:
            self.assertNotEqual(G.guide_for(*left)["criteria"], G.guide_for(*right)["criteria"])

    def test_unknown_children_do_not_publish_generic_parent_filler(self):
        self.assertEqual(G.guide_for("pes", "granule", "vymyslena-stranka"), {})
        self.assertEqual(G.render_guide("Cokoliv", "pes", "granule", "vymyslena-stranka"), "")
        self.assertEqual(G.guide_for("neznamy-druh", None), {})

    def test_tank_shelters_and_feeders_do_not_inherit_pet_bed_or_bowl_copy(self):
        for sp, category, expected in (("ryby", "pelisky", "akvári"),
                                       ("ryby", "misky", "akvári"),
                                       ("teraristika", "pelisky", "terári")):
            guide = G.guide_for(sp, category)
            self.assertNotEqual(guide["profile_id"], G.guide_for("pes", category)["profile_id"])
            text = json.dumps({k: guide[k] for k in ("intro", "criteria", "questions")}, ensure_ascii=False).lower()
            self.assertIn(expected, text)
            for misplaced in ("pelíšek", "potah", "praní", "fontán", "čerpadlo"):
                self.assertNotIn(misplaced, text, (sp, category, misplaced))
        feeder = G.guide_for("ryby", "misky")
        self.assertIn("uchycen", feeder["criteria"][0]["label"].lower())
        self.assertIn("krmiva", feeder["criteria"][1]["label"].lower())
        self.assertIn("zkušební", feeder["criteria"][2]["check"].lower())

    def test_internal_links_only_target_the_published_registry(self):
        path = "/poradna/jak-zmerit-psa-na-postroj/"
        value = G.render_guide("Postroje", "pes", "venceni", "postroje", published_paths={path})
        internal = {a["href"] for tag, a in Elements(value).tags
                    if tag == "a" and a.get("href", "").startswith("/")}
        self.assertEqual(internal, {path})
        unpublished = G.render_guide("Postroje", "pes", "venceni", "postroje", published_paths=set())
        self.assertNotIn(f'href="{path}"', unpublished)
        self.assertNotIn(f'href="{path}"', G.render_guide("Postroje", "pes", "venceni", "postroje"))

    def test_related_links_use_registered_public_routes(self):
        routes = {f'/{slug}/' for slug in L.SPECIES_SLUG.values()}
        routes.update(f'/{slug}/{category}/' for slug in L.SPECIES_SLUG.values() for category in L.CATEGORY_ORDER)
        routes.update(f'/{L.SPECIES_SLUG[sp]}/{child["parent"]}/{child["slug"]}/'
                      for sp in L.SPECIES_SLUG for child in L.selections(sp))
        routes.update({'/kategorie/', '/pruvodce/', '/kalkulacka-krmeni/', '/seznam/', '/porovnat/', '/obchody/'})
        for collection, route in (('guides', 'poradna'), ('checklists', 'vybava'), ('breeds', 'plemena')):
            routes.add(f'/{route}/')
            routes.update(f'/{route}/{item["slug"]}/' for item in load_editorial()[collection])
        for key, guide in G.load_content()['profiles'].items():
            for link in guide.get('links', []):
                self.assertIn(link['path'], routes, (key, link['path']))

    def test_semantic_guidance_escapes_text_and_omits_ineligible_faq_schema(self):
        value = G.render_guide('<img src=x onerror="bad">', "kocka", "pece", "automaticke-toalety")
        tags = Elements(value).tags
        self.assertFalse(any(tag == "img" for tag, _ in tags))
        self.assertIn("&lt;img", value)
        self.assertEqual(sum(a.get("class") == "category-criterion" for _, a in tags), 3)
        self.assertGreaterEqual(sum(a.get("class") == "category-question" for _, a in tags), 3)
        self.assertGreaterEqual(sum(a.get("class") == "category-editorial-section" for _, a in tags), 2)
        self.assertEqual(sum(a.get("id") == "jak-vybrat" for _, a in tags), 1)
        self.assertNotIn("FAQPage", value)
        self.assertNotIn('application/ld+json', value)

    def test_returned_profiles_cannot_mutate_the_shared_registry(self):
        guide = G.guide_for("pes", "venceni", "postroje")
        original = copy.deepcopy(guide)
        guide["criteria"][0]["check"] = "changed"
        guide["source_records"][0]["url"] = "https://invalid.example/"
        self.assertEqual(G.guide_for("pes", "venceni", "postroje"), original)

    def test_cat_topics_do_not_send_readers_to_a_dog_toy_article(self):
        dog_path = "/poradna/odolne-hracky-pro-psa/"
        for slug in (None, "micky", "plysove", "interaktivni"):
            value = G.render_guide("Hračky pro kočky", "kocka", "hracky", slug, {dog_path})
            self.assertNotIn(f'href="{dog_path}"', value)

    def test_authored_checklists_without_sources_do_not_claim_references(self):
        guide = G.guide_for("kone", "jezdectvi", "sedla")
        guide.update(sources=[], source_records=[])
        with patch.object(G, "guide_for", return_value=guide):
            value = G.render_guide("Sedla", "kone", "jezdectvi", "sedla")
        self.assertIn("Aktualizace obsahu", value)
        self.assertNotIn("Zdroje vysvětlují", value)
        self.assertIn("Obsah zkontrolován", value)

    def test_editorial_sections_and_table_remain_escaped_and_semantic(self):
        guide = G.guide_for("pes", "granule")
        attack = '<img src=x onerror="bad">'
        guide['sections'] = [{'heading': attack, 'paragraphs': [attack]}]
        guide['comparison'] = {'title': attack, 'columns': ['Typ', attack],
                               'rows': [['První', attack], ['Druhý', 'Běžný text']]}
        with patch.object(G, "guide_for", return_value=guide):
            value = G.render_guide("Granule", "pes", "granule")
        tags = Elements(value).tags
        self.assertFalse(any(tag == 'img' for tag, _ in tags))
        self.assertIn('&lt;img', value)
        self.assertEqual(sum(a.get('scope') == 'col' for _, a in tags), 2)
        self.assertEqual(sum(a.get('scope') == 'row' for _, a in tags), 2)
        self.assertEqual(sum(a.get('data-label') == attack for tag, a in tags if tag == 'td'), 2)

    def test_incomplete_editorial_content_fails_before_publication(self):
        data = G.load_content()
        for field in ('lead', 'sections', 'questions', 'comparison'):
            value = copy.deepcopy(data)
            guide = next(iter(value['profiles'].values()))
            if field == 'lead':
                guide['lead'] = 'x' * 321
            elif field == 'sections':
                guide['sections'] = [{'heading': 'Téma', 'paragraphs': []}]
            elif field == 'questions':
                guide['questions'] = guide['questions'][:2]
            else:
                guide['comparison'] = {'title': 'Srovnání', 'columns': ['Typ', 'Výběr'],
                                       'rows': [['Chybí buňka'], ['Druhý', 'V pořádku']]}
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / 'content.json'
                path.write_text(json.dumps(value), encoding='utf-8')
                with self.assertRaises(ValueError, msg=field):
                    G.load_content(path)

    def test_unsafe_source_or_internal_link_fails_before_publication(self):
        data = G.load_content()
        for change in ("source", "link", "source_ref"):
            value = copy.deepcopy(data)
            first = next(iter(value["profiles"].values()))
            if change == "source":
                value["sources"]["labels"]["url"] = "javascript:alert(1)"
            elif change == "link":
                first["links"] = [{"path": "//outside.example/", "label": "Bad"}]
            else:
                first["sources"] = ["missing-source"]
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "content.json"
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(ValueError, msg=change):
                    G.load_content(path)


if __name__ == "__main__":
    unittest.main()
