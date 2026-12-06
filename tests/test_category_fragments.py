"""Reviewed category additions cannot overwrite copy or hide broken references."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zv import category_content as G


class CategoryFragments(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.base = self.folder / "base.json"
        self.fragments = self.folder / "fragments"
        self.fragments.mkdir()
        self.document = json.loads(G.DATA.read_text(encoding="utf-8"))
        self.base.write_text(json.dumps(self.document), encoding="utf-8")

    def load(self, fragment):
        (self.fragments / "new.json").write_text(json.dumps(fragment), encoding="utf-8")
        with patch.object(G, "DATA", self.base), patch.object(G, "FRAGMENTS", self.fragments):
            return G.load_content()

    def test_fragment_can_reference_a_reviewed_base_profile(self):
        profile = next(iter(self.document["profiles"]))
        result = self.load({"version": 1, "reviewed": "2026-12-07",
                            "children": {"pes/granule/novy-zamer": profile}})
        self.assertEqual(result["children"]["pes/granule/novy-zamer"], profile)
        self.assertEqual(result["profile_dates"][profile], self.document["reviewed"])
        self.assertEqual(result["reviewed"], "2026-12-07")

    def test_duplicate_profiles_and_paths_fail_before_publication(self):
        for group in ("profiles", "children", "sources"):
            key = next(iter(self.document[group]))
            with self.assertRaisesRegex(ValueError, "duplicate category content"):
                self.load({"version": 1, "reviewed": "2026-12-06",
                           group: {key: copy.deepcopy(self.document[group][key])}})

    def test_unknown_profile_or_source_is_rejected_after_merge(self):
        with self.assertRaisesRegex(ValueError, "unknown content profile"):
            self.load({"version": 1, "reviewed": "2026-12-06",
                       "children": {"pes/granule/novy-zamer": "missing"}})
        profile = copy.deepcopy(next(iter(self.document["profiles"].values())))
        profile["sources"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "missing guide source"):
            self.load({"version": 1, "reviewed": "2026-12-06", "profiles": {"new": profile}})


if __name__ == "__main__":
    unittest.main()
