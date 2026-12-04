import os, random, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('BEYSIM_HOME', str(Path(tempfile.mkdtemp(prefix='beysim_compete_')) / 'home'))
sys.path.insert(0, str(ROOT / 'src'))

import numpy as np
import api
import compete as C

POOL = ['lightning-l-drago-100hf-bb-43', 'storm-pegasus-105rf-bb-28', 'earth-eagle-145wd-bb-47', 'flame-sagittario-c145s-bb-35', 'dark-wolf-df145fs-bb-29']


def fake_runner(calls, strong='earth-eagle-145wd-bb-47'):
    def run(jobs, progress=None):
        calls.append(len(jobs))
        out = []
        for j in jobs:
            names = [b['name'] for b in j['beys']]
            ids = [C.resolve(n)['id'] for n in names]
            w = ids.index(strong) if strong in ids else (0 if sorted(ids)[0] == ids[0] else 1)
            out.append(dict(winner=w, finish='ring-out' if j['seed'] % 2 else 'spin-out', time=1.0, hits=1, beys=names))
        return out
    return run


def synthetic(ids, wr):
    pairs = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a = round(wr[i][j] * 20)
            pairs.append(dict(a=ids[i], b=ids[j], games=20, draws=0, wins=dict(a=dict(over=0, spin=a, separation=0), b=dict(over=0, spin=20 - a, separation=0))))
    W = np.array([[wr[i][j] * 20 if i != j else 0 for j in range(len(ids))] for i in range(len(ids))])
    G = np.where(np.eye(len(ids)) == 1, 0, 20)
    th, _ = C.bradley_terry(W, G)
    return dict(ids=ids, names=ids, pairs=pairs, ratings=[dict(id=x, elo=1500 + 173.7 * t) for x, t in zip(ids, th)])


class Legality(unittest.TestCase):
    def test_duplicate_parts_and_banned_part(self):
        r = C.legality(['galaxy-pegasus-gb145ms-b-133', 'storm-pegasus-105rf-bb-28', 'storm-pegasis-100hf'], 'wbo')
        self.assertFalse(r['ok'])
        bad = r['beys'][0]['violations']
        self.assertEqual([(v['rule'], v['part']) for v in bad], [('banned_part', 'MS')])
        self.assertTrue(r['beys'][1]['ok'])
        dup = {(v['kind'], v['part']) for v in r['deck_violations'] if v['rule'] == 'duplicate'}
        self.assertIn(('ring', 'Pegasus I'), dup)
        self.assertIn(('wheel', 'Storm'), dup)
        self.assertTrue(C.legality(['lightning-l-drago-100hf-bb-43', 'storm-pegasus-105rf-bb-28', 'earth-eagle-145wd-bb-47'], 'wbo')['ok'])

    def test_retool_is_a_separate_part_and_combo_ban(self):
        r = C.legality(['scythe-kronos-t125eds-bb-113', 'scythe-kronos-t125eds-b-150'], 'wbo-limited')
        self.assertTrue(all(any(v['rule'] == 'banned_part' for v in b['violations']) for b in r['beys']))
        self.assertNotIn('wheel', {v.get('kind') for v in r['deck_violations']})
        v = C.legality([{'wheel': 'Diablo', 'ring': 'Nemesis A', 'track': 'BD145', 'tip': 'RF'}], 'wbo-4d')['beys'][0]['violations']
        self.assertEqual([x['rule'] for x in v], ['banned_combo'])


class Rulesets(unittest.TestCase):
    def test_custom_ruleset_validates_and_rejects_bad_fields(self):
        spec = dict(id='house', label='House rules', points=dict(over=2, spin=1), match=dict(to=5), battle='counter', deck_size=3, duplicates='wheels_bottoms',
                    banned_parts=[dict(kind='wheel', name='Gravity')], releases=['takara'])
        R = C.save_ruleset(spec)
        self.assertEqual(R['points'], dict(over=2, spin=1, separation=0, burst=0, xtreme=0))
        self.assertEqual(C.get_ruleset('house')['match'], dict(to=5, sets=1))
        self.assertIn('house', [r['id'] for r in C.rulesets()])
        for bad in (dict(spec, colour='red'), dict(spec, battle='4on4'), dict(spec, points=dict(over=-1)), dict(spec, banned_parts=[dict(kind='spoiler', name='X')]),
                    dict(spec, match=dict(to=0)), {k: v for k, v in spec.items() if k != 'deck_size'}, dict(spec, battle='1on1')):
            with self.assertRaises(ValueError):
                C.validate(bad)
        with self.assertRaises(ValueError):
            C.save_ruleset(dict(spec, id='wbo'))
        C.delete_ruleset('house')


class MatchMath(unittest.TestCase):
    def test_dp_matches_monte_carlo(self):
        rng = random.Random(1)
        p = {('a1', 'b1'): .7, ('a2', 'b2'): .35, ('a3', 'b3'): .55, ('a1', 'b2'): .5, ('a2', 'b3'): .5, ('a3', 'b1'): .5}
        O = lambda a, b: [(2, 0, p[a, b] * .4), (1, 0, p[a, b] * .6), (0, 1, 1 - p[a, b])]
        A, B = ['a1', 'a2', 'a3'], ['b1', 'b2', 'b3']
        dp = C.seq_prob(A, B, 5, O)
        wins = 0
        for _ in range(40000):
            a = b = k = 0
            while a < 5 and b < 5:
                x, y, _ = rng.choices(O(A[k % 3], B[k % 3]), [q for *_, q in O(A[k % 3], B[k % 3])])[0]
                a, b, k = a + x, b + y, k + 1
            wins += a >= 5
        self.assertAlmostEqual(dp, wins / 40000, delta=.02)
        self.assertAlmostEqual(C.sets_prob(.6, 2), .6 ** 2 * (3 - 2 * .6), places=9)

    def test_bradley_terry_ranks_dominated_last(self):
        wr = [[0, .6, .7, .9], [.4, 0, .55, .85], [.3, .45, 0, .8], [.1, .15, .2, 0]]
        W = np.array(wr) * 10
        G = np.full((4, 4), 10) - np.eye(4, dtype=int) * 10
        th, se = C.bradley_terry(W, G)
        self.assertEqual(int(np.argmin(th)), 3)
        self.assertEqual(int(np.argmax(th)), 0)
        self.assertTrue((se > 0).all())
        self.assertEqual(C.tier_list([1800, 1790, 1500, 1200, 1190], 3), ['S', 'S', 'A', 'B', 'B'])

    def test_deck_builder_prefers_deck_that_beats_field(self):
        n = len(POOL)
        wr = [[.5] * n for _ in range(n)]
        for j in range(n):
            if j != 2:
                wr[2][j], wr[j][2] = .9, .1
        m = synthetic(POOL, wr)
        r = C.deck_build(dict(meta=m, ruleset='wbo', candidates=5, field_decks=4))
        self.assertIn('earth-eagle-145wd-bb-47', [b['id'] for b in r['rows'][0]['beys']])
        self.assertGreater(r['rows'][0]['expected'], r['rows'][-1]['expected'])
        self.assertTrue(all(0 <= x['expected'] <= 1 for x in r['rows']))


class MetaAndMatch(unittest.TestCase):
    def setUp(self):
        self.orig = C._battles

    def tearDown(self):
        C._battles = self.orig

    def test_meta_cache_makes_rerun_free(self):
        calls = []
        C._battles = fake_runner(calls)
        p = dict(pool=POOL[:4], n=2, time=5, seed=123)
        m = C.meta(p)
        self.assertEqual(sum(calls), 12)
        self.assertEqual(m['ratings'][0]['id'], 'earth-eagle-145wd-bb-47')
        self.assertEqual(m['ratings'][0]['tier'], 'S')
        self.assertEqual(len(m['matrix']), 4)
        self.assertEqual(m['finishes'][2]['wins']['over'] + m['finishes'][2]['wins']['spin'], 6)
        self.assertTrue(any(c['id'] == 'earth-eagle-145wd-bb-47' for c in m['counters']['lightning-l-drago-100hf-bb-43']))
        calls.clear()
        C._battles = lambda jobs, progress=None: self.fail('engine called on a cached rerun') if jobs else []
        m2 = C.meta(p)
        self.assertEqual(m2['cache']['sims'], 0)
        self.assertEqual(m2['matrix'], m['matrix'])
        C._battles = fake_runner(calls)
        C.meta(dict(p, pool=POOL[:5]))
        self.assertEqual(sum(calls), 8)

    def test_match_follows_3on3_order_and_points(self):
        C._battles = fake_runner([])
        r = C.match(dict(a=POOL[:3], b=POOL[3:5] + ['burn-phoenix-90wf'], ruleset='wbo-2pt-ko', time=5))
        self.assertEqual(r['winner'], 'b')
        self.assertGreaterEqual(r['score']['b'], 3)
        self.assertEqual([(l['winner'], l['result'], l['points']['b']) for l in r['log']], [('b', 'spin', 1), ('b', 'over', 2)])
        r = C.match(dict(a=POOL[:3], b=POOL[3:5] + ['burn-phoenix-90wf'], ruleset='wbo', to=5, time=5))
        self.assertEqual([l['a']['id'] for l in r['log']][:4], POOL[:3] + POOL[:1])
        self.assertEqual([l['winner'] for l in r['log']], ['b', 'b', 'a', 'b', 'b', 'a', 'b'])
        self.assertEqual(r['score'], dict(a=2, b=5))
        with self.assertRaises(ValueError):
            C.match(dict(a=['galaxy-pegasus-gb145ms-b-133'] + POOL[:2], b=POOL[2:5]))


if __name__ == '__main__':
    unittest.main()
