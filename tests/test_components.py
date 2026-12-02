import os, sys, tempfile, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-comp-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import api
import components as C


class Components(unittest.TestCase):
    def test_every_starter_builds(self):
        for k in C.STARTERS:
            b = api.create_bey('s ' + k, preset='stock-attack')
            cfg, info = C.insert(b['cfg'], 'body1', 'starter:' + k)
            api.save_bey(b['id'], cfg)
            r = api.cad_build(b['id'], 'body1')
            self.assertIsNone(r.get('error'), k)
            self.assertGreater(r['volume'], 100, k)
            self.assertEqual(set(info['variables_added']), set(C.STARTERS[k]['variables']))

    def test_insert_twice_renames_and_keeps_references(self):
        cfg = api.create_bey('twice', preset='stock-attack')['cfg']
        cfg, _ = C.insert(cfg, 'body1', 'starter:wheel')
        cfg, info = C.insert(cfg, 'body1', 'starter:wheel')
        names = [f['name'] for f in cfg['parts']['body1']['features']]
        self.assertEqual(len(names), len(set(names)))
        pat = cfg['parts']['body1']['features'][-2]
        self.assertEqual((pat['name'], pat['of']), ('Blades 2', 'Blade body 2'))
        self.assertEqual(info['variables_added'], {})

    def test_save_list_delete(self):
        feats = C.get_component('starter:disc')['features']
        r = C.save_component('My disc', feats, dict(disc_r=9.0, disc_h=2.0, unused=1.0))
        self.assertEqual(r['variables'], dict(disc_r=9.0, disc_h=2.0))
        self.assertIn('saved:my-disc', [c['id'] for c in C.list_components()])
        C.delete_component('saved:my-disc')
        self.assertNotIn('saved:my-disc', [c['id'] for c in C.list_components()])
        with self.assertRaises(ValueError):
            C.save_component('bad/name', feats)


if __name__ == '__main__':
    unittest.main()
