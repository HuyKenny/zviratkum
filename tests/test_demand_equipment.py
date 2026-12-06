"""Demand equipment selections require explicit type evidence, not inferred suitability."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from zv import listings as L
from zv.category_content import guide_for

DATA = json.loads((ROOT / "data/categories/demand-equipment.json").read_text(encoding="utf-8"))
RULES = {(row["species"][0], row["parent"], row["slug"]): row for row in DATA["selections"]}


def spec(species, parent, slug):
    return RULES[(species, parent, slug)]


def matches(key, title, aliases=()):
    return L.matches_selection({"title": title, "category_titles": list(aliases)}, RULES[key])


class EquipmentEvidence(unittest.TestCase):
    def assert_examples(self, key, positives, negatives):
        for title in positives:
            with self.subTest(key=key, title=title):
                self.assertTrue(matches(key, title))
        for title in negatives:
            with self.subTest(key=key, title=title):
                self.assertFalse(matches(key, title))

    def test_bed_type_requires_declared_size_and_does_not_match_a_cover(self):
        self.assert_examples(("pes", "pelisky", "xxl"),
                             ["Pelíšek pro psy XXL 120 cm"],
                             ["Pelíšek pro psy 120 cm", "Potah pelíšku pro psy XXL"])
        self.assert_examples(("pes", "pelisky", "ortopedicke"),
                             ["Ortopedický pelíšek pro psy", "Orthopedic dog bed matrace"],
                             ["Potah ortopedického pelíšku pro psy", "Pelech měkký pro psy"])
        self.assert_examples(("pes", "pelisky", "pratelne"),
                             ["Pratelný pelech pro psy", "Pelíšek s pratelným potahem"],
                             ["Pratelný potah pelíšku pro psy", "Nepratelný pelíšek pro psy"])

    def test_material_and_type_must_be_in_the_same_product_name(self):
        key = ("pes", "misky", "keramicke")
        self.assert_examples(key, ["Keramická miska pro psy"],
                             ["Keramická podložka pod misku pro psy", "Stojan pro keramické misky"])
        self.assertFalse(matches(key, "Model Classic", ["Miska Classic", "Keramický podstavec"]))
        self.assertTrue(matches(key, "Model Classic", ["Keramická miska Classic"]))

    def test_complete_doors_can_include_a_tunnel_but_a_tunnel_is_not_doors(self):
        for key in (("pes", "dvirka", "dvirka"), ("kocka", "dvirka", "dvirka")):
            self.assert_examples(key, ["Dvířka pro kočky s tunelem"],
                                 ["Prodlužovací tunel pro dvířka", "Náhradní dvířka pro přepravku"])
        self.assert_examples(("kocka", "dvirka", "na-cip"),
                             ["Dvířka na čip pro kočky s tunelem"],
                             ["Magnetická dvířka pro kočky", "Tunel pro čipová dvířka"])

    def test_home_and_car_cages_do_not_mix(self):
        self.assert_examples(("pes", "klece", "klece"),
                             ["Klec pro psy skládací"],
                             ["Přepravní klec pro psy do auta", "Potah klece pro psy"])
        self.assert_examples(("pes", "cestovani", "klece-do-auta"),
                             ["Klec pro psy do auta", "Automobilová klec pro psa"],
                             ["Klec pro psy do bytu", "Náhradní vana do klece pro psy do auta"])

    def test_cooling_and_pool_parts_do_not_replace_the_complete_item(self):
        self.assert_examples(("pes", "pelisky", "chladici-podlozky"),
                             ["Chladicí podložka pro psy", "Chladící podložka 60 cm"],
                             ["Podložka pro psy 60 cm", "Chladicí podložka pod notebook"])
        self.assert_examples(("pes", "hracky", "bazeny"),
                             ["Skládací bazén pro psy"],
                             ["Plachta na bazén pro psy", "Hračka do bazénu pro psa"])

    def test_collar_selection_excludes_antiparasitic_and_electronic_products(self):
        self.assert_examples(("kocka", "venceni", "obojky"),
                             ["Obojek pro kočky nylon", "Obojek pro kočky s rolničkou"],
                             ["Antiparazitní obojek pro kočky", "Foresto obojek pro kočky",
                              "Elektronický obojek pro kočky", "Obojek proti klíšťatům"])

    def test_dental_tools_are_not_chews_and_grooming_tools_are_not_parts(self):
        self.assert_examples(("pes", "pece", "zubni-pasty"),
                             ["Zubní pasta pro psy"],
                             ["Dentální pamlsky s pastou pro psy", "Weleda zubní pasta pro děti"])
        self.assert_examples(("pes", "pece", "zubni-kartacky"),
                             ["Zubní kartáček pro psy"],
                             ["Hračka zubní kartáček pro psy", "Náhradní hlavice zubního kartáčku"])
        self.assert_examples(("pes", "pece", "strihaci-strojky"),
                             ["Stříhací strojek pro psy"],
                             ["Hlavice pro stříhací strojek", "Olej pro stříhací strojek"])
        self.assert_examples(("pes", "pece", "nuzky-na-srst"),
                             ["Nůžky na srst pro psy", "Efilační nůžky pro psy"],
                             ["Nůžky na drápky pro psy"])

    def test_species_names_are_not_inferred_from_the_size_of_a_cage(self):
        self.assert_examples(("hlodavci", "klece", "pro-kraliky"),
                             ["Klec pro králíky 100 cm", "Klec Rabbit 100"],
                             ["Klec 100 cm", "Klec pro morčata 100 cm"])
        self.assert_examples(("ptaci", "klece", "pro-korely"),
                             ["Klec pro korely Piano"],
                             ["Klec pro papoušky Piano", "Klec pro andulky Piano"])
        self.assert_examples(("ptaci", "klece", "pro-zebricky"),
                             ["Klec pro zebřičky"],
                             ["Klec pro drobné ptáky"])

    def test_wheel_and_hammock_are_actual_animal_equipment(self):
        self.assert_examples(("hlodavci", "hracky", "kolotoce"),
                             ["Běhací kolo pro křečky", "Kolotoč pro hlodavce"],
                             ["Pojezdové kolečko ke kleci", "Náhradní držák kolotoče"])
        self.assert_examples(("hlodavci", "pelisky", "hamaky"),
                             ["Hamaka pro potkany", "Houpací síť pro fretky"],
                             ["Náhradní karabina pro hamaku"])

    def test_filter_types_exclude_media_and_spares(self):
        for slug, adjective in (("vnejsi-filtry", "Vnější"), ("vnitrni-filtry", "Vnitřní")):
            self.assert_examples(("ryby", "akvaria", slug),
                                 [f"{adjective} filtr do akvária",
                                  f"{adjective} filtr s filtračními náplněmi"],
                                 [f"Filtrační náplň pro {adjective.lower()} filtr",
                                  f"Náplň do {adjective.lower()}ho filtru",
                                  f"Molitan do {adjective.lower()}ho filtru",
                                  f"Náhradní rotor pro {adjective.lower()} filtr"])
        self.assert_examples(("ryby", "akvaria", "cerpadla"),
                             ["Čerpadlo do akvária"],
                             ["Kryt čerpadla do akvária"])

    def test_decoration_does_not_capture_food_or_technical_stones(self):
        self.assert_examples(("ryby", "pelisky", "koreny"),
                             ["Kořen do akvária", "Dekorační kořen Mopani"],
                             ["Sušený kořen pampelišky", "Kořen neznámý"])
        self.assert_examples(("ryby", "pelisky", "kameny"),
                             ["Dekorační kameny do akvária"],
                             ["Vzduchovací kámen do akvária", "Topný kámen",
                              "Minerální kámen jako doplněk krmiva"])
        self.assert_examples(("teraristika", "pelisky", "dekorace"),
                             ["Dekorace úkryt do terária"],
                             ["Topný úkryt do terária", "Čistič dekorace do terária"])

    def test_water_tests_need_a_measured_water_parameter(self):
        self.assert_examples(("ryby", "pece", "testy-vody"),
                             ["Test vody do akvária pH", "Test NO2", "Testovací proužky do akvária"],
                             ["Test krmiva", "Náhradní náplň pro test vody"])

    def test_poultry_parts_do_not_match_a_whole_house_or_electric_fence(self):
        self.assert_examples(("farma", "dvirka", "dvirka"),
                             ["Dvířka pro slepice", "Dvířka do kurníku"],
                             ["Kurník s dvířky", "Náhradní panel dvířek pro slepice"])
        self.assert_examples(("farma", "dvirka", "automaticka"),
                             ["Automatická dvířka pro slepice"],
                             ["Ovládací jednotka pro automatická dvířka pro slepice"])
        self.assert_examples(("farma", "klece", "snaskova-hnizda"),
                             ["Snáškové hnízdo pro slepice"],
                             ["Podkladek do snáškového hnízda", "Kurník s hnízdem pro slepice",
                              "Kurník pro slepice se snáškovým hnízdem"])
        self.assert_examples(("farma", "klece", "hrady"),
                             ["Hřad do kurníku", "Bidlo pro slepice"],
                             ["Kurník pro slepice s bidlem"])
        self.assert_examples(("farma", "klece", "vybehy"),
                             ["Výběh pro slepice"],
                             ["Elektrický ohradník pro slepice", "Kurník s výběhem"])

    def test_horse_equipment_is_not_an_unrelated_accessory(self):
        self.assert_examples(("kone", "jezdectvi", "masky-proti-hmyzu"),
                             ["Maska proti mouchám pro koně"],
                             ["Repelent pod masku proti mouchám"])
        self.assert_examples(("kone", "misky", "site-na-seno"),
                             ["Síť na seno pro koně"],
                             ["Síť proti hmyzu pro koně", "Náhradní závěs sítě na seno"])
        self.assert_examples(("kone", "jezdectvi", "zvony"),
                             ["Zvony pro koně pár"],
                             ["Zvoneček na přívěsek", "Zvonek pro koně",
                              "Zvon na ohlávku koně", "Zvon na krk koně"])


class EquipmentContentAndDemand(unittest.TestCase):
    def test_each_declared_path_has_a_specific_complete_guide(self):
        for key in RULES:
            with self.subTest(path=key):
                guide = guide_for(*key)
                self.assertTrue(guide)
                self.assertEqual(len(guide["criteria"]), 3)
                self.assertGreaterEqual(len(guide["questions"]), 3)
                self.assertLessEqual(len(guide["questions"]), 5)
                self.assertGreaterEqual(len(guide["sections"]), 2)
                self.assertEqual(len({row["label"] for row in guide["criteria"]}), 3)

    def test_measured_keywords_include_real_zero_without_inventing_a_positive_volume(self):
        expected = {
            ("pes", "pelisky", "schudky"): ("schůdky pro psa", 1600),
            ("hlodavci", "klece", "pro-kraliky"): ("klec pro králíka", 3200),
            ("kocka", "venceni", "postroje"): ("postroj pro kočky", 600),
            ("pes", "dvirka", "zabrany"): ("zábrana pro psa", 70),
            ("ryby", "akvaria", "vnitrni-filtry"): ("vnitřní filtr do akvária", 80),
            ("ryby", "pece", "testy-vody"): ("testy vody v akváriu", 20),
            ("ryby", "pece", "odkalovace"): ("odkalovač do akvária", 100),
            ("ryby", "pece", "sterky-a-magnety"): ("stěrka do akvária", 0),
        }
        for key, (keyword, volume) in expected.items():
            demand = RULES[key]["demand"]
            self.assertEqual((demand["keyword"], demand["volume"]), (keyword, volume))
            self.assertEqual(demand["source"], "ahrefs")


if __name__ == "__main__":
    unittest.main()
