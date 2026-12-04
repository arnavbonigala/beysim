import io, os, sys, tempfile, time, unittest
from pathlib import Path

os.environ['BEYSIM_HOME'] = tempfile.mkdtemp(prefix='beysim-link-')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import numpy as np
import trimesh
from PIL import Image

import api
import engine as E
import livelink
import server


def wheel(r):
    m = trimesh.creation.cylinder(radius=r, height=6, sections=48)
    m.apply_translation([0, 0, 13])
    return m


class Look(unittest.TestCase):
    def test_colors_and_textures_survive_import(self):
        d = Path(tempfile.mkdtemp())
        w = wheel(20)
        w.visual.face_colors = np.where((w.triangles_center[:, 0] > 0)[:, None], [220, 40, 40, 255], [40, 40, 220, 255])
        t = trimesh.creation.cylinder(radius=5, height=10, sections=24)
        t.visual = trimesh.visual.TextureVisuals(uv=np.random.rand(len(t.vertices), 2), image=Image.new('RGB', (4, 4), (10, 200, 30)))
        trimesh.Scene({'wheel': w, 'tip': t}).export(d / 'combo.glb')
        trimesh.creation.box((4, 4, 4)).export(d / 'plain.stl')
        b = api.import_paths([d / 'combo.glb'], 'Look')
        b = api.add_file(b['id'], 'plain.stl', (d / 'plain.stl').read_bytes())
        self.assertEqual({k: Path(v['file']).suffix for k, v in b['cfg']['parts'].items()}, dict(combo_tip='.glb', combo_wheel='.glb', plain='.stl'))
        g = trimesh.load(io.BytesIO(server.bey_glb(b['id'])), file_type='glb')
        self.assertEqual({k: v.visual.kind for k, v in g.geometry.items()}, dict(combo_tip='texture', combo_wheel='vertex', plain=None))


class Link(unittest.TestCase):
    def test_save_reimports_checks_and_battles_previous(self):
        exp = Path(tempfile.mkdtemp())
        wheel(20).export(exp / 'wheel.stl')
        b = api.import_paths([exp / 'wheel.stl'], 'Linked')
        bid = b['id']
        livelink.link(bid, exp, n=2)
        livelink.poll()
        self.assertEqual(livelink.status(bid)['events'], [])
        time.sleep(1.1)
        wheel(22).export(exp / 'wheel.stl')
        time.sleep(1.2)
        livelink.poll()
        ev = livelink.status(bid)['events'][-1]
        self.assertNotIn('error', ev)
        self.assertEqual([p['part'] for p in ev['parts']], ['wheel'])
        self.assertAlmostEqual(ev['check']['diameter'], 44, delta=.2)
        cfg = E.read_cfg(api.folder(bid))
        self.assertEqual(cfg['parts']['wheel']['file'], ev['parts'][0]['file'])
        old = api.version(bid, ev['previous'])['cfg']
        self.assertTrue((api.folder(bid) / old['parts']['wheel']['file']).exists())
        self.assertAlmostEqual(api.diff_versions(bid, ev['previous'], ev['version'])['stats']['diameter']['delta'], 4, delta=.2)
        j = api.wait(ev['job'], 300)
        self.assertEqual(j['state'], 'done', j.get('error'))
        self.assertEqual(j['result']['summary']['battles'], 2)
        self.assertEqual([x['name'] for x in j['result']['summary']['beys']], ['Linked (Live link: wheel.stl)', 'Linked (Before live link)'])
        time.sleep(1.1)
        trimesh.creation.box((3, 3, 3)).export(exp / 'extra.stl')
        time.sleep(1.2)
        livelink.poll()
        self.assertEqual(livelink.status(bid)['events'][-1]['added'], ['extra'])
        stray = api.folder(bid) / 'wheel-0123abcd.stl'
        stray.write_bytes(b'x')
        self.assertEqual(livelink.prune(api.folder(bid)), ['wheel-0123abcd.stl'])
        self.assertTrue((api.folder(bid) / old['parts']['wheel']['file']).exists())
        livelink.unlink(bid)
        self.assertIsNone(livelink.status(bid)['link'])

    def test_revisions_defaults_to_previous_differing_version(self):
        b = api.create_bey('revs', preset='stock-attack')
        api.snapshot(b['id'], 'start')
        cfg = b['cfg']
        cfg['parts'][next(iter(cfg['parts']))]['material'] = 'tungsten'
        api.save_bey(b['id'], cfg)
        r = api.revisions(dict(bey=b['id'], n=2, time=10))
        self.assertEqual(r['versions']['new'], 'current')
        self.assertEqual(r['summary']['beys'][0]['name'], 'revs (current)')
        with self.assertRaises(ValueError):
            api.revisions(dict(bey=b['id'], a=r['versions']['old'], b=r['versions']['old']))


if __name__ == '__main__':
    unittest.main()
