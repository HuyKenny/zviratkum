"""Publication coverage must fit inside the existing catalogue reserve."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from zv import catalog as C, listings as L
from test_core import LIMITS, NOW, SHOPS, offer, raw


def variant(key, title, species="pes", category="granule", shops=("a",), fresh=True, **extra):
    return dict(key=key, slug=key, title=title, species=species, category=category,
                size=None, img="x", fresh=fresh,
                offers=[{"shop": shop, "eligible": fresh} for shop in shops], **extra)


class CoverageSelection(unittest.TestCase):
    def test_curated_child_minimum_fits_reserve_without_displacing_protected_multi(self):
        comparable = [variant(f"multi{i}", f"Granule {i:03d}", shops=("a", "b")) for i in range(100)]
        filler = [variant(f"filler{i}", f"AA pomůcka {i}", category="vycvik") for i in range(60)]
        bags = [variant(f"bag{i}", f"Pamlskovník pro psy {i}", category="vycvik") for i in range(6)]
        carriers = [variant(f"carrier{i}", f"Přepravka pro kočky {i}", "kocka", "cestovani") for i in range(6)]
        chosen = C.select(comparable + filler + bags + carriers, 100)
        keys = {v["key"] for v in chosen}
        self.assertEqual(len(chosen), 100)
        self.assertEqual(len(keys), 100)
        self.assertTrue({v["key"] for v in sorted(comparable, key=C._rank)[:85]} <= keys)
        self.assertTrue({v["key"] for v in bags + carriers} <= keys)

    def test_insufficient_budget_is_fair_and_never_raises_the_cap(self):
        rules = [
            {"parent": "vycvik", "slug": name, "pattern": name, "fields": {}}
            for name in ("TypeAlpha", "TypeBeta", "TypeGamma")
        ]
        products = [variant(f"{name}{i}", f"{name} pomůcka {i}", category="vycvik")
                    for name in ("TypeAlpha", "TypeBeta", "TypeGamma") for i in range(6)]
        with mock.patch.object(L, "selections", side_effect=lambda sp: rules if sp == "pes" else []):
            chosen = C.select(products, 8, reserve=1)
        counts = [sum(name in v["title"] for v in chosen) for name in ("TypeAlpha", "TypeBeta", "TypeGamma")]
        self.assertEqual(len(chosen), 8)
        self.assertGreaterEqual(min(counts), 2)
        self.assertLessEqual(max(counts) - min(counts), 1)

    def test_a_child_sold_by_multiple_shops_can_also_use_the_reserve(self):
        common = [variant(f"common{i}", f"AA granule {i:03d}", shops=("a", "b")) for i in range(100)]
        rare = [variant(f"rare{i}", f"ZZ pamlskovník pro psy {i}", category="vycvik", shops=("a", "b"))
                for i in range(6)]
        chosen = C.select(common + rare, 100)
        keys = {v["key"] for v in chosen}
        self.assertEqual(len(keys), 100)
        self.assertTrue({v["key"] for v in common[:85] + rare} <= keys)

    def test_food_parent_collects_dry_wet_and_other_food_for_every_species(self):
        rule = {"parent": "krmivo", "slug": "pro-andulky", "pattern": r"\bandulky\b", "fields": {}}
        comparable = [variant(f"multi{i}", f"Granule {i:03d}", shops=("a", "b")) for i in range(100)]
        foods = [variant(f"food{i}", f"Krmivo pro andulky {i}", "ptaci", category)
                 for i, category in enumerate(("krmivo", "granule", "mokre-krmivo") * 3)]
        with mock.patch.object(L, "selections", side_effect=lambda sp: [rule] if sp == "ptaci" else []):
            chosen = C.select(comparable + foods, 100)
        self.assertGreaterEqual(sum(v["species"] == "ptaci" for v in chosen), 6)
        self.assertEqual(len(chosen), 100)

    def test_stale_and_thin_types_do_not_receive_a_coverage_priority(self):
        rule = {"parent": "vycvik", "slug": "rare", "pattern": "RareType", "fields": {}}
        filler = [variant(f"filler{i}", f"AA pomůcka {i}", category="vycvik") for i in range(20)]
        rare = [variant(f"rare{i}", f"ZZ RareType {i}", category="vycvik", fresh=i < 5) for i in range(10)]
        with mock.patch.object(L, "selections", side_effect=lambda sp: [rule] if sp == "pes" else []):
            chosen = C.select(filler + rare, 6, reserve=1)
        self.assertTrue(all(v["key"].startswith("filler") for v in chosen))

    def test_comparable_products_can_use_an_otherwise_empty_reserve(self):
        products = [variant(f"multi{i}", f"Produkt {i:03d}", shops=("a", "b")) for i in range(120)]
        chosen = C.select(products, 100)
        self.assertEqual(len(chosen), 100)
        self.assertEqual([v["key"] for v in chosen], [v["key"] for v in sorted(products, key=C._rank)[:100]])


class ProductNameEvidence(unittest.TestCase):
    def test_training_is_a_valid_description_of_ordinary_leash_types(self):
        labels = {
            "stopovaci-voditka": "Stopovací výcvikové vodítko pro psy",
            "prepinaci-voditka": "Přepínací výcvikové vodítko pro psy",
            "samonavijeci-voditka": "Samonavíjecí výcvikové vodítko pro psy",
        }
        for slug, title in labels.items():
            spec = next(spec for spec in L.selections("pes") if spec["slug"] == slug)
            self.assertTrue(L.matches_selection({"title": title}, spec), slug)

    def test_other_titles_are_same_variant_and_same_classification_only(self):
        offers = [
            offer("a", "1", "Capri Classic Box", 10000, "08595602581887", cat="Kočky | Přepravky"),
            offer("b", "2", "Přepravka pro kočky Capri Classic Box", 11000, "08595602581887", cat="Kočky | Přepravky"),
            offer("c", "3", "Transportní box pro psy Capri Classic Box", 12000, "08595602581887", cat="Psi | Přepravky"),
            offer("d", "4", "Toaleta pro kočky Capri Classic Box", 13000, "08595602581887", cat="Kočky | Toalety"),
        ]
        offers[0]["d"] = "Dlouhý popis s jiným typem zboží a názvem pamlskovník."
        products, _, _ = C.build(raw(*offers), {}, LIMITS, SHOPS, NOW)
        self.assertEqual(len(products), 1)
        product = products[0]
        self.assertEqual(product["title"], "Capri Classic Box")
        self.assertEqual(product["category_titles"], ["Přepravka pro kočky Capri Classic Box"])
        spec = next(spec for spec in L.selections("kocka")
                    if spec["parent"] == "cestovani" and spec["slug"] == "prepravky")
        self.assertTrue(L.matches_selection(product, spec))
        import build
        self.assertNotIn("category_titles", build.client_row(product))

    def test_an_alias_cannot_override_a_canonical_exclusion(self):
        spec = next(spec for spec in L.selections("pes")
                    if spec["parent"] == "venceni" and spec["slug"] == "svitici-obojky")
        self.assertFalse(L.matches_selection({
            "title": "Antiparazitní obojek pro psy LED",
            "category_titles": ["Svíticí obojek pro psy"],
        }, spec))
        self.assertFalse(L.matches_selection({
            "title": "Model Original",
            "category_titles": ["Svíticí antiparazitní obojek pro psy"],
        }, spec))


if __name__ == "__main__":
    unittest.main()
