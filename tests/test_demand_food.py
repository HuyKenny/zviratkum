"""Food intent boundaries: canonical brands, explicit declarations and real species."""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import category_content as G
from zv import listings as L
from zv import taxonomy as T

DOCUMENT = json.loads((APP / "data/categories/demand-food.json").read_text(encoding="utf-8"))
RULES = {(sp, row["parent"], row["slug"]): row
         for row in DOCUMENT["selections"] for sp in row["species"]}


def product(title, brand="", *, species="pes", category="granule", slug="test", **extra):
    return dict(title=title, brand=brand, species=species, category=category, slug=slug,
                fresh=True, category_titles=[], offers=[{"eligible": True}], **extra)


def matches(key, title, brand="", **extra):
    return L.matches_selection(product(title, brand, **extra), RULES[key])


class DemandFood(unittest.TestCase):
    def test_registered_paths_have_reviewed_demand_and_specific_content(self):
        self.assertEqual(len(RULES), len(DOCUMENT["selections"]))
        self.assertGreaterEqual(len(RULES), 75)
        self.assertEqual({sp for sp, _, _ in RULES}, set(L.SPECIES_SLUG))
        for (sp, parent, slug), row in RULES.items():
            self.assertEqual(sum(r["parent"] == parent and r["slug"] == slug for r in L.selections(sp)), 1)
            demand = row["demand"]
            self.assertEqual(demand["source"], "ahrefs")
            self.assertGreater(demand["volume"], 0)
            self.assertTrue(demand["keyword"].strip())
            date.fromisoformat(demand["checked"])
            guide = G.guide_for(sp, parent, slug)
            self.assertEqual(len(guide["criteria"]), 3)
            self.assertGreaterEqual(len(guide["questions"]), 3)
            self.assertLessEqual(len(guide["questions"]), 5)
            self.assertGreaterEqual(len(guide["sections"]), 2)
            self.assertNotEqual(guide["profile_id"], G.guide_for(sp, parent)["profile_id"])

    def test_brand_and_line_pages_keep_their_own_editorial_guidance(self):
        branded = [G.guide_for(*key) for key, row in RULES.items() if row.get('brands')]
        self.assertGreater(len(branded), 40)
        self.assertEqual(len({guide['profile_id'] for guide in branded}), len(branded))
        self.assertEqual(len({guide['intro'] for guide in branded}), len(branded))

    def test_brand_rules_use_canonical_identity_and_normalized_spelling(self):
        for slug, brand, title in [
            ("hills", "Hill’s", "Science Plan Adult granule 3 kg"),
            ("royal-canin", "RoyalCanin", "Adult granule pro psy 8 kg"),
            ("ruf-ruf", "RufRuf", "Adult granule pro psy 10 kg"),
            ("sam-s-field", "Sam’s Field", "Adult granule pro psy 12 kg"),
            ("brit", "Brit Care", "Care Adult granule pro psy 12 kg"),
        ]:
            with self.subTest(slug=slug):
                key = ("pes", "granule", slug)
                self.assertTrue(matches(key, title, brand))
                self.assertFalse(matches(key, f"{brand} {title}", "Jiná značka"))
                self.assertFalse(matches(key, f"{brand} {title}"))
        self.assertFalse(matches(("pes", "granule", "brit"), "Granule Britax Adult", "Britax"))

    def test_product_lines_are_not_inferred_from_the_parent_brand(self):
        for key, good, bad, brand in [
            (("pes", "granule", "brit-care"), "Brit Care Adult granule", "Brit Premium Adult granule", "Brit"),
            (("kocka", "granule", "purina-one"), "Purina One Adult granule", "Purina Friskies Adult granule", "Purina"),
            (("pes", "granule", "purina-pro-plan"), "Purina ProPlan Adult granule", "Purina One Adult granule", "Purina"),
            (("pes", "granule", "n-d"), "Farmina N&D granule", "Farmina Vet Life granule", "Farmina"),
        ]:
            with self.subTest(key=key):
                self.assertTrue(matches(key, good, brand))
                self.assertFalse(matches(key, bad, brand))

    def test_puppy_line_requires_both_evidence_parts_in_one_name(self):
        key = ("pes", "granule", "brit-care-puppy")
        self.assertTrue(matches(key, "Brit Care Puppy Lamb 3 kg", "Brit"))
        self.assertTrue(matches(key, "Care Junior granule 3 kg", "Brit Care"))
        self.assertFalse(matches(key, "Brit Care Adult granule 3 kg", "Brit"))
        self.assertFalse(matches(key, "Brit Premium Puppy granule 3 kg", "Brit"))
        p = product("Brit Adult granule", "Brit")
        p["category_titles"] = ["Brit Care Adult 3 kg", "Brit Premium Puppy 3 kg"]
        self.assertFalse(L.matches_selection(p, RULES[key]))
        p["category_titles"] = ["Royal Canin Care Puppy 3 kg"]
        self.assertFalse(L.matches_selection(p, RULES[key]))
        p["category_titles"] = ["Brit Care Puppy 3 kg"]
        self.assertTrue(L.matches_selection(p, RULES[key]))

    def test_wet_brand_intents_keep_the_declared_format(self):
        for key, good, bad, brand in [
            (("kocka", "mokre-krmivo", "whiskas-kapsicky"), "Whiskas kapsičky 12x85 g", "Whiskas konzerva 400 g", "Whiskas"),
            (("kocka", "mokre-krmivo", "felix-kapsicky"), "Purina Felix kapsičky 4x85 g", "Purina One kapsičky 4x85 g", "Purina"),
            (("kocka", "mokre-krmivo", "gourmet-kapsicky"), "Purina Gourmet kapsičky 4x85 g", "Purina Gourmet konzervy 4x85 g", "Purina"),
            (("pes", "mokre-krmivo", "brit-konzervy"), "Brit konzerva Beef 400 g", "Brit kapsička Beef 100 g", "Brit"),
        ]:
            with self.subTest(key=key):
                self.assertTrue(matches(key, good, brand))
                self.assertFalse(matches(key, bad, brand))
                self.assertFalse(matches(key, good, "Jiná značka"))

    def test_grain_free_is_an_explicit_declaration_not_an_ingredient_guess(self):
        key = ("pes", "granule", "bez-obilovin")
        for title in ("Granule pro psy bez obilovin", "Granule Grain-Free Salmon", "Bezobilninové granule pro psy"):
            self.assertTrue(matches(key, title), title)
        for title in ("Bezlepkové granule pro psy", "Granule bez rýže", "Granule kuře a brambory", "Granule nejsou grain free"):
            self.assertFalse(matches(key, title), title)
        p = product("Granule Adult Chicken")
        p["description"] = "Krmivo bez obilovin, grain free"
        self.assertFalse(L.matches_selection(p, RULES[key]))

    def test_technology_texture_and_hypoallergenic_are_not_incidental_adjectives(self):
        cases = [
            ("lisovane-za-studena", "Granule lisované za studena pro psy",
             ["Granule s olejem lisovaným za studena", "Granule s cold pressed salmon oil", "Granule bez popisu technologie"]),
            ("mekke", "Poloměkké granule pro psy Adult",
             ["Granule pro psy pro měkkou srst", "Granule Adult for soft coat", "Granule nejsou měkké"]),
            ("hypoalergenni", "Hypoalergenní granule pro psy",
             ["Granule Sensitive Adult", "Granule pro psy, nejsou hypoalergenní", "Granule not hypoallergenic"]),
        ]
        for slug, positive, negatives in cases:
            key = ("pes", "granule", slug)
            self.assertTrue(matches(key, positive), slug)
            for negative in negatives:
                self.assertFalse(matches(key, negative), (slug, negative))

    def test_recipe_and_neutered_intents_require_their_own_declaration(self):
        self.assertTrue(matches(("pes", "granule", "jehneci"), "Granule Lamb and Rice 12 kg"))
        self.assertFalse(matches(("pes", "granule", "jehneci"), "Granule bez jehněčího masa"))
        self.assertTrue(matches(("pes", "granule", "pro-kastrovane-psy"), "Granule Sterilised pro psy"))
        self.assertFalse(matches(("pes", "granule", "pro-kastrovane-psy"), "Granule Light pro psy"))
        self.assertFalse(matches(("pes", "granule", "pro-kastrovane-psy"), "Granule pro nekastrované psy"))

    def test_small_species_are_distinguished_by_explicit_name(self):
        cases = [
            ("hlodavci", "pro-potkany", "Krmivo pro potkany", "Krmivo pro křečky"),
            ("hlodavci", "pro-zakrsle-kraliky", "Krmivo pro zakrslé králíky", "Krmivo pro králíky"),
            ("hlodavci", "pro-fretky", "Ferret food pro fretky", "Krmivo pro morčata"),
            ("hlodavci", "pro-cincily", "Chinchilla krmivo pro činčily", "Krmivo pro morčata"),
            ("hlodavci", "pro-osmaky", "Degu krmivo pro osmáky", "Krmivo pro činčily"),
            ("hlodavci", "pro-piskomily", "Gerbil krmivo pro pískomily", "Krmivo pro křečky"),
            ("ptaci", "pro-papousky", "Krmivo pro papoušky", "Krmivo pro venkovní ptactvo"),
            ("ptaci", "pro-korely", "Krmivo pro korely", "Krmivo pro kanárky"),
            ("ptaci", "pro-kanarky", "Krmivo pro kanárky", "Krmivo pro korely"),
            ("farma", "pro-slepice", "Směs pro nosnice", "Směs pro křepelky"),
            ("farma", "pro-krepelky", "Krmná směs pro křepelky", "Směs pro nosnice"),
            ("ryby", "pro-jezirkove-ryby", "Krmivo pro jezírkové ryby", "Krmivo pro akvarijní ryby"),
            ("ryby", "pro-krevetky", "Krmivo pro krevetky", "Granule pro psy s krevetami"),
            ("teraristika", "pro-vodni-zelvy", "Krmivo pro vodní želvy", "Krmivo pro suchozemské želvy"),
            ("teraristika", "pro-suchozemske-zelvy", "Krmivo pro suchozemské želvy", "Krmivo pro vodní želvy"),
            ("kone", "seno", "Luční seno pro koně 15 kg", "Síť na seno pro koně"),
        ]
        for sp, slug, good, bad in cases:
            key = (sp, "krmivo", slug)
            with self.subTest(key=key):
                self.assertTrue(matches(key, good))
                self.assertFalse(matches(key, bad))

    def test_food_parent_does_not_turn_other_species_ingredients_into_subtypes(self):
        rows = [product(f"Krmivo pro krevetky {i}", species="ryby", category="krmivo", slug=f"shrimp-{i}") for i in range(6)]
        rows += [product(f"Krmivo pro jezírkové ryby {i}", species="ryby", category="krmivo", slug=f"pond-{i}") for i in range(6)]
        rows += [product(f"Granule pro psy s krevetami {i}", species="pes", slug=f"dog-{i}") for i in range(6)]
        lists = L.primary_lists(rows)
        children = L.child_lists("ryby", lists)
        shrimp = next(row for row in children if row["slug"] == "pro-krevetky")
        self.assertEqual({p["slug"] for p in shrimp["items"]}, {f"shrimp-{i}" for i in range(6)})
        self.assertEqual(set(T.intended_species("Granule pro psy s krevetami")), {"pes"})

    def test_shrimp_ingredient_in_fish_food_is_not_shrimp_intended_use(self):
        key = ("ryby", "krmivo", "pro-krevetky")
        for title in ("Krmivo pro akvarijní krevetky", "Food for shrimp", "Feed for dwarf shrimp"):
            self.assertTrue(matches(key, title), title)
        for title in ("Krmivo krevetové pro ryby", "Shrimp pellets for aquarium fish", "Tropical Shrimp Food for fish"):
            self.assertFalse(matches(key, title), title)

    def test_drug_or_bait_labels_are_not_food_intents(self):
        self.assertFalse(matches(("pes", "granule", "brit"), "Brit veterinární léčivý přípravek", "Brit"))
        self.assertFalse(matches(("hlodavci", "krmivo", "pro-potkany"), "Nástraha proti potkanům"))

    def test_unrelated_or_unpublished_navigation_is_not_emitted(self):
        value = G.render_guide("Krmivo pro korely", "ptaci", "krmivo", "pro-korely", published_paths=set())
        self.assertNotIn('href="/ptaci/', value)
        self.assertNotIn('href="/psi/', value)
        self.assertNotIn("FAQPage", value)


if __name__ == "__main__":
    unittest.main()
