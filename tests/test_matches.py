import os, sys, tempfile, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-match-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import api
import matches as MT


class Matches(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = api.create_bey('ma', preset='stock-attack')['id']
        cls.b = api.create_bey('mb', preset='stock-stamina')['id']

    def setUp(self):
        for m in MT.list_matches():
            MT.delete_match(m['id'])

    def test_log_validates(self):
        for bad in (dict(a=self.a, b=self.b, wins={}), dict(a=self.a, b=self.b, wins=dict(a={'kaboom': 1})),
                    dict(a=self.a, b=self.b, wins=dict(a={'burst': -1})), dict(a='nope', b=self.b, wins=dict(a={'burst': 1}))):
            with self.assertRaises((ValueError, KeyError)):
                MT.log_match(bad)
        self.assertEqual(MT.list_matches(), [])

    def test_matchups_pool_in_either_order_and_compare(self):
        MT.log_match(dict(a=self.a, b=self.b, wins=dict(a={'ring-out': 3}, b={'spin': 1})))
        MT.log_match(dict(a=self.b, b=self.a, wins=dict(a={'spin': 1}, b={'burst': 1}), draws=2))
        g = MT._groups()
        self.assertEqual(len(g), 1)
        g = g[0]
        first = g['a'] == self.a
        wa, wb = (g['wa'], g['wb']) if first else (g['wb'], g['wa'])
        self.assertEqual((wa['ring-out'], wa['burst'], wb['spin'], g['draws']), (3, 1, 2, 2))
        r = MT.compare(dict(n=2, time=10))
        row = r['rows'][0]
        self.assertEqual(row['rounds'], 8)
        self.assertEqual(row['sim_battles'], 2)
        self.assertAlmostEqual(row['real_win_rate'], (5 if first else 3) / 8, places=3)
        lo, hi = row['interval']
        self.assertTrue(0 <= lo <= row['real_win_rate'] <= hi <= 1)

    def test_wilson(self):
        self.assertEqual(MT._wilson(0, 10)[0], 0)
        lo, hi = MT._wilson(5, 10)
        self.assertAlmostEqual(lo + hi, 1, places=2)

    def test_grip_fit_needs_one_stadium(self):
        MT.log_match(dict(a=self.a, b=self.b, wins=dict(a={'spin': 1})))
        MT.log_match(dict(a=self.a, b=self.b, stadium='bb10', wins=dict(a={'spin': 1})))
        with self.assertRaises(ValueError):
            MT.fit(dict(fit=['grip'], n=1))


if __name__ == '__main__':
    unittest.main()
