"""eHub shop feeds: normalisation, link safety, import guards, product selection under the file cap, new species."""
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import catalog as C, feeds as F, settings as S, taxonomy as T  # noqa: E402
import fetch_feeds  # noqa: E402

SHOP = {"id": "zvireci-potreby", "domain": "zvireci-potreby.cz", "network": "ehub", "a_bid": "b9123dcf", "feed_key": "eh_x",
        "img_hosts": ["cdn.myshoptet.com"], "include": None, "exclude": "(?i)veterin|antiparazit"}
NOW = "2026-12-06T10:00:00Z"

HEUREKA = """<?xml version="1.0" encoding="utf-8"?><SHOP>
<SHOPITEM><ITEM_ID>A1</ITEM_ID><PRODUCTNAME>Brit Care Adult Lamb 3 kg</PRODUCTNAME><URL>http://www.zvireci-potreby.cz/brit-3kg/</URL>
<IMGURL>https://cdn.myshoptet.com/a.jpg</IMGURL><PRICE_VAT>549,00</PRICE_VAT><EAN>8595602510207</EAN><MANUFACTURER>Brit</MANUFACTURER>
<CATEGORYTEXT>Psi | Krmivo pro psy | Granule</CATEGORYTEXT><DELIVERY_DATE>0</DELIVERY_DATE></SHOPITEM>
<SHOPITEM><ITEM_ID>A2</ITEM_ID><PRODUCTNAME>Cizí doména</PRODUCTNAME><URL>https://evil.example/x</URL><PRICE_VAT>100</PRICE_VAT>
<CATEGORYTEXT>Psi</CATEGORYTEXT></SHOPITEM>
<SHOPITEM><ITEM_ID>A3</ITEM_ID><PRODUCTNAME>Antiparazitní obojek</PRODUCTNAME><URL>https://www.zvireci-potreby.cz/o/</URL><PRICE_VAT>300</PRICE_VAT>
<CATEGORYTEXT>Psi | Antiparazitika</CATEGORYTEXT></SHOPITEM>
<SHOPITEM><ITEM_ID>A4</ITEM_ID><PRODUCTNAME>Pelech 80 cm</PRODUCTNAME><URL>https://www.zvireci-potreby.cz/p/</URL><PRICE_VAT>999</PRICE_VAT>
<IMGURL>https://tracker.example/pixel.gif</IMGURL><CATEGORYTEXT>Psi | Pelechy</CATEGORYTEXT><DELIVERY_DATE>14</DELIVERY_DATE></SHOPITEM>
</SHOP>""".encode()

GOOGLE = """<?xml version="1.0"?><rss xmlns:g="http://base.google.com/ns/1.0"><channel>
<item><g:id>G1</g:id><g:title>Kapsička 85 g</g:title><g:link>https://zvireci-potreby.cz/k/?a=1&amp;b=2</g:link>
<g:price>29.90 CZK</g:price><g:sale_price>24.90 CZK</g:sale_price><g:availability>in stock</g:availability><g:gtin>4006144140303</g:gtin>
<g:product_type>Kočky &gt; Kapsičky</g:product_type></item>
<item><g:id>G2</g:id><g:title>Eurová cena</g:title><g:link>https://zvireci-potreby.cz/e/</g:link><g:price>2.00 EUR</g:price></item>
</channel></rss>""".encode()


def offers_of(blob, shop=SHOP):
    out, why = [], []
    for kind, d in F.iter_items(io.BytesIO(blob)):
        o, r = F.normalize_feed(kind, d, shop, NOW)
        (out.append(o) if o else why.append(r))
    return out, why


class Normalize(unittest.TestCase):
    def test_heureka_item_becomes_an_ehub_offer_on_the_shop_domain(self):
        offers, why = offers_of(HEUREKA)
        o = offers[0]
        self.assertEqual(o["p"], 54900)
        self.assertEqual(o["gtin"], "08595602510207")
        self.assertEqual(o["av"], "in_stock")
        self.assertTrue(o["go"].startswith("https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=https%3A%2F%2Fwww.zvireci-potreby.cz"))
        self.assertTrue(F.ehub_click_ok(o["go"], SHOP))
        self.assertIn("url_host", why)                      # a product on a foreign domain is dropped
        self.assertIsNone(o["ship"])                        # no invented shipping

    def test_untrusted_image_host_is_dropped_and_long_delivery_is_not_in_stock(self):
        offers, _ = offers_of(HEUREKA)
        bed = next(o for o in offers if o["oid"] == "A4")
        self.assertEqual(bed["img"], "")
        self.assertEqual(bed["av"], "preorder")

    def test_google_item_sale_price_and_currency(self):
        offers, why = offers_of(GOOGLE)
        self.assertEqual(len(offers), 1)
        self.assertEqual((offers[0]["p"], offers[0]["was"]), (2490, 2990))
        self.assertEqual(offers[0]["cat"], "Kočky | Kapsičky")
        self.assertIn("currency", why)

    def test_click_link_check_rejects_other_campaigns_and_destinations(self):
        good = F.ehub_link(SHOP, "https://www.zvireci-potreby.cz/x/")
        self.assertTrue(F.ehub_click_ok(good, SHOP))
        self.assertFalse(F.ehub_click_ok(good, dict(SHOP, a_bid="deadbeef")))
        self.assertFalse(F.ehub_click_ok(F.ehub_link(SHOP, "https://evil.example/"), SHOP))
        with self.assertRaises(ValueError):
            F.ehub_link(dict(SHOP, a_bid="guess"), "https://www.zvireci-potreby.cz/")


class ShopConfig(unittest.TestCase):
    def test_every_feed_shop_has_a_campaign_id_feed_key_and_logo(self):
        shops = S.shops(network=("ehub", "affiliateport"))
        self.assertGreaterEqual(len(shops), 10)
        for s in shops:
            if s["network"] == "ehub":
                self.assertRegex(s["a_bid"], r"^[0-9a-f]{8}$")
            self.assertRegex(s["feed_key"], r"^(eh_[a-z0-9]+|ap_\d+)$")
            self.assertTrue(s.get("logo"), s["id"])
            self.assertNotIn("http", json.dumps(s.get("feed_key")))      # feed URLs never live in the repo

    def test_cj_list_is_unchanged_for_the_cj_import(self):
        self.assertTrue(all(s["network"] == "cj" for s in S.shops()))

    def test_unknown_network_or_guessed_campaign_is_refused(self):
        with self.assertRaises(SystemExit):
            S.check_shop({"id": "x", "domain": "x.cz", "network": "ehub", "a_bid": "", "feed_key": "eh_x"})
        with self.assertRaises(SystemExit):
            S.check_shop({"id": "x", "domain": "x.cz", "network": "awin"})


class ImportGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(fetch_feeds, "RAW", root / "raw"), mock.patch.object(fetch_feeds, "STATE", root / "state")]
        for p in self.patches:
            p.start()
        (root / "raw").mkdir()
        (root / "state").mkdir()
        self.limits = dict(S.limits())

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_with(self, blob):
        with mock.patch.object(fetch_feeds, "download", lambda url, mb, t: io.BytesIO(blob)):
            return fetch_feeds.run([SHOP], {"eh_x": "https://feed.example/x.xml"}, self.limits)

    def test_writes_offers_and_keeps_them_when_the_next_feed_shrinks(self):
        self.assertEqual(self.run_with(HEUREKA), 0)
        p = fetch_feeds.RAW / "zvireci-potreby.json.gz"
        first = json.loads(gzip.decompress(p.read_bytes()))
        self.assertEqual(first["count"], 2)                   # foreign domain + antiparasitic dropped
        self.limits["shrink_guard"] = 0.9
        self.run_with(GOOGLE)                                 # 1 offer < 90 % of 2
        rep = json.loads((fetch_feeds.STATE / "feed-report.json").read_text())
        self.assertTrue(rep["shops"]["zvireci-potreby"]["status"].startswith("kept_previous:shrunk"))
        self.assertEqual(json.loads(gzip.decompress(p.read_bytes()))["count"], 2)

    def test_download_error_keeps_previous_data_and_logs_no_url(self):
        def boom(url, mb, t):
            raise OSError("cannot reach " + url)
        with mock.patch.object(fetch_feeds, "download", boom), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            code = fetch_feeds.run([SHOP], {"eh_x": "https://feed.example/secret-token-123456789"}, self.limits)
        self.assertEqual(code, 3)
        self.assertNotIn("secret-token", err.getvalue())

    def test_missing_feed_url_is_skipped(self):
        fetch_feeds.run([SHOP], {}, self.limits)
        rep = json.loads((fetch_feeds.STATE / "feed-report.json").read_text())
        self.assertEqual(rep["shops"]["zvireci-potreby"]["status"], "kept_previous:no_feed_url")


def variant(i, shops, sp="pes", cat="granule"):
    return {"key": f"k{i}", "title": f"P{i:04d}", "species": sp, "category": cat, "size": None, "img": "x", "fresh": True,
            "offers": [{"shop": s, "eligible": True} for s in shops]}


class Selection(unittest.TestCase):
    def test_comparable_products_first_with_a_reserve_for_single_shop_categories(self):
        multi = [variant(i, ["a", "b"]) for i in range(100)]
        horses = [variant(1000 + i, ["h"], "kone", "jezdectvi") for i in range(50)]
        fish = [variant(2000 + i, ["f"], "ryby", "akvaria") for i in range(50)]
        got = C.select(multi + horses + fish, 100, reserve=0.2)
        self.assertEqual(len(got), 100)
        self.assertEqual(sum(1 for v in got if len(v["offers"]) > 1), 80)
        self.assertEqual(sum(1 for v in got if v["species"] == "kone"), 10)
        self.assertEqual(sum(1 for v in got if v["species"] == "ryby"), 10)

    def test_one_big_shop_does_not_crowd_out_the_others_in_a_bucket(self):
        big = [variant(i, ["big"]) for i in range(100)]
        small = [variant(500 + i, ["small"]) for i in range(5)]
        got = C.select(big + small, 20, reserve=1.0)
        self.assertEqual(sum(1 for v in got if v["offers"][0]["shop"] == "small"), 5)


class NewSpecies(unittest.TestCase):
    def test_horses_and_farm_animals(self):
        self.assertEqual(T.classify("Kůň | Uzdečky a udidla", "Waldhausen uzdečka Pony")["species"], "kone")
        self.assertEqual(T.classify("Kůň | Deky pro koně", "HKM deka výběhová")["category"], "jezdectvi")
        c = T.classify("Drůbež / Holubi / Exoti", "Krmítko pro drůbež 5 kg")
        self.assertEqual((c["species"], c["category"]), ("farma", "misky"))
        self.assertEqual(T.classify("Líhně / Odchovny", "Líheň Brinsea Mini II pro drůbež")["category"], "lihne")

    def test_tack_and_aquarium_categories_stay_with_their_animals(self):
        self.assertEqual(T.classify("Psi | Vodítka", "Ohlávka Halti pro psy")["category"], "venceni")
        self.assertEqual(T.classify("Kočky | Fontány", "Filtr do fontány pro kočky")["category"], "misky")
        c = T.classify("Akvária", "Vnitřní filtr 300 l/h do akvária")
        self.assertEqual((c["species"], c["category"]), ("ryby", "akvaria"))


AP_SHOP = {"id": "zoohit", "domain": "zoohit.cz", "network": "affiliateport", "offer": 869, "feed_key": "ap_869",
           "img_hosts": ["images2.productserve.com"], "dest_hosts": ["awin1.com"], "include": None, "exclude": None}


class AffiliatePort(unittest.TestCase):
    def item(self, url):
        blob = ("<SHOP><SHOPITEM><ITEM_ID>Z1</ITEM_ID><PRODUCTNAME>Applaws 6 x 70 g</PRODUCTNAME><URL>" + url +
                "</URL><PRICE>219</PRICE><CURRENCY>CZK</CURRENCY><CATEGORYTEXT>Kočky &amp;gt; Konzervy</CATEGORYTEXT></SHOPITEM></SHOP>").encode()
        return offers_of(blob, AP_SHOP)

    def test_encoded_feed_url_is_wrapped_in_our_tracking_link(self):
        (o,), _ = self.item("https%3A%2F%2Fwww.awin1.com%2Fpclick.php%3Fp%3D1%26a%3D2%26m%3D3")
        self.assertTrue(o["go"].startswith("https://tracking.affiliateport.eu/click?o=869&a=5453&deep_link=https%3A%2F%2Fwww.awin1.com"))
        self.assertTrue(F.click_ok(o["go"], AP_SHOP))
        self.assertEqual(o["cat"], "Kočky | Konzervy")          # double-escaped category separators

    def test_existing_tracking_link_must_be_ours_and_land_on_an_allowed_host(self):
        ours = "https://tracking.affiliateport.eu/click?o=869&amp;a=5453&amp;deep_link=https%3A%2F%2Fwww.zoohit.cz%2Fx"
        (o,), _ = self.item(ours)
        self.assertTrue(F.ap_click_ok(o["go"], AP_SHOP))
        self.assertEqual(self.item("https://tracking.affiliateport.eu/click?o=869&amp;a=1111&amp;deep_link=https%3A%2F%2Fwww.zoohit.cz%2Fx")[0], [])
        self.assertEqual(self.item("https://evil.example/x")[0], [])
        self.assertFalse(F.ap_click_ok(o["go"], dict(AP_SHOP, offer=799)))

    def test_shop_config(self):
        S.check_shop(AP_SHOP)
        with self.assertRaises(SystemExit):
            S.check_shop(dict(AP_SHOP, feed_key="ap_1"))
        self.assertEqual({s["id"] for s in S.shops(network="affiliateport")}, {"zoohit", "benu"})


class AwinEans(unittest.TestCase):
    def test_eans_from_the_awin_feed_are_matched_by_awin_product_id(self):
        csv_gz = gzip.compress("aw_product_id,ean,search_price\n24430261247,5060481893138,59\n999,bad,1\n".encode())
        eans = fetch_feeds.awin_eans(io.BytesIO(csv_gz))
        self.assertEqual(eans, {"24430261247": "05060481893138"})
        (o,), _ = AffiliatePort.item(self, "https%3A%2F%2Fwww.awin1.com%2Fpclick.php%3Fp%3D24430261247%26a%3D2%26m%3D3")
        self.assertIsNone(o["gtin"])
        self.assertEqual(fetch_feeds.add_eans([o], eans), 1)
        self.assertEqual(o["gtin"], "05060481893138")
        self.assertEqual(o["p"], 21900)                        # price and link stay from the shop feed
        bundle = dict(o, gtin=None, t="Josera mini granule + silikonová miska zdarma")
        nosize = dict(o, gtin=None, t="Dokas žvýkací rolka - výhodné balení")
        self.assertEqual(fetch_feeds.add_eans([bundle, nosize], eans), 0)


if __name__ == "__main__":
    unittest.main()


DN_SHOP = {"id": "cricksydog", "domain": "cricksydog.cz", "network": "dognet", "feed_key": "dn_cricksydog", "img_hosts": [],
           "include": None, "exclude": None}
TD_SHOP = {"id": "fera24", "domain": "fera24.cz", "network": "tradedoubler", "program": "364981", "fid": "110262",
           "feed_key": "td_110262", "img_hosts": [], "include": None, "exclude": None}


def td_product(track, price="1676.0", currency="CZK", ean="8595602510207"):
    return {"name": "HILL'S Puppy Large Breed Chicken 14,5 kg", "brand": "HILL'S", "description": "Suché krmivo",
            "fields": [{"name": "ean", "value": ean}, {"name": "sku", "value": "20013027"}],
            "categories": [{"name": "Psi > Krmivo a pamlsky pro psy > Granule pro psy"}],
            "productImage": {"url": "https://fera24.cz/images/detailed/264/52742026084.jpg"},
            "offers": [{"feedId": 110262, "productUrl": track, "sourceProductId": "88168", "availability": "in stock",
                        "condition": "New", "priceHistory": [{"price": {"value": price, "currency": currency}}]}]}


TD_TRACK = ("https://pdt.tradedoubler.com/click?a(3038439)p(364981)product(110262-88168)ttid(19)"
            "url(https%3A%2F%2Ffera24.cz%2Fhills-puppy.html)")


class Dognet(unittest.TestCase):
    def test_deep_link_of_our_channel_without_the_feeds_utm_tags(self):
        blob = ("<rss xmlns:g='http://base.google.com/ns/1.0'><channel><item><g:id>1549</g:id><g:title>Ted krmivo 3 kg</g:title>"
                "<g:link>https://cricksydog.cz/produkt/ted/?attribute_pa_size=3-kg&amp;utm_source=Woo&amp;utm_term=GM7</g:link>"
                "<g:price>499 CZK</g:price><g:availability>in stock</g:availability></item>"
                "<item><g:id>2</g:id><g:title>Cizí</g:title><g:link>https://evil.example/x</g:link><g:price>9 CZK</g:price></item>"
                "</channel></rss>").encode()
        (o,), why = offers_of(blob, DN_SHOP)
        self.assertEqual(why, ["url_host"])
        self.assertEqual(o["go"], "https://go.dognet.com/?chid=FJnvipXS&url=https%3A%2F%2Fcricksydog.cz%2Fprodukt%2Fted%2F%3Fattribute_pa_size%3D3-kg")
        self.assertTrue(F.click_ok(o["go"], DN_SHOP))
        self.assertFalse(F.click_ok(o["go"], dict(DN_SHOP, domain="vsepropejska.cz")))
        self.assertFalse(F.click_ok(o["go"].replace("FJnvipXS", "tVN4fc0R"), DN_SHOP))
        S.check_shop(DN_SHOP)
        with self.assertRaises(SystemExit):
            S.check_shop(dict(DN_SHOP, feed_key="eh_x"))


class Tradedoubler(unittest.TestCase):
    def norm(self, p, shop=TD_SHOP):
        return F.normalize_feed("td", F.td_fields(p), shop, NOW)

    def test_click_link_is_rebuilt_with_our_epi_tag(self):
        o, why = self.norm(td_product(TD_TRACK))
        self.assertIsNone(why)
        self.assertEqual(o["go"], "https://pdt.tradedoubler.com/click?a(3038439)p(364981)product(110262-88168)ttid(19)"
                                  "epi(zviratkum)url(https%3A%2F%2Ffera24.cz%2Fhills-puppy.html)")
        self.assertEqual((o["p"], o["gtin"], o["b"], o["av"], o["oid"]), (167600, "08595602510207", "HILL'S", "in_stock", "88168"))
        self.assertEqual(o["cat"], "Psi | Krmivo a pamlsky pro psy | Granule pro psy")
        self.assertTrue(F.click_ok(o["go"], TD_SHOP))
        self.assertFalse(F.click_ok(TD_TRACK, TD_SHOP))                              # without our epi tag
        self.assertFalse(F.click_ok(o["go"], dict(TD_SHOP, program="1")))

    def test_foreign_site_program_feed_or_destination_is_dropped(self):
        for bad in (TD_TRACK.replace("a(3038439)", "a(1111111)"), TD_TRACK.replace("p(364981)", "p(999999)"),
                    TD_TRACK.replace("product(110262-", "product(36451-"), TD_TRACK.replace("fera24.cz", "evil.example"),
                    TD_TRACK.replace("https%3A", "http%3A"), "https://evil.example/click?a(3038439)"):
            self.assertEqual(self.norm(td_product(bad)), (None, "url_host"), bad)
        self.assertEqual(self.norm(td_product(TD_TRACK, currency="PLN"))[1], "currency")

    def test_price_bands_split_until_each_fits_the_api_window(self):
        totals = {}

        def fake(base, page, size, lo, hi, max_bytes):
            n = sum(1 for p in range(0, 3000) if lo <= p <= hi)            # 3000 products priced 0..2999 CZK
            if size == 1:
                return {"productHeader": {"totalHits": n}}
            totals[(lo, hi, page)] = n
            start = (page - 1) * size
            return {"products": [td_product(TD_TRACK) for _ in range(max(0, min(size, n - start)))]}

        with mock.patch.object(fetch_feeds, "td_query", fake):
            items = list(fetch_feeds.td_items("https://api.tradedoubler.com/1.0/products.json;fid=1?token=x",
                                              {"max_feed_bytes": 10 ** 6}, 10 ** 12, {}))
        self.assertEqual(len(items), 3000)
        self.assertTrue(all(n <= 1000 for n in totals.values()))
        S.check_shop(TD_SHOP)
        with self.assertRaises(SystemExit):
            S.check_shop(dict(TD_SHOP, feed_key="td_1"))


ALZA = {"id": "alza", "domain": "alza.cz", "network": "alza", "feed_key": "alza_32754", "include": "^Chovatelské potřeby",
        "exclude": "(?i)veterin|léčiv|antiparazit", "img_hosts": ["image.alza.cz"], "enabled": True}
ALZA_FEED = """<?xml version="1.0" encoding="utf-8"?><rss xmlns:g="http://base.google.com/ns/1.0" version="2.0"><channel>
<item><title>Beco Plush Toy - Teddy Medium</title><g:id>CHPrk5828</g:id><g:condition>New</g:condition>
<link>https://www.alza.cz/beco-plush-toy-teddy-medium-d6100829.htm?idp=2729&amp;banner_id=22435</link>
<g:image_link>https://image.alza.cz/products/CHPrk5828/CHPrk5828.jpg</g:image_link><g:brand>BeCo</g:brand>
<g:gtin>5060189752157</g:gtin><g:availability>in stock</g:availability><g:price>385.00</g:price>
<g:product_type>Chovatelské potřeby|Pro psy|Hračky</g:product_type></item>
<item><title>Podvrh</title><g:id>X1</g:id><link>https://alza.cz.evil.example/x-d1.htm</link><g:price>10.00</g:price>
<g:product_type>Chovatelské potřeby|Pro psy</g:product_type></item>
</channel></rss>""".encode()


class AlzaFeed(unittest.TestCase):
    def test_every_link_carries_our_idp_and_zviratkum_banner_only(self):
        offers, why = offers_of(ALZA_FEED, ALZA)
        self.assertEqual(len(offers), 1)
        o = offers[0]
        self.assertEqual(o["go"], "https://www.alza.cz/beco-plush-toy-teddy-medium-d6100829.htm?idp=9648&banner_id=145719")
        self.assertEqual((o["p"], o["gtin"], o["img"]), (38500, "05060189752157", "https://image.alza.cz/products/CHPrk5828/CHPrk5828.jpg"))
        self.assertEqual(o["cat"], "Chovatelské potřeby | Pro psy | Hračky")
        self.assertIn("url_host", why)
        self.assertTrue(F.click_ok(o["go"], ALZA))
        for bad in (o["go"].replace("145719", "145717"), o["go"].replace("idp=9648", "idp=2729"), o["go"] + "&utm_source=x",
                    o["go"].replace("https://", "http://"), "https://www.alza.cz.evil.example/x.htm?idp=9648&banner_id=145719"):
            self.assertFalse(F.click_ok(bad, ALZA), bad)

    def test_double_slash_in_the_feed_path_is_collapsed(self):
        self.assertEqual(F.alza_link("https://www.alza.cz//brit-premium-d5619124.htm?idp=2729&banner_id=22435"),
                         "https://www.alza.cz/brit-premium-d5619124.htm?idp=9648&banner_id=145719")

    def test_only_pet_supplies_are_imported(self):
        self.assertTrue(S.path_ok(ALZA, "Chovatelské potřeby | Pro kočky | Krmivo"))
        for path in ("Knihy, hudba, filmy a poukazy | Knihy | Hobby", "Chytrá domácnost | Smart Pet | Výcvikové obojky",
                     "Chovatelské potřeby | Veterinární péče a krmiva | Antiparazitika | Pro psy"):
            self.assertFalse(S.path_ok(ALZA, path), path)

    def test_shop_config(self):
        alza = [s for s in S.shops(network="alza")]
        self.assertEqual([s["id"] for s in alza], ["alza"])
        self.assertIsNone(alza[0]["shipping"])
        self.assertNotIn("http", alza[0]["feed_key"])
