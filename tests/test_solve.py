import os, sys, tempfile, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-solve-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import api


class Solve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = api.create_bey('solve', preset='stock-attack')
        cfg = b['cfg']
        cfg['variables'] = {'R': 19.0, 'E': '=R+1'}
        cfg['parts']['wheel']['params']['r_out'] = '=R'
        api.save_bey(b['id'], cfg)
        cls.bid = b['id']

    def test_hits_target_inside_range(self):
        r = api.solve_variable(self.bid, 'R', 'diameter', 44.0)
        self.assertTrue(r['bracketed'])
        self.assertAlmostEqual(r['achieved'], 44.0, places=2)
        self.assertTrue(r['lo'] <= r['value'] <= r['hi'])

    def test_unreachable_target_reports_samples(self):
        r = api.solve_variable(self.bid, 'R', 'diameter', 500.0)
        self.assertFalse(r['bracketed'])
        self.assertEqual(len(r['samples']), 9)

    def test_rejects_expressions_and_unknown_measures(self):
        with self.assertRaises(ValueError):
            api.solve_variable(self.bid, 'E', 'diameter', 44.0)
        with self.assertRaises(ValueError):
            api.solve_variable(self.bid, 'R', 'colour', 1)


if __name__ == '__main__':
    unittest.main()
