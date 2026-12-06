"""Content rules must distinguish a product from its accessories or food."""
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULES = json.loads((ROOT / "data/categories/pets.json").read_text(encoding="utf-8"))["selections"]


def rule(species, parent, slug):
    return next(row for row in RULES
                if species in row["species"] and row["parent"] == parent and row["slug"] == slug)


def matches(row, title, **fields):
    """Test the declared regex and field contract without the production loader."""
    return (
        all(fields.get(key) == value for key, value in row.get("fields", {}).items())
        and (not row.get("pattern") or bool(re.search(row["pattern"], title, re.I)))
        and (not row.get("exclude") or not re.search(row["exclude"], title, re.I))
    )


class PetCategoryRules(unittest.TestCase):
    def test_pamlskovnik_is_equipment_and_never_a_food_selection(self):
        bag = rule("pes", "vycvik", "pamlskovniky")
        self.assertTrue(matches(bag, "Trixie pamlskovník na opasek"))
        self.assertFalse(matches(bag, "Sušené pamlsky pro psy 100 g"))
        for row in RULES:
            if row["parent"] not in {"pamlsky", "mokre-krmivo"}:
                continue
            for title in (
                "Pamlskovník na žvýkací tyčinky",
                "Pamlskovník na sušené vepřové uši",
                "Pamlskovník na pamlskové pasty",
                "Pamlskovník na paštiky",
            ):
                with self.subTest(slug=row["slug"], title=title):
                    self.assertFalse(matches(row, title))

    def test_carrier_is_not_replacement_door_or_cover(self):
        carrier = rule("kocka", "cestovani", "prepravky")
        for title in (
            "Přepravka pro kočky Trixie Capri",
            "Transportní box pro kočky",
            "Přepravní klec pro kočky",
        ):
            with self.subTest(title=title):
                self.assertTrue(matches(carrier, title))
        for title in (
            "Náhradní dvířka do přepravky",
            "Potah na přepravku",
            "Rošt do přepravky",
            "Přepravní taška pro kočky",
        ):
            with self.subTest(title=title):
                self.assertFalse(matches(carrier, title))

    def test_light_collar_does_not_include_antiparasitic_or_training_products(self):
        collar = rule("pes", "venceni", "svitici-obojky")
        for title in ("Svíticí obojek pro psy USB", "LED obojek pro psy", "Svítící obojek 35 cm"):
            self.assertTrue(matches(collar, title), title)
        for title in (
            "LED přívěsek na obojek",
            "Antiparazitní obojek pro psy LED",
            "Svítící repelentní obojek",
            "LED elektronický výcvikový obojek",
            "Svítící obojek proti klíšťatům",
            "Náhradní kabel pro LED obojek",
        ):
            self.assertFalse(matches(collar, title), title)

    def test_actual_toilets_do_not_include_accessories(self):
        toilet = rule("kocka", "pece", "toalety")
        self.assertTrue(matches(toilet, "Krytá toaleta pro kočky s filtrem"))
        self.assertTrue(matches(toilet, "Toaleta pro kočky Nestor"))
        for title in (
            "Náhradní dvířka pro toaletu",
            "Lopatka na kočičí toalety",
            "Předložka před kočičí toaletu",
            "Filtr do kočičí toalety",
            "Sáčky do kočičí toalety",
            "Čistič kočičích toalet",
        ):
            self.assertFalse(matches(toilet, title), title)
        covered = rule("kocka", "pece", "kryte-toalety")
        self.assertTrue(matches(covered, "Krytá toaleta pro kočky s filtrem"))
        self.assertFalse(matches(covered, "Nekrytá toaleta pro kočky"))
        automatic = rule("kocka", "pece", "automaticke-toalety")
        self.assertTrue(matches(automatic, "Samočisticí toaleta pro kočky"))
        self.assertFalse(matches(automatic, "Náhradní filtr pro automatickou toaletu"))

    def test_filters_do_not_match_a_fountain_bundle(self):
        filters = rule("kocka", "misky", "filtry-do-fontan")
        for title in ("Náhradní filtr pro fontánu", "Filtry do fontány 3 ks"):
            self.assertTrue(matches(filters, title), title)
        for title in ("Fontána s filtrem 2 l", "Fontána včetně náhradních filtrů", "Filtr do akvária"):
            self.assertFalse(matches(filters, title), title)

    def test_litter_claims_need_the_explicit_material_or_type(self):
        clumping = rule("kocka", "stelivo", "hrudkujici")
        self.assertTrue(matches(clumping, "Hrudkující stelivo pro kočky 10 l"))
        self.assertFalse(matches(clumping, "Nehrudkující stelivo pro kočky 10 l"))
        plant = rule("kocka", "stelivo", "rostlinne")
        self.assertTrue(matches(plant, "Tofu stelivo pro kočky 6 l"))
        self.assertFalse(matches(plant, "Stelivo pro kočky Basic 6 l"))
        silica = rule("kocka", "stelivo", "silikagelove")
        self.assertTrue(matches(silica, "Silikagelové stelivo pro kočky 5 l"))
        self.assertFalse(matches(silica, "Silikonová podložka pro kočky"))

    def test_life_stage_does_not_come_from_a_brand_or_unspecified_title(self):
        adult = rule("kocka", "granule", "pro-dospele-kocky")
        senior = rule("kocka", "granule", "pro-seniory")
        self.assertTrue(matches(adult, "Granule pro kočky", life_stage="dospely"))
        self.assertFalse(matches(adult, "Granule pro kočky"))
        self.assertFalse(matches(adult, "Granule pro kočky", life_stage="mlady"))
        self.assertTrue(matches(senior, "Granule pro kočky", life_stage="senior"))
        self.assertFalse(matches(senior, "Granule pro kočky", life_stage="dospely"))
        neutered = rule("kocka", "granule", "pro-kastrovane-kocky")
        self.assertTrue(matches(neutered, "Granule Sterilised pro kočky"))
        self.assertTrue(matches(neutered, "Granule pro kastrované kočky"))
        self.assertFalse(matches(neutered, "Granule pro nekastrované kočky"))

    def test_toys_and_clothing_do_not_use_the_same_object_word_as_food(self):
        boots = rule("pes", "obleceni", "boticky")
        self.assertTrue(matches(boots, "Ochranné botičky pro psy"))
        self.assertFalse(matches(boots, "Žvýkací botičky z buvolí kůže"))
        mouse = rule("kocka", "hracky", "mysky")
        self.assertTrue(matches(mouse, "Plyšová myška pro kočky"))
        self.assertFalse(matches(mouse, "Mražené krmné myši"))
        pad = rule("pes", "pece", "podlozky-pro-stenata")
        self.assertTrue(matches(pad, "Hygienické podložky pro štěňata 30 ks"))
        self.assertFalse(matches(pad, "Lízací podložka pro štěňata"))
        self.assertFalse(matches(pad, "Chladicí podložka pro štěňata"))


if __name__ == "__main__":
    unittest.main()
