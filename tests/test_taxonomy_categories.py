"""Catalogue classification regressions for category navigation (no remote data)."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import taxonomy as T  # noqa: E402


class SpeciesEvidence(unittest.TestCase):
    def test_explicit_species_helper_reports_shared_use_in_stable_order(self):
        self.assertEqual(T.intended_species("Fontána pro psy a kočky"), ("pes", "kocka"))
        self.assertEqual(T.intended_species("Dvířka pro kočky i psy"), ("pes", "kocka"))
        self.assertEqual(T.intended_species("Vanička pro kočky s rybou"), ("kocka",))
        self.assertEqual(T.intended_species("Hračka pro psy s kočičí mátou"), ("pes",))
        for title in ("Granule s rybou", "Hračka s kočičí mátou", "Dog Fantasy Miska Gallery", "LitterRobot 4", None):
            with self.subTest(title=title):
                self.assertEqual(T.intended_species(title), ())

    def test_explicit_cat_use_wins_over_shared_or_inaccurate_shop_branch(self):
        cases = [
            ("Psi a kočky | Konzervy", "Sheba Vanička pro kočky 85 g"),
            ("Psi | Pelíšky a škrabadla", "Karlie Venkovní škrabadlo pro kočky"),
            ("Chovatelské potřeby | Psi a kočky", "Miska pro dospělé kočky"),
        ]
        for path, title in cases:
            with self.subTest(title=title):
                self.assertEqual(T.classify(path, title)["species"], "kocka")

    def test_deepest_species_segment_is_more_specific_than_ancestor(self):
        result = T.classify("Psi a kočky | Kočky | Misky", "Fontána ZEUS")
        self.assertEqual(result["species"], "kocka")
        self.assertEqual(T.classify("Psi | Potřeby pro kočky | Pelíšky", "Pelech Basic")["species"], "kocka")

    def test_shared_products_do_not_default_to_dogs(self):
        for title in ("Miska pro psy a kočky", "Dvířka pro kočky i psy", "Bowl for dogs and cats", "Dog & Cat bowl"):
            with self.subTest(title=title):
                self.assertIsNone(T.classify("Psi | Misky", title)["species"])
        self.assertIsNone(T.classify("Psi a kočky | Misky", "Miska Basic")["species"])

    def test_dog_fantasy_brand_is_not_species_evidence(self):
        self.assertEqual(T.classify("Kočky | Hračky", "Dog Fantasy Hračka myš")["species"], "kocka")
        self.assertEqual(T.classify("Psi a kočky", "Dog Fantasy Hračka pro kočky")["species"], "kocka")
        self.assertIsNone(T.classify("Chovatelské potřeby", "Dog Fantasy Hračka myš")["species"])
        self.assertIsNone(T.classify("Psi a kočky | Misky", "Dog Fantasy Miska Gallery")["species"])
        self.assertEqual(T.classify("Kočky | Dog Fantasy | Hračky", "Hračka Basic")["species"], "kocka")

    def test_recipe_ingredient_does_not_make_aquarium_product(self):
        self.assertIsNone(T.classify("Krmiva", "Granule s rybou 2 kg")["species"])
        self.assertEqual(T.classify("Krmiva", "Granule pro psy s rybou 2 kg")["species"], "pes")
        self.assertEqual(T.classify("Krmiva", "Krmivo pro akvarijní ryby 100 g")["species"], "ryby")
        self.assertEqual(T.classify("Akvaristika | Krmiva", "Vločky 100 g")["species"], "ryby")
        self.assertEqual(T.classify("Psi | Krmivo | Rybí receptury", "Adult 2 kg")["species"], "pes")
        self.assertEqual(T.classify("Kočky | Konzervy | Ryby a tuňák", "Adult 85 g")["species"], "kocka")
        self.assertEqual(T.classify("Ryby | Krmiva", "Vločky 100 g")["species"], "ryby")

    def test_unknown_model_names_stay_unknown(self):
        for title in ("LitterRobot 4", "SureFlap Connect", "Pethey GPS"):
            with self.subTest(title=title):
                self.assertIsNone(T.classify("Chovatelské potřeby", title)["species"])
        self.assertIsNone(T.classify("", "Basic", "Krmivo pro psy a kočky")["species"])


class EquipmentCategories(unittest.TestCase):
    def test_new_equipment_has_specific_categories(self):
        cases = [
            ("MAX WORLD Zateplený obleček pro psy", "obleceni"),
            ("Zoofari Pláštěnka pro psy", "obleceni"),
            ("Přepravka pro psa 60 cm", "cestovani"),
            ("Bezpečnostní pás pro psy do auta", "cestovani"),
            ("Transportní taška pro kočku", "cestovani"),
            ("Dřevěná bouda pro psa", "boudy-kotce"),
            ("Kotec pro psy 3 m", "boudy-kotce"),
            ("Tunel pro dvířka SureFlap", "dvirka"),
            ("Bezpečnostní zábrana pro psy", "dvirka"),
            ("Klikr s tlačítkem", "vycvik"),
            ("Výcviková píšťalka pro psy", "vycvik"),
            ("Pethey GPS ohradník", "vycvik"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                result = T.classify("Chovatelské potřeby", title)
                self.assertEqual(result["category"], expected)
                self.assertIsNone(result["food_type"])

    def test_equipment_with_food_words_is_not_food(self):
        cases = [
            ("Hračka na pamlsky pro psy", "hracky"),
            ("Dávkovač granulí pro psy", "misky"),
            ("Klikr pro trénink s pamlsky", "vycvik"),
            ("Přepravka pro psy s miskou na krmivo", "cestovani"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                result = T.classify("Chovatelské potřeby", title, "Kompletní krmivo pro psy")
                self.assertEqual(result["category"], expected)
                self.assertIsNone(result["food_type"])

    def test_travel_word_and_training_collar_keep_existing_categories(self):
        cases = [
            ("Cestovní miska pro psy", "misky"),
            ("Cestovní pelíšek pro psy", "pelisky"),
            ("Elektronický výcvikový obojek pro psy", "venceni"),
            ("Hračka s pískátkem pro psy", "hracky"),
            ("Pamlsky pro výcvik psů", "pamlsky"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(T.classify("Psi | Potřeby", title)["category"], expected)

    def test_reliable_deepest_path_and_existing_title_first_override(self):
        self.assertEqual(T.classify("Psi | Cestování | Misky", "Skládací Basic")["category"], "misky")
        self.assertEqual(T.classify("Psi | Misky", "MAX WORLD Zateplený obleček", title_first=True)["category"], "obleceni")
        self.assertEqual(T.classify("Psi | Misky", "Postroj pro psy", title_first=True)["category"], "venceni")

    def test_food_categories_and_type_evidence_stay_unchanged(self):
        self.assertEqual(T.FOOD_CATS, {"granule", "mokre-krmivo", "krmivo", "pamlsky"})
        food = T.classify("Psi | Granule", "Granule Adult", "Kompletní krmivo pro psy")
        self.assertEqual((food["category"], food["food_type"]), ("granule", "kompletni"))
        self.assertTrue(T.classify("Psi | Granule", "Veterinary Diet Renal")["vet_diet"])

    def test_explicit_feed_pasta_is_not_granules_despite_shop_category(self):
        for title_first in (False, True):
            result = T.classify("Psi | Granule", "Akinu krmné těstoviny pro psy 8 kg", title_first=title_first)
            self.assertEqual((result["species"], result["category"]), ("pes", "krmivo"))
            self.assertIsNone(result["food_type"])


if __name__ == "__main__":
    unittest.main()
