"""Synthetic CJ failures cannot renew or override a verified publisher identity."""
import copy
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import cj, settings  # noqa: E402

spec = importlib.util.spec_from_file_location("partner_fallback", APP / "scripts/partners.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

PID, CID = "101951839", "123"
SHOPS = [{"id": "joined", "advertiser": "1"}, {"id": "withdrawn", "advertiser": "2"},
         {"id": "new", "advertiser": "3"}]


def report(now, hours=1):
    return {"checked": (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pid": {"id": PID, "publisherId": CID, "ok": True, "status": "ACTIVE", "type": "WEBSITE",
                    "website": "https://zviratkum.cz/"},
            "advertisers": {"1": {"joined": True, "active": True}, "2": {"joined": False, "active": True}}}


class CacheIdentity(unittest.TestCase):
    now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)

    def cached(self, rep, **kwargs):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "partners.json"
            path.write_text(json.dumps(rep))
            return P.cached_report(path, PID, self.now, cid=CID, **kwargs)[0]

    def test_exact_24_hour_limit_and_original_timestamp(self):
        rep = report(self.now, 24)
        self.assertEqual(self.cached(rep), rep)
        self.assertIsNone(self.cached(report(self.now, 24 + 1 / 3600)))
        self.assertIsNone(self.cached(report(self.now, -1 / 3600)))
        self.assertIsNone(self.cached(dict(rep, checked="not a date")))

    def test_rejects_bad_identity_even_when_ok_is_true(self):
        for change in ({"id": "999"}, {"publisherId": "999"}, {"publisherId": None}, {"ok": False},
                       {"status": "INACTIVE"}, {"type": "SOCIAL"}, {"website": "https://zviratkum.cz.evil.example/"},
                       {"website": "https://evil.example/zviratkum.cz"}, {"website": "https://user@zviratkum.cz/"}):
            with self.subTest(change=change):
                rep = report(self.now)
                rep["pid"].update(change)
                self.assertIsNone(self.cached(rep))

    def test_existing_encrypted_report_without_account_is_usable_only_within_original_age(self):
        rep = report(self.now, 23)
        del rep["pid"]["publisherId"]
        self.assertEqual(self.cached(rep), rep)
        rep["checked"] = report(self.now, 25)["checked"]
        self.assertIsNone(self.cached(rep))

    def test_missing_or_malformed_identity_and_partner_statuses_fail_closed(self):
        for change in ({"pid": []}, {"pid": {"id": PID, "ok": True}}, {"advertisers": []},
                       {"advertisers": {"1": {"joined": "true", "active": True}}}, {"advertisers": {"1": None}}):
            with self.subTest(change=change):
                self.assertIsNone(self.cached(dict(report(self.now), **change)))


class TransientErrors(unittest.TestCase):
    def client(self, status, headers=None, *, failure=None):
        def transport(*args):
            if failure:
                raise failure
            return status, b"PRIVATE_RESPONSE_MUST_NOT_BE_LOGGED", headers or {}
        return cj.Client("TEST_TOKEN_MUST_NOT_BE_LOGGED", dict(settings.limits(), max_retries=0),
                         transport=transport, sleep=lambda _: None)

    def test_only_transient_responses_enable_fallback(self):
        for status, headers, expected in ((400, {}, False), (401, {}, False), (403, {}, False),
                                          (403, {"Retry-After": "2"}, True), (404, {}, False),
                                          (408, {}, True), (429, {}, True), (500, {}, True),
                                          (502, {}, True), (503, {}, True), (504, {}, True)):
            with self.subTest(status=status, headers=headers):
                with self.assertRaises(cj.ApiError) as caught:
                    self.client(status, headers).request(cj.ACCOUNTS_URL)
                self.assertIs(caught.exception.transient, expected)
                self.assertNotIn("PRIVATE_RESPONSE", str(caught.exception))
                self.assertNotIn("TEST_TOKEN", str(caught.exception))

    def test_timeout_is_transient_but_graphql_rejection_is_not(self):
        with self.assertRaises(cj.ApiError) as caught:
            self.client(0, failure=TimeoutError("PRIVATE_TIMEOUT")).request(cj.ACCOUNTS_URL)
        self.assertTrue(caught.exception.transient)
        self.assertNotIn("PRIVATE_TIMEOUT", str(caught.exception))
        client = cj.Client("TEST_TOKEN", settings.limits(),
                           transport=lambda *args: (200, b'{"errors":[{"message":"access denied"}]}', {}))
        with self.assertRaises(cj.ApiError) as caught:
            client.gql("{}")
        self.assertFalse(caught.exception.transient)


class PartnerRun(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "data/state/partners.json"
        self.path.parent.mkdir(parents=True)
        self.rep = report(datetime.now(timezone.utc))
        self.path.write_text(json.dumps(self.rep))
        self.before = self.path.read_bytes()
        for mocker in (patch.object(P, "APP", self.root), patch.object(P.settings, "shops", return_value=SHOPS),
                       patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CJ_API_KEY": "TEST_TOKEN", "CJ_CID": CID, "CJ_PID": PID})):
            mocker.start()
            self.addCleanup(mocker.stop)

    def run_main(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = P.main()
        return result, output.getvalue()

    def test_transient_failure_preserves_cache_bytes_time_and_partner_decisions(self):
        for error in (cj.ApiError("TimeoutError after retries", transient=True), cj.BudgetExceeded("time budget reached")):
            with self.subTest(error=type(error).__name__), patch.object(P, "check_pid", side_effect=error):
                code, output = self.run_main()
            self.assertEqual(code, 0)
            self.assertEqual(self.path.read_bytes(), self.before)
            self.assertIn("withdrawn: joined=False active=True", output)
            self.assertIn("new: joined=False active=False", output)

    def test_permanent_failure_never_reads_or_uses_a_good_cache(self):
        for error in ("HTTP 400", "HTTP 401", "HTTP 403", "HTTP 404", "GraphQL error", "invalid XML"):
            with self.subTest(error=error), patch.object(P, "check_pid", side_effect=cj.ApiError(error)), \
                    patch.object(P, "cached_report") as cached:
                code, _ = self.run_main()
                self.assertEqual(code, 1)
                cached.assert_not_called()
            self.assertEqual(self.path.read_bytes(), self.before)

    def test_explicit_live_rejection_cannot_be_overwritten_by_later_lookup_failure(self):
        negative = dict(self.rep["pid"], ok=False, publisherId="999")
        with patch.object(P, "check_pid", return_value=negative), \
                patch.object(P, "check_advertisers", side_effect=cj.ApiError("TimeoutError", transient=True)) as lookup, \
                patch.object(P, "cached_report") as cached:
            code, _ = self.run_main()
            self.assertEqual(code, 1)
            lookup.assert_not_called()
            cached.assert_not_called()
        invalidated = json.loads(self.path.read_text())
        self.assertIs(invalidated["pid"]["ok"], False)
        self.assertEqual(invalidated["advertisers"], {})

    def test_advertiser_timeout_can_reuse_previous_report_without_renewing_it(self):
        with patch.object(P, "check_pid", return_value=copy.deepcopy(self.rep["pid"])), \
                patch.object(P, "check_advertisers", side_effect=cj.ApiError("HTTP 503", transient=True)):
            code, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(self.path.read_bytes(), self.before)

    def test_old_cache_is_not_used_even_for_a_timeout(self):
        self.path.write_text(json.dumps(report(datetime.now(timezone.utc), 25)))
        with patch.object(P, "check_pid", side_effect=cj.ApiError("TimeoutError", transient=True)):
            code, _ = self.run_main()
        self.assertEqual(code, 1)

    def test_successful_live_verification_records_account_and_filters_unrequested_advertiser(self):
        body = json.dumps({"data": {"promotionalProperties": {"totalCount": 1, "resultList": [
            {"id": PID, "publisherId": CID, "status": "ACTIVE",
             "propertyTypeDetails": {"type": "WEBSITE", "websiteUrl": "https://zviratkum.cz/"}}]}}}).encode()
        xml = b"""<advertisers><advertiser><advertiser-id>1</advertiser-id><relationship-status>joined</relationship-status>
            <account-status>active</account-status></advertiser><advertiser><advertiser-id>999</advertiser-id>
            <relationship-status>joined</relationship-status><account-status>active</account-status></advertiser></advertisers>"""
        replies = iter([(200, body, {}), (200, xml, {})])
        with patch.object(P, "TRANSPORT", side_effect=lambda *args: next(replies)), patch.object(P, "SLEEP", lambda _: None):
            code, _ = self.run_main()
        self.assertEqual(code, 0)
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved["pid"]["publisherId"], CID)
        self.assertEqual(set(saved["advertisers"]), {"1", "2", "3"})
        self.assertIs(saved["advertisers"]["3"]["joined"], False)


if __name__ == "__main__":
    unittest.main()
