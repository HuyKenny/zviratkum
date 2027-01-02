"""'Má smysl čekat?' verdicts and the homepage 'Dnes se vyplatí' selection from our own price history."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
import build
from zv import pricestats as PS

TODAY = "2027-03-01"


def days(n, price, start_back=None):
    """n daily points ending yesterday at a constant price (haléře)."""
    t = date.fromisoformat(TODAY)
    back = start_back if start_back is not None else n
    return [[(t - timedelta(days=back - i)).isoformat(), price] for i in range(n)]


class Verdicts(unittest.TestCase):
    def test_buy_when_clearly_below_usual(self):
        h = days(60, 50000)
        s = PS.price_stat(TODAY, 42000, h)
        self.assertEqual(s["verdict"], "kup")
        self.assertEqual(s["usual"], 50000)
        self.assertEqual(s["save"], 8000)
        self.assertEqual(s["low_day"], TODAY)
        self.assertEqual(s["cheaper"], 0)
        self.assertEqual(s["window"], 60)

    def test_usual_price_is_normal(self):
        h = days(40, 50000) + days(20, 48000, start_back=20)
        h = sorted({d: p for d, p in h}.items())
        s = PS.price_stat(TODAY, 49500, h)
        self.assertEqual(s["verdict"], "bezne")

    def test_wait_when_above_usual(self):
        s = PS.price_stat(TODAY, 56000, days(60, 50000))
        self.assertEqual(s["verdict"], "pockej")
        self.assertEqual(s["cheaper"], 60)      # strictly cheaper on every past day

    def test_flat_price_at_low_is_not_a_buy(self):
        s = PS.price_stat(TODAY, 50000, days(60, 50000))
        self.assertEqual(s["verdict"], "bezne")
        self.assertEqual(s["high"], s["low"])

    def test_false_low_is_ignored(self):
        h = days(60, 50000)
        h[30][1] = 9000                           # one day paired with another, much cheaper product
        s = PS.price_stat(TODAY, 50000, h)
        self.assertEqual(s["low"], 50000)
        self.assertEqual(s["verdict"], "bezne")

    def test_today_under_half_the_usual_price_has_no_verdict(self):
        s = PS.price_stat(TODAY, 20000, days(60, 50000))
        self.assertIsNone(s["verdict"])
        self.assertEqual(build.deal_box(s, days(60, 50000), TODAY), "")

    def test_short_history_gives_nothing(self):
        self.assertIsNone(PS.price_stat(TODAY, 40000, days(29, 50000)))
        self.assertIsNone(PS.price_stat(TODAY, 40000, []))

    def test_gaps_carry_the_previous_price(self):
        h = days(60, 50000)
        del h[10:40]                              # no fresh offer for 30 days
        s = PS.price_stat(TODAY, 42000, h)
        self.assertEqual(s["verdict"], "kup")
        self.assertEqual(s["window"], 60)

    def test_todays_point_in_history_is_replaced_by_current(self):
        h = days(60, 50000) + [[TODAY, 30000]]
        self.assertEqual(PS.price_stat(TODAY, 42000, h)["current"], 42000)


class Box(unittest.TestCase):
    def test_buy_box_texts(self):
        h = days(50, 50000) + days(10, 46000, start_back=10)
        h = sorted({d: p for d, p in h}.items())
        s = PS.price_stat(TODAY, 42000, h)
        html = build.deal_box(s, h, TODAY)
        self.assertIn("Má smysl čekat?", html)
        self.assertIn("Nemá, kupte teď.", html)
        self.assertIn("Dnes je o 80\u00a0Kč levněji než obvykle (obvykle 500\u00a0Kč).", html)
        self.assertIn("Dnešní cena je nejnižší za posledních 50 dní.", html)
        self.assertIn("Cenu sledujeme 50 dní, za posledních 50 dní byla stejně nízká nebo nižší 0 dní.", html)
        self.assertIn("Jak se cena měnila", html)
        self.assertIn("Platí cena v košíku obchodu.", html)

    def test_wait_box_and_earlier_low(self):
        h = days(60, 50000)
        h[5][1] = 45000
        s = PS.price_stat(TODAY, 56000, h)
        html = build.deal_box(s, h, TODAY)
        self.assertIn("Spíš počkejte. ", html.replace("</p>", " "))
        self.assertIn("Obvykle stojí 500\u00a0Kč, dnes o 60\u00a0Kč víc.", html)
        self.assertIn(f"Nejlevněji bylo {build.cz_date(h[5][0])} za 450\u00a0Kč.", html)
        self.assertIn("byla levnější 60 dní", html)

    def test_normal_box_flat(self):
        s = PS.price_stat(TODAY, 50000, days(60, 50000))
        html = build.deal_box(s, days(60, 50000), TODAY)
        self.assertIn("Cena je teď běžná.", html)
        self.assertIn("Za posledních 60 dní se cena neměnila.", html)
        self.assertNotIn("Jak se cena měnila", html)

    def test_changes_newest_first(self):
        h = days(20, 50000, start_back=40) + days(20, 47000, start_back=20)
        rows = PS.changes(h, TODAY, 50000, 42000)
        self.assertEqual([r[2] for r in rows], [42000, 47000, 50000])
        self.assertEqual(rows[0][:2], (TODAY, TODAY))

    def test_days_word(self):
        self.assertEqual([PS.days_word(n) for n in (1, 2, 4, 5, 0)], ["den", "dny", "dny", "dní", "dní"])


class HomePicks(unittest.TestCase):
    @staticmethod
    def row(slug, cat, save, usual=50000):
        return ({"verdict": "kup", "usual": usual, "save": save}, {"slug": slug, "species": "pes", "category": cat})

    def test_sorted_by_saving_max_two_per_category(self):
        rows = [self.row("a", "granule", 9000), self.row("b", "granule", 8000), self.row("c", "granule", 7000),
                self.row("d", "pelisky", 6000), self.row("e", "hracky", 5500), self.row("f", "hracky", 4000)]
        good, picks = PS.home_picks(rows)
        self.assertEqual(len(good), 5)                         # f saves under 10 %
        self.assertEqual([v["slug"] for _, v in picks], ["a", "b", "d", "e"])

    def test_fewer_than_four_shows_nothing(self):
        rows = [self.row(s, s, 9000) for s in "abc"]
        good, picks = PS.home_picks(rows)
        self.assertEqual((len(good), picks), (3, []))

    def test_card_shows_saving_badge(self):
        v = {"slug": "x", "title": "Granule", "img": "", "min_h": 42000, "u_min": None,
             "offers": [{"eligible": True, "shop": "s", "at": "2027-03-01T00:00:00Z"}]}
        html = build.card(v, {}, usual=50000)
        self.assertIn('<span class="deal-save">−80\u00a0Kč</span>', html)
        self.assertIn("obvykle <s>500\u00a0Kč</s>", html)
        self.assertNotIn("deal-save", build.card(v, {}))


if __name__ == "__main__":
    unittest.main()
