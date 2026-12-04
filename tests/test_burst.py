import os, sys, tempfile, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-burst-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import api
import burst as B
import compete as C
import engine as E


def slot_mass(cfg, slot):
    return sum(v['mass'] for k, v in cfg['parts'].items() if k == slot or k.startswith(slot + '_'))


def pair(a, b, torque=None, seed=0, time=20):
    ca, cb = B.bey_cfg(a), B.bey_cfg(b)
    if torque is not None:
        ca['burst']['torque'] = cb['burst']['torque'] = torque
    return B.simulate(dict(beys=[dict(cfg=ca, folder='.', launch=dict(rpm=7000)), dict(cfg=cb, folder='.', launch=dict(rpm=7000))], time=time, quality='fast', seed=seed))


class Catalog(unittest.TestCase):
    def test_every_bey_builds_with_published_mass(self):
        R = B.raw()
        self.assertGreater(len(R['beys']), 900)
        self.assertEqual({b['generation'] for b in R['beys']}, set(B.GENS))
        for b in R['beys'][::15]:
            cfg = B.bey_cfg(B.bey_id(b))
            s = E.stats(E.load_bey(cfg))
            self.assertTrue(25 < s['M'] < 90, (b['name'], s['M']))
            self.assertEqual(cfg['rules'], 'burst')
            self.assertTrue(set(cfg['burst']['layer']) <= set(cfg['parts']))
            self.assertNotIn('driver', cfg['burst']['layer'])

    def test_part_weights_and_lookup(self):
        x = B.find('driver', "Xtreme'", 'Takara Tomy')
        self.assertEqual(x['kind'], 'Driver')
        self.assertIsNotNone(B.find('chip', 'Dragon 1'))
        cfg = B.bey_cfg('burst-valkyrie-wing-accel')
        self.assertAlmostEqual(slot_mass(cfg, 'driver'), B.find('driver', 'Accel')['weight_g'], places=2)

    def test_dash_driver_locks_harder(self):
        plain = B.burst_lock('God', dict(driver=dict(name='Xtreme')), ['layer'])
        dash = B.burst_lock('God', dict(driver=dict(name="Xtreme'")), ['layer'])
        self.assertGreater(dash['torque'], plain['torque'])


class Physics(unittest.TestCase):
    def test_weak_lock_bursts_and_is_scored(self):
        r = pair('burst-valkyrie-wing-accel', 'burst-spriggan-spread-fusion', torque=5, seed=1)
        self.assertTrue(any(x['burst_t'] is not None for x in r['burst']), r['burst'])
        hows = {e['how'] for e in r['eliminations']}
        self.assertIn('burst', hows)
        if r['winner'] is not None and r['eliminations'][-1]['how'] == 'burst':
            self.assertEqual(r['finish'], 'burst')

    def test_locked_layer_never_bursts(self):
        r = pair('burst-valkyrie-wing-accel', 'burst-spriggan-spread-fusion', torque=1e6, seed=1)
        self.assertTrue(all(x['burst_t'] is None and x['clicks'] == 0 for x in r['burst']))
        self.assertNotIn('burst', {e['how'] for e in r['eliminations']})

    def test_metal_beys_have_no_lock(self):
        cfg = api.catalog_cfg(api.catalog_beys('pegasus', 'metal')[0]['id'])
        self.assertNotIn('burst', cfg)
        r = B.simulate(dict(beys=[dict(cfg=cfg, folder='.', launch=dict(rpm=6000))], time=1, quality='fast'))
        self.assertEqual(r['burst'], [])

    def test_relabel_uses_burst_time(self):
        out = dict(winner=1, finish='spin-out', eliminations=[dict(bey=0, how='spin-out', t=4.58)], burst=[dict(bey=0, burst_t=4.584)])
        B.relabel(out)
        self.assertEqual(out['finish'], 'burst')
        self.assertEqual(out['eliminations'][0], dict(bey=0, how='burst', t=4.584))


class Modes(unittest.TestCase):
    def test_wiki_modes_and_hit_trigger(self):
        cat = {p['name']: p for p in B.parts_catalog()}
        self.assertEqual(cat['Hell Salamander']['modes']['layer defense'], {'layer_contacts': {'params': {'shape': 'round', 'count': 10}}})
        self.assertEqual(cat['Gatling']['triggers'][0]['when'], 'impact_above')
        b = next(x for x in B.raw()['beys'] if 'Gatling' in x['name'])
        c = B.bey_cfg(B.bey_id(b))
        self.assertIn('blade consecutive hit', c['modes'])
        self.assertEqual(c['parts']['blade_contacts']['params']['shape'], 'round')
        for seed in range(1, 7):
            r = B.simulate(dict(beys=[dict(cfg=c, folder='.', launch=dict(rpm=8000)), dict(cfg=B.bey_cfg('burst-spriggan-spread-fusion'), folder='.', launch=dict(rpm=8000))],
                                time=6, quality='fast', seed=seed))
            ev = [e for e in r['mode_events'] if e['bey'] == 0]
            hard = [i for i in r['impacts'] if i['peak'] >= 25]
            self.assertEqual(bool(ev), bool(hard))
            if hard:
                break
        self.assertTrue(hard, 'no hit of 25 N or more in six seeded battles')
        self.assertEqual([e['to'] for e in ev], ['blade consecutive hit'])
        self.assertTrue(any(abs(i['t'] - ev[0]['t']) < .02 and i['peak'] >= 25 for i in r['impacts']))

    def test_slingshock_names_alone_give_no_modes(self):
        self.assertEqual(next(p for p in B.parts_catalog() if p['name'] == 'Accel-S (Hasbro)' or p['name'] == 'Accel-S')['modes'], {})


class App(unittest.TestCase):
    def test_create_swap_and_legality(self):
        b = api.create_from_catalog('burst-valkyrie-wing-accel')
        self.assertEqual(b['cfg']['system'], 'burst')
        d = next(p for p in api.catalog_parts('driver') if p['system'] == 'burst' and p['name'] == 'Xtreme')
        b2 = api.swap_part(b['id'], 'driver', d['name'])
        self.assertAlmostEqual(slot_mass(b2['cfg'], 'driver'), d['weight'], places=2)
        self.assertEqual(b2['cfg']['burst']['layer'], ['layer', 'layer_contacts'])
        with self.assertRaises(ValueError):
            api.swap_part(b['id'], 'wheel', 'Storm')
        L = C.legality([b['id']], 'wbo-burst')
        self.assertEqual([v['rule'] for v in L['beys'][0]['violations']], [])
        self.assertEqual(C.legality([b['id']], 'wbo')['beys'][0]['violations'][0]['rule'], 'system')

    def test_combo_alternative_brings_its_sub_parts(self):
        v = api.create_from_catalog('burst-valkyrie-wing-accel')
        s = api.create_from_catalog('burst-spriggan-spread-fusion')['cfg']
        alt = dict(s['parts']['layer'], replace=True, label='Spriggan layer', **{'with': {n: x for n, x in s['parts'].items() if n.startswith('layer_')}})
        r = api.combos(dict(bey=v['id'], alternatives={'layer': [alt]}, n=1, time=2, quality='fast'))
        c = r['rows'][0]['cfg']
        self.assertEqual(c['parts']['layer_contacts']['params'], s['parts']['layer_contacts']['params'])
        self.assertEqual(c['burst']['layer'], ['layer', 'layer_contacts'])

    def test_formats_filter_parts(self):
        std = C.pool_entries('all', C.get_ruleset('wbo-burst'))[0]
        classic = C.pool_entries('all', C.get_ruleset('wbo-burst-classic'))[0]
        self.assertGreater(len(std), len(classic))
        self.assertTrue(all(e['system'] == 'burst' for e in classic))
        self.assertEqual(C.get_ruleset('wbo-burst')['points']['burst'], 2)
        tk = C.pool_entries('all', C.get_ruleset('burst-takara-only'))[0]
        hb = C.pool_entries('all', C.get_ruleset('burst-hasbro-only'))[0]
        self.assertTrue(tk and hb)
        self.assertEqual({e['release'] for e in tk}, {'takara'})
        self.assertEqual({e['release'] for e in hb}, {'hasbro'})
        self.assertLessEqual(len(tk) + len(hb), len(std))


if __name__ == '__main__':
    unittest.main()
