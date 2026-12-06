"""CJ API client with hard budgets. The transport is injectable so tests never touch the network.

Never logs a token, a request header or a raw response body: errors are reduced to the HTTP status / exception class.
"""
import json
import time
import urllib.error
import urllib.request

PRODUCTS_URL = "https://ads.api.cj.com/query"
ACCOUNTS_URL = "https://accounts.api.cj.com/graphql"
LOOKUP_URL = "https://advertiser-lookup.api.cj.com/v2/advertiser-lookup"
UA = "ZviratkumImport/1.0 (+https://zviratkum.cz)"


class BudgetExceeded(Exception):
    """Stop before spending more than the configured budget - the run keeps the last valid data."""


class ApiError(Exception):
    def __init__(self, what, *, transient=False):
        super().__init__(what)       # only a status / class name, never a body
        self.transient = transient  # permission/query/identity errors must never enable a cached verification


def urllib_transport(url, data, headers, timeout, max_bytes):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(max_bytes + 1)
            return r.status, body, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, b"", dict(e.headers or {})


class Client:
    def __init__(self, token, limits, transport=urllib_transport, sleep=time.sleep, clock=time.monotonic):
        if not token:
            raise ApiError("CJ token missing")
        self._token = token
        self.limits = limits
        self.transport = transport
        self.sleep = sleep
        self.clock = clock
        self.calls = 0
        self.started = clock()

    def _check_budget(self):
        if self.calls >= self.limits["max_api_calls"]:
            raise BudgetExceeded(f"API call budget {self.limits['max_api_calls']} reached")
        if self.clock() - self.started > self.limits["max_import_seconds"]:
            raise BudgetExceeded("import time budget reached")

    def request(self, url, data=None, accept="application/json"):
        headers = {"Authorization": "Bearer " + self._token, "User-Agent": UA, "Accept": accept}
        if data is not None:
            headers["Content-Type"] = "application/json"
        retries = self.limits["max_retries"]
        for attempt in range(retries + 1):
            self._check_budget()
            self.calls += 1
            try:
                status, body, hdrs = self.transport(url, data, headers, self.limits.get("request_timeout", 120), self.limits["max_response_bytes"])
            except (TimeoutError, OSError) as e:
                status, body, hdrs, err = 0, b"", {}, type(e).__name__
            else:
                err = f"HTTP {status}"
            if status == 200:
                if len(body) > self.limits["max_response_bytes"]:
                    raise ApiError("response larger than max_response_bytes")
                return body
            ra = (hdrs or {}).get("Retry-After") or (hdrs or {}).get("retry-after")
            rate_limited_403 = status == 403 and ra is not None and str(ra).isdigit()
            transient = status in (0, 408, 429, 500, 502, 503, 504) or rate_limited_403
            if not transient:
                # A bare 403 can mean denied access. Only an explicit retry delay
                # identifies it as throttling; never mask a rejection with cache.
                raise ApiError(err)
            if attempt == retries:
                raise ApiError(err + " after retries", transient=True)
            wait = 6 * (attempt + 1)
            if status in (403, 429):
                wait = int(ra) if ra and str(ra).isdigit() else 30 * (attempt + 1)
            wait = min(wait, 180)
            if self.clock() - self.started + wait > self.limits["max_import_seconds"]:
                raise BudgetExceeded("time budget would be exceeded while backing off")
            self.sleep(wait)
        raise ApiError("unreachable")

    def gql(self, query, url=PRODUCTS_URL):
        body = self.request(url, json.dumps({"query": query}).encode())
        try:
            x = json.loads(body)
        except ValueError:
            raise ApiError("invalid JSON")
        if x.get("errors"):
            raise ApiError("GraphQL error")
        return x.get("data") or {}
