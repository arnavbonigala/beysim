import os, sys, tempfile, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-x-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import api
import compete as C
import engine as E
import stadium as S
import launcher as L
import xseries as X


def by_name(n):
    return X.bey_id(next(b for b in X.raw()['beys'] if b['name'] == n))


class Catalog(unittest.TestCase):
    def test_every_bey_builds(self):
        R = X.raw()
        self.assertGreater(len(R['beys']), 250)
        for b in R['beys'][::10]:
            cfg = X.bey_cfg(X.bey_id(b))
            s = E.stats(E.load_bey(cfg))
            self.assertTrue(25 < s['M'] < 80, (b['name'], s['M']))
            self.assertEqual(cfg['system'], 'x')
            self.assertNotIn('bit', cfg['burst']['layer'])
            self.assertNotIn('ratchet', cfg['burst']['layer'])

    def test_ratchet_code_sets_shape(self):
        p = X.find('ratchet', '4-60')
        parts, tr, _ = X.part_parts('ratchet', p, '4-60', 3)
        self.assertEqual(tr, dict(protrusions=4, height_mm=6.0))
        self.assertEqual(parts['ratchet']['params']['wings'], 4)

    def test_blade_traits(self):
        self.assertEqual(X.blade_traits(X.find('blade', 'AeroPegasus'), 3), dict(contacts=3, upper=True))
        self.assertEqual(X.blade_traits(X.find('blade', 'Bumblebee'), 3)['like'], 'KnightShield')

    def test_bit_traits(self):
        self.assertEqual(X.bit_traits(X.find('bit', 'Ball'), 'Ball')['tip'], 'ball')
        self.assertEqual(X.bit_traits(X.find('bit', 'Accel'), 'Accel')['tip'], 'flat')


class Stadium(unittest.TestCase):
    def test_placed_pockets_and_zones(self):
        s = S.resolve('xtreme')
        self.assertEqual(S.pocket_list(s), [(270.0, 60.0), (210.0, 38.0), (330.0, 38.0)])
        self.assertEqual(X.exit_zone(s, 0, -1), 'xtreme')
        self.assertEqual(X.exit_zone(s, -1, -.6), 'over')
        self.assertIn('rail', {f['type'] for f in S.features(s)})

    def test_relabel_xtreme_exit(self):
        s = S.resolve('xtreme')
        out = dict(winner=1, finish='ring-out', eliminations=[dict(bey=0, how='ring-out', t=1.0)], series=dict(t=[0.0, 1.0], x=[[0, 0], [0, 0]], y=[[0, -190], [0, 0]]))
        X.relabel(out, s)
        self.assertEqual(out['finish'], 'xtreme')


class Physics(unittest.TestCase):
    def test_rail_drives_bey_and_holds_it_in(self):
        a, d = X.bey_cfg(by_name('DranBuster 1-60A')), X.bey_cfg(by_name('DracielShield 7-60D'))
        r = X.simulate(dict(beys=[dict(cfg=a, folder='.', launch=dict(rpm=8000)), dict(cfg=d, folder='.', launch=dict(rpm=8000))], time=0.7, quality='fast', seed=6, stadium='xtreme'))
        x = r['xdash'][0]
        self.assertGreater(x['rail_s'], 0.05)
        self.assertLess(x['peak_speed'], 2.5)
        self.assertLess(max(r['series']['r'][0]), 165)

    def test_trans_bit_switches_once_per_dash(self):
        c = X.bey_cfg(X.bey_id(next(b for b in X.raw()['beys'] if 'Trans' in b['parts'].get('Bit', ''))))
        d = X.bey_cfg(by_name('DracielShield 7-60D'))
        r = X.simulate(dict(beys=[dict(cfg=c, folder='.', launch=dict(rpm=8000, speed=1.0, aim=75)), dict(cfg=d, folder='.', launch=dict(rpm=8000))],
                            time=1, quality='fast', seed=1, stadium='xtreme'))
        ev = [e for e in r['mode_events'] if e['bey'] == 0]
        self.assertGreater(len(ev), 0)
        self.assertTrue(all(b['t'] - a['t'] >= .1 for a, b in zip(ev, ev[1:])))
        self.assertEqual(ev[0]['to'], 'bit low')

    def test_operate_modes_from_wiki(self):
        p = next(p for p in X.parts_catalog() if p['name'] == 'Operate')
        self.assertEqual({k: v['bit']['params']['shape'] for k, v in p['modes'].items()}, {'bit attack': 'flat', 'bit defense': 'ball'})

    def test_no_rail_no_dash(self):
        cfg = X.bey_cfg(by_name('DranBuster 1-60A'))
        r = X.simulate(dict(beys=[dict(cfg=cfg, folder='.', launch=dict(rpm=8000))], time=1, quality='fast', seed=0, stadium='classic'))
        self.assertEqual(r['xdash'], [])


class Launchers(unittest.TestCase):
    def test_winder_length_orders_launch_speed(self):
        Iz = E.stats(E.load_bey(X.bey_cfg(by_name('DranBuster 1-60A'))))['Iz']
        rpm = [L.launch_rpm(k, Iz) for k in ('entry_launcher_x', 'winder_launcher_x', 'winder_launcher_x_long', 'string_launcher_x')]
        self.assertEqual(rpm, sorted(rpm))
        self.assertEqual(L.LAUNCHERS['string_launcher_l_x']['spins'], ['left'])


class Combos(unittest.TestCase):
    def test_part_name_combos_pick_the_right_system(self):
        x = C.resolve(dict(blade='DranSword', ratchet='3-60', bit='Ball'))
        self.assertEqual((x['system'], x['cfg']['parts']['bit']['label']), ('x', 'Ball'))
        self.assertEqual(C.legality([dict(blade='DranSword', ratchet='3-60', bit='Ball')], 'wbo-x')['beys'][0]['violations'], [])
        b = C.resolve(dict(layer='Valkyrie', disc='Wing', driver='Xtreme'))
        self.assertEqual(b['system'], 'burst')

    def test_ambiguous_stock_name_lists_candidates(self):
        with self.assertRaises(KeyError) as e:
            api.swap_cfg(X.bey_cfg(by_name('DranBuster 1-60A')), 'ratchet', '3-')
        self.assertIn('Did you mean', str(e.exception))


class App(unittest.TestCase):
    def test_create_swap_and_legality(self):
        b = api.create_from_catalog(by_name('DranBuster 1-60A'))
        self.assertEqual(b['cfg']['system'], 'x')
        b2 = api.swap_part(b['id'], 'bit', 'Ball')
        self.assertEqual(b2['cfg']['parts']['bit']['label'], 'Ball')
        self.assertIn('bit_gear', b2['cfg']['parts'])
        self.assertEqual(C.legality([b['id']], 'wbo-x')['beys'][0]['violations'], [])
        self.assertEqual(C.legality([b['id']], 'wbo-burst')['beys'][0]['violations'][0]['rule'], 'system')
        self.assertEqual(C.get_ruleset('wbo-x')['points']['xtreme'], 3)


if __name__ == '__main__':
    unittest.main()
