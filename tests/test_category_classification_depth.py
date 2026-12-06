"""Regressions for smaller animal categories and food ingredient ambiguity."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import taxonomy as T  # noqa: E402


class IngredientEvidence(unittest.TestCase):
    def test_food_ingredient_never_establishes_animal_target(self):
        for title in (
            "Konzerva krůtí maso 400 g", "Konzerva kachní s rýží 400 g",
            "Konzerva kozí maso 400 g", "Konzerva králík 400 g",
            "Granule koňské 12 kg", "Koňské maso sušené 100 g",
            "Mražené krmivo kuřata 1 kg", "Pamlsky ovčí 100 g",
        ):
            with self.subTest(title=title):
                self.assertIsNone(T.classify("Krmivo", title)["species"])
                self.assertEqual(T.intended_species(title), ())

    def test_recipe_leaf_keeps_documented_parent_species(self):
        for leaf in ("Krůtí receptury", "Kachní", "Kozí", "Králičí", "Koňské", "Koňské maso", "Drůbeží konzervy"):
            with self.subTest(leaf=leaf):
                self.assertEqual(T.classify(f"Kočky | Konzervy | {leaf}", "Adult 85 g")["species"], "kocka")

    def test_explicit_target_wins_even_with_another_species_ingredient(self):
        cases = (
            ("Kočky | Krmivo", "Krmivo pro králíky", "hlodavci"),
            ("Psi | Krmivo", "Krmivo pro koně s vitamíny", "kone"),
            ("Psi | Krmivo", "Krmivo pro krůty 10 kg", "farma"),
            ("Akvaristika | Krmivo", "Konzerva pro kočky krůtí maso", "kocka"),
            ("Krmivo", "Koňské maso pro psy", "pes"),
            ("Krmivo", "Krmivo pro akvarijní ryby", "ryby"),
        )
        for path, title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(T.classify(path, title)["species"], expected)

    def test_clear_livestock_category_remains_valid(self):
        for path in ("Drůbež | Krmivo", "Hospodářská zvířata | Krmivo", "Krůty | Krmivo", "Kozy | Krmivo"):
            with self.subTest(path=path):
                self.assertEqual(T.classify(path, "Krmná směs 10 kg")["species"], "farma")
        self.assertEqual(T.classify("Králíci | Krmivo", "Granule 1 kg")["species"], "hlodavci")
        self.assertEqual(T.classify("Koně | Krmivo", "Granule 10 kg")["species"], "kone")

    def test_prey_leaf_does_not_override_parent_animal(self):
        cases = (
            ("Kočky | Konzervy | Králík", "kocka"),
            ("Psi | Krmivo | Kachny", "pes"),
            ("Teraristika | Mražené krmivo | Myši", "teraristika"),
            ("Teraristika | Mražené krmivo | Kuřata", "teraristika"),
            ("Psi | Krmivo | Pro králíky", "hlodavci"),
        )
        for path, species in cases:
            with self.subTest(path=path):
                self.assertEqual(T.classify(path, "Výrobek Basic")["species"], species)
        self.assertIsNone(T.classify("Hračky", "Hračka kachna")["species"])


class SpecificEquipment(unittest.TestCase):
    def test_equipment_cannot_become_food_from_misleading_words_or_branch(self):
        cases = (
            ("Psi | Pamlsky", "Pamlskovník na výcvik", "vycvik"),
            ("Hlodavci | Krmivo", "Jesličky na seno pro králíky", "misky"),
            ("Hlodavci | Krmivo", "Seník pro morčata", "misky"),
            ("Psi | Pamlsky", "Lízací podložka pro psy", "misky"),
            ("Psi | Pamlsky", "Čmuchací kobereček pro psy", "hracky"),
            ("Psi | Potřeby", "Náhubek pro psy", "venceni"),
            ("Psi | Klece", "Transportní klec pro psa", "cestovani"),
            ("Kočky | Klece", "Klec přepravní pro kočku", "cestovani"),
            ("Psi | Potřeby", "Kočárek pro psy", "cestovani"),
        )
        for path, title, expected in cases:
            with self.subTest(title=title):
                result = T.classify(path, title, "Kompletní krmivo")
                self.assertEqual(result["category"], expected)
                self.assertIsNone(result["food_type"])

    def test_bird_and_small_mammal_equipment(self):
        cases = (
            ("Ptáci | Vybavení", "Bidýlko pro papoušky", "klece"),
            ("Ptáci | Vybavení", "Koupelna pro papoušky", "klece"),
            ("Ptáci | Vybavení", "Houpačka pro andulky", "hracky"),
            ("Ptáci | Vybavení", "Sépiová kost 12 cm", "doplnky"),
            ("Hlodavci | Vybavení", "Domky pro hlodavce", "pelisky"),
            ("Hlodavci | Vybavení", "Pítko pro králíky", "misky"),
        )
        for path, title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(T.classify(path, title)["category"], expected)

    def test_terrarium_technology_needs_documented_species(self):
        for title in (
            "Topná podložka 16 W", "Žárovka Infrared 100 W", "Mlhovač",
            "Termostat", "Vlhkoměr", "Topný kámen 10 W", "Teploměr",
        ):
            with self.subTest(title=title):
                self.assertEqual(T.classify("Teraristika | Technika", title)["category"], "akvaria")
                self.assertIsNone(T.classify("Technika", title)["category"])

    def test_aquarium_maintenance_is_not_cat_furniture(self):
        for title in ("Škrabka na sklo akvária", "Odkalovač akvária", "Čisticí magnet akvária"):
            with self.subTest(title=title):
                self.assertEqual(T.classify("Akvaristika | Údržba", title)["category"], "pece")
        self.assertEqual(T.classify("Kočky | Potřeby", "Škrabadlo pro kočky")["category"], "pelisky")

    def test_horse_protection_and_chick_brooder_do_not_disappear(self):
        self.assertEqual(T.classify("Koně | Ochrana nohou", "Transportní kamaše pro koně")["category"], "jezdectvi")
        self.assertEqual(T.classify("Jezdec | Kalhoty", "Dámské rajtky")["category"], "jezdectvi")
        self.assertEqual(T.classify("Drůbež | Chov", "Topná deska pro kuřata")["category"], "lihne")

    def test_hay_and_complete_feeds_remain_food(self):
        self.assertEqual(T.classify("Hlodavci | Krmivo", "Luční seno pro králíky")["category"], "krmivo")
        result = T.classify("Drůbež | Krmivo", "Kompletní krmivo pro nosnice")
        self.assertEqual((result["species"], result["category"], result["food_type"]), ("farma", "krmivo", "kompletni"))

    def test_litter_accessories_are_not_consumable_litter(self):
        for title in ("Lopatka na stelivo", "Předložka před kočičí toaletu", "Podložka pod toaletu"):
            with self.subTest(title=title):
                self.assertEqual(T.classify("Kočky | Stelivo", title)["category"], "pece")
        self.assertEqual(T.classify("Kočky | Misky", "Náhradní filtr do fontány")["category"], "misky")
        self.assertEqual(T.classify("Psi | Potřeby", "Cestovní miska")["category"], "misky")


if __name__ == "__main__":
    unittest.main()
