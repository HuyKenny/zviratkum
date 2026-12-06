"""Bounded keyword sampling must retain equipment coverage and the last valid cache on failure."""
import gzip
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "scripts"))
import fetch
from zv import cj, settings

PID = settings.EXPECTED_PID
NOW = "2026-12-06T12:00:00Z"
SHOP = {"id": "testshop", "advertiser": "123", "domain": "example.cz", "include": "Psi", "exclude": "Veterinární"}


def product(oid, category="Psi", currency="CZK"):
    return {"id": oid, "title": f"Testovací potřeba pro psa {oid}",
            "price": {"amount": "100", "currency": currency}, "productType": [category],
            "linkCode": {"clickUrl": f"https://www.tkqlhce.com/click-{PID}-123"}}


class FakeClient:
    def __init__(self, answers):
        self.answers = answers
        self.queries = []
        self.calls = 0
        self.sleep = lambda seconds: None

    def gql(self, query):
        keyword = json.loads(re.search(r"keywords:\[(.*?)\], limit:", query).group(1))
        self.queries.append(keyword)
        self.calls += 1
        answer = self.answers[keyword]
        if isinstance(answer, Exception):
            raise answer
        return {"shoppingProducts": {"resultList": answer}}


class FetchBreadth(unittest.TestCase):
    def sample(self, answers, cap):
        client = FakeClient(answers)
        offers, rejected = fetch.fetch_shop(client, SHOP,
            {"per_keyword": 50, "keywords": list(answers)},
            dict(settings.limits(), max_offers_per_partner=cap), "1", PID, NOW)
        return client, offers, rejected

    def test_late_equipment_query_is_considered_when_early_query_fills_cap(self):
        answers = {"krmivo": [product(f"food-{i}") for i in range(10)],
                   "vodítko": [product("lead")], "přepravka": [product("carrier")]}
        client, offers, rejected = self.sample(answers, 3)
        self.assertEqual(client.queries, list(answers))
        self.assertEqual({o["oid"] for o in offers}, {"food-0", "lead", "carrier"})
        self.assertEqual(rejected, {})

    def test_duplicates_do_not_consume_slots_or_starve_later_unique_offers(self):
        answers = {"první": [product("a"), product("a"), product("b")],
                   "druhé": [product("a"), product("c"), product("c"), product("d")],
                   "třetí": [product("a"), product("e")]}
        _, offers, _ = self.sample(answers, 5)
        self.assertEqual([o["oid"] for o in offers], ["a", "c", "e", "b", "d"])

    def test_many_full_buckets_never_overrun_cap(self):
        answers = {f"keyword-{i}": [product(f"{i}-{j}") for j in range(50)] for i in range(28)}
        client, offers, _ = self.sample(answers, 800)
        self.assertEqual(client.calls, 28)
        self.assertEqual(len(offers), 800)
        self.assertEqual(len({o["oid"] for o in offers}), 800)
        self.assertEqual({o["oid"].split("-")[0] for o in offers}, {str(i) for i in range(28)})

    def test_existing_normalization_and_category_rejections_apply_before_sampling(self):
        answers = {"první": [product("bad-currency", currency="EUR"),
                              product("wrong-category", category="Nábytek"),
                              product("excluded", category="Psi | Veterinární"), product("ok")],
                   "druhé": [product("later")]}
        _, offers, rejected = self.sample(answers, 2)
        self.assertEqual({o["oid"] for o in offers}, {"ok", "later"})
        self.assertEqual(rejected, {"currency": 1, "category": 2})

    def test_late_query_failure_preserves_previous_cache_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as directory:
            raw, state = Path(directory) / "raw", Path(directory) / "state"
            raw.mkdir()
            state.mkdir()
            target = raw / "testshop.json.gz"
            before = gzip.compress(json.dumps({"shop": "testshop", "offers": [{"oid": "old"}],
                                               "fetched_at": "2026-12-05T00:00:00Z"}).encode())
            target.write_bytes(before)
            client = FakeClient({"první": [product("new-a"), product("new-b")],
                                 "pozdní": cj.ApiError("HTTP 500")})
            limits = dict(settings.limits(), max_offers_per_partner=2, max_gtin_queries=0)
            with patch.object(fetch, "RAW", raw), patch.object(fetch, "STATE", state), \
                 patch.object(fetch, "verified_shops", return_value=([SHOP], {})), \
                 patch.object(settings, "shops", return_value=[SHOP]), \
                 patch.object(cj, "Client", return_value=client), \
                 patch.object(fetch.signal, "signal"), patch.object(fetch.signal, "alarm"), \
                 patch.dict(os.environ, {"CJ_API_KEY": "TESTTOKEN-not-real"}):
                status = fetch.run_import([SHOP], {"keywords": ["první", "pozdní"], "per_keyword": 50},
                                          limits, "1", PID)
            self.assertEqual(status, 3)
            self.assertEqual(client.queries, ["první", "pozdní"])
            self.assertEqual(target.read_bytes(), before)
            report = json.loads((state / "fetch-report.json").read_text())
            self.assertEqual(report["shops"]["testshop"]["status"], "kept_previous:HTTP 500")

    def test_configured_keyword_breadth_fits_existing_api_budget(self):
        keywords = settings.keywords()["keywords"]
        limits = settings.limits()
        self.assertLessEqual(len(keywords), 28)
        self.assertEqual(len(keywords), len(set(keywords)))
        self.assertLessEqual(limits["max_partners"] * len(keywords) + limits["max_gtin_queries"],
                             limits["max_api_calls"])


if __name__ == "__main__":
    unittest.main()
