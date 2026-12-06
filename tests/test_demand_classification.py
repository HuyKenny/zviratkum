"""Demand categories need the right parent even when a feed supplies a broad branch."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zv import taxonomy as T


class DemandClassification(unittest.TestCase):
    def test_explicit_equipment_identity_wins_over_wrong_feed_branch(self):
        cases = [
            ("Psi | Krmivo", "Schůdky pro psa", "pelisky"),
            ("Kočky | Hygiena", "Chladicí podložka pro kočky", "pelisky"),
            ("Psi | Granule", "Chladící podložka pro psy", "pelisky"),
            ("Psi | Hygiena", "Bazén pro psy", "hracky"),
            ("Psi | Hračky", "Psí známka s rytím", "venceni"),
            ("Psi | Pamlsky", "Zubní pasta pro psy", "pece"),
            ("Kočky | Hračky", "Stříhací strojek na srst pro kočky", "pece"),
            ("Psi | Klece", "Klec pro psa do auta", "cestovani"),
            ("Psi | Cestování", "Skládací miska pro psy", "misky"),
            ("Hlodavci | Klece", "Hamaka pro potkany", "pelisky"),
            ("Hlodavci | Klece", "Běhací kolo pro křečky", "hracky"),
            ("Hlodavci | Klece", "Kolečko pro křečka", "hracky"),
            ("Hlodavci | Klece", "Tunel pro morčata", "hracky"),
            ("Akvaristika | Údržba", "Vnější filtr do akvária", "akvaria"),
            ("Akvaristika | Technika", "Dekorační kořen do akvária", "pelisky"),
            ("Teraristika | Substráty", "Dekorace do terária", "pelisky"),
            ("Akvaristika | Krmivo", "Test vody pH", "pece"),
            ("Koně | Krmivo", "Síť na seno pro koně", "misky"),
            ("Koně | Krmivo", "Žlab pro koně", "misky"),
            ("Koně | Doplňky", "Maska proti mouchám pro koně", "jezdectvi"),
            ("Drůbež | Kurníky", "Automatická dvířka pro slepice", "dvirka"),
            ("Drůbež | Kurníky", "Nášlapné krmítko pro slepice", "misky"),
            ("Drůbež | Krmivo", "Snáškové hnízdo pro slepice", "klece"),
            ("Psi | Granule", "Zubní pasta pro psy a kočky", "pece"),
            ("Psi | Hygiena", "Chladicí podložka pro psy a kočky", "pelisky"),
            ("Akvaristika | Technika", "Čisticí kartáč na filtry", "pece"),
            ("Akvaristika | Technika", "Kartáč na čištění dekorací do akvária", "pece"),
        ]
        for path, title, expected in cases:
            with self.subTest(title=title):
                result = T.classify(path, title, "Kompletní krmivo")
                self.assertEqual(result["category"], expected)
                self.assertIsNone(result["food_type"])

    def test_adjacent_food_and_technical_products_keep_their_identity(self):
        cases = [
            ("Psi | Hračky", "Hračka zubní kartáček pro psy", "hracky"),
            ("Psi | Pamlsky", "Dentální pamlsky pro psy", "pamlsky"),
            ("Akvaristika | Technika", "Vzduchovací kámen", "akvaria"),
            ("Teraristika | Technika", "Topný kámen do terária", "akvaria"),
            ("Teraristika | Substráty", "Dekorační substrát", "akvaria"),
            ("Ptáci | Krmivo", "Minerální kámen pro papoušky", "krmivo"),
            ("Chovatelské potřeby", "Běžný teploměr", None),
            ("Teraristika | Krmivo", "Sušený kořen pampelišky pro želvy", "krmivo"),
            ("Akvaristika | Péče", "Přípravek podporující biologickou filtraci vody", "pece"),
            ("Drůbež | Klece", "Kurník pro slepice s automatickými dvířky", "klece"),
            ("Drůbež | Klece", "Kurník pro slepice s nášlapným krmítkem", "klece"),
            ("Hlodavci | Klece", "Pojezdové kolečko pro přepravní klec", "cestovani"),
        ]
        for path, title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(T.classify(path, title)["category"], expected)

    def test_explicit_small_species_targets_are_not_ingredients(self):
        for title, expected in [
            ("Krmivo pro vodní želvy", "teraristika"),
            ("Krmivo pro suchozemské želvy", "teraristika"),
            ("Krmivo pro zakrslé králíky", "hlodavci"),
            ("Krmivo pro pískomily", "hlodavci"),
            ("Krmivo pro krevetky", "ryby"),
            ("Krmivo pro křepelky", "farma"),
            ("Klec pro zebřičky", "ptaci"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(T.classify("Krmivo", title)["species"], expected)
        self.assertEqual(T.classify("Kočky | Konzervy", "Konzerva s krevetami")["species"], "kocka")
        self.assertIsNone(T.classify("Krmivo", "Mražené křepelky")["species"])

    def test_singular_animal_target_overrides_a_conflicting_feed_branch(self):
        for animal, expected in [("andulku", "ptaci"), ("korelu", "ptaci"), ("kanárka", "ptaci"),
                                 ("fretku", "hlodavci"), ("činčilu", "hlodavci"),
                                 ("potkana", "hlodavci"), ("osmáka", "hlodavci"), ("pískomila", "hlodavci"),
                                 ("želvu", "teraristika"), ("agamu", "teraristika")]:
            with self.subTest(animal=animal):
                self.assertEqual(T.classify("Psi | Krmivo", "Krmivo pro " + animal)["species"], expected)


if __name__ == "__main__":
    unittest.main()
