import io, json, mimetypes, secrets, shutil, sys, threading, traceback, uuid, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
import trimesh
import api
import components as CO
import designs
import engine as E
import livelink
import matches
import session

GUI = Path(__file__).resolve().parents[1] / 'gui'
TOKEN = secrets.token_urlsafe(16)
UPLOADS = api.HOME / '_uploads'


def bey_glb(bid):
    b = E.load_bey(api.folder(bid))
    scene = trimesh.Scene()
    for p in b['parts']:
        m = p['mesh']
        scene.add_geometry(m if len(m.faces) <= 400000 and designs.has_look(m) else E.light(m, 60000), node_name=p['name'], geom_name=p['name'])
    return scene.export(file_type='glb')


class H(BaseHTTPRequestHandler):
    server_version = 'beysim'

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json', headers=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def json_body(self):
        b = self.body()
        return json.loads(b) if b else {}

    def ok_host(self):
        host = (self.headers.get('Host') or '').split(':')[0]
        return host in ('127.0.0.1', 'localhost')

    def route(self, method):
        if not self.ok_host():
            return self.send(403, dict(error='bad host'))
        u = urlparse(self.path)
        parts = [unquote(x) for x in u.path.strip('/').split('/') if x]
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not parts or parts[0] != 'api':
            if method != 'GET':
                return self.send(405, dict(error='method not allowed'))
            return self.static(parts)
        if self.headers.get('X-Token') != TOKEN:
            return self.send(401, dict(error='missing or wrong token'))
        try:
            r = self.api(method, parts[1:], q)
            if isinstance(r, tuple):
                return self.send(200, *r)
            return self.send(200, r)
        except KeyError as e:
            return self.send(404, dict(error=str(e).strip("'")))
        except PermissionError as e:
            return self.send(403, dict(error=str(e)))
        except (ValueError, FileNotFoundError, RuntimeError) as e:
            return self.send(400, dict(error=str(e)))
        except Exception as e:
            traceback.print_exc()
            session.log_exception(f'{method} {u.path}', e)
            return self.send(500, dict(error=f'{type(e).__name__}: {e}'))

    def static(self, parts):
        rel = '/'.join(parts) or 'index.html'
        f = (GUI / rel).resolve()
        if GUI.resolve() not in f.parents and f != GUI.resolve() or not f.is_file():
            f = GUI / 'index.html'
        data = f.read_bytes()
        if f.name == 'index.html':
            data = data.replace(b'__TOKEN__', TOKEN.encode())
        ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
        if f.suffix == '.js':
            ctype = 'text/javascript'
        self.send(200, data, ctype)

    def basics(self, m, p, q):
        host = self.server.server_address[0]
        b = self.json_body() if m in ('POST', 'PUT') else {}
        if p == ['recovery'] and m == 'GET':
            return api.recovery()
        if p == ['recovery', 'recover'] and m == 'POST':
            return api.recover(b.get('items'))
        if p == ['recovery', 'discard'] and m == 'POST':
            return api.discard_recovery(b.get('items'))
        if p == ['drafts'] and m == 'GET':
            return api.drafts()
        if len(p) == 2 and p[0] == 'drafts' and m in ('PUT', 'POST'):
            return api.save_draft(p[1], b.get('data'))
        if len(p) == 2 and p[0] == 'drafts' and m == 'DELETE':
            return api.save_draft(p[1], None)
        if len(p) == 3 and p[0] == 'jobs' and p[2] == 'rerun' and m == 'POST':
            return api.rerun_job(p[1])
        if p == ['logs']:
            return api.logs(int(q.get('n', 200)))
        if p == ['client-error'] and m == 'POST':
            return api.log_client_error(b)
        if p == ['prefs'] and m == 'GET':
            return api.prefs()
        if p == ['prefs'] and m in ('PUT', 'POST'):
            return api.set_prefs(b)
        if p == ['prefs', 'schema']:
            return api.prefs_schema()
        if p == ['prefs', 'reset'] and m == 'POST':
            return api.reset_prefs(b.get('section'))
        if p == ['console', 'exec'] and m == 'POST':
            return api.console_exec(b.get('code', ''), b.get('session', 'default'), host)
        if p == ['console', 'complete'] and m == 'POST':
            return api.console_complete(b.get('text', ''), b.get('session', 'default'), host)
        if p == ['console', 'reset'] and m == 'POST':
            return api.console_reset(b.get('session', 'default'))
        if p == ['scripts'] and m == 'GET':
            return api.list_scripts()
        if len(p) == 2 and p[0] == 'scripts' and m == 'GET':
            return api.get_script(p[1])
        if len(p) == 2 and p[0] == 'scripts' and m in ('PUT', 'POST'):
            return api.save_script(p[1], b.get('code'))
        if len(p) == 2 and p[0] == 'scripts' and m == 'DELETE':
            return api.delete_script(p[1])
        if len(p) == 3 and p[0] == 'scripts' and p[2] == 'run' and m == 'POST':
            return api.run_script(p[1], b.get('session', 'scripts'), host)
        raise KeyError(f'no route {m} /api/{"/".join(p)}')

    def api(self, m, p, q):
        if p and (p[0] in ('recovery', 'drafts', 'logs', 'client-error', 'prefs', 'console', 'scripts') or p[0] == 'jobs' and p[-1] == 'rerun'):
            return self.basics(m, p, q)
        if p == ['library']:
            return api.library()
        if p == ['launchers']:
            return api.launchers()
        if p == ['components'] and m == 'GET':
            return CO.list_components()
        if p == ['components'] and m == 'POST':
            b = self.json_body()
            return CO.save_component(b.get('name'), b.get('features') or [], b.get('variables'))
        if len(p) == 2 and p[0] == 'components' and m == 'GET':
            return CO.get_component(p[1])
        if len(p) == 2 and p[0] == 'components' and m == 'DELETE':
            return CO.delete_component(p[1])
        if p == ['beys'] and m == 'GET':
            return api.list_beys()
        if p == ['beys'] and m == 'POST':
            b = self.json_body()
            return api.create_bey(b['name'], b.get('preset'), b.get('copy_from'))
        if len(p) >= 2 and p[0] == 'beys':
            bid = p[1]
            if '/' in bid or '\\' in bid or bid.startswith('.'):
                raise KeyError('bad id')
            rest = p[2:]
            if not rest and m == 'GET':
                return api.get_bey(bid)
            if not rest and m == 'PUT':
                return api.save_bey(bid, self.json_body()['cfg'])
            if not rest and m == 'DELETE':
                return api.delete_bey(bid)
            if rest == ['files'] and m == 'POST':
                return api.add_file(bid, q['name'], self.body())
            if rest == ['swap'] and m == 'POST':
                b = self.json_body()
                return api.swap_part(bid, b['kind'], b['name'])
            if rest == ['collision.glb']:
                return api.collision_glb(bid), 'model/gltf-binary'
            if len(rest) == 2 and rest[0] == 'profile':
                return api.part_profile(bid, rest[1])
            if rest == ['properties']:
                return api.properties(bid)
            if rest == ['cad'] and m == 'POST':
                b = self.json_body()
                return api.cad_build(bid, b['part'], b.get('features'), b.get('rollback'), int(b.get('faces', 60000)))
            if rest == ['model.step']:
                return api.step_data(bid, q.get('part'))[0], 'application/step', {'Content-Disposition': f'attachment; filename="{bid}{"-" + q["part"] if q.get("part") else ""}.step"'}
            if rest == ['interference']:
                return api.interference(bid, float(q.get('tolerance', .15)))
            if rest == ['model.glb']:
                return bey_glb(bid), 'model/gltf-binary'
            if rest == ['check'] and m == 'GET':
                return api.check(bid, rules=q.get('rules'))
            if rest == ['components'] and m == 'POST':
                b = self.json_body()
                cfg, info = CO.insert(E.read_cfg(api.folder(bid)), b["part"], b["id"])
                api.save_bey(bid, cfg)
                return dict(info, bey=api.get_bey(bid))
            if len(rest) == 2 and rest[0] == 'reshape' and m == 'POST':
                b = self.json_body()
                return api.reshape_as_features(bid, rest[1], cfg=b.get('cfg'), save=False)
            if rest == ['solve'] and m == 'POST':
                b = self.json_body()
                return api.solve_variable(bid, b['var'], b['measure'], b['target'], b.get('lo'), b.get('hi'), cfg=b.get('cfg'))
            if rest == ['check'] and m == 'POST':
                b = self.json_body()
                return api.check(bid, cfg=b.get('cfg'), rules=b.get('rules'))
            if rest == ['report'] and m == 'POST':
                b = self.json_body()
                return api.report(bid, dict(jobs=b.get('jobs'), images=b.get('images'), rules=b.get('rules'))).encode(), 'text/html; charset=utf-8', {'Content-Disposition': f'attachment; filename="{bid}-report.html"'}
            if rest == ['pack'] and m in ('GET', 'POST'):
                return api.pack(bid, self.json_body().get('thumbnail') if m == 'POST' else None), 'application/zip', {'Content-Disposition': f'attachment; filename="{bid}.bey"'}
            if rest == ['export.zip']:
                return api.export_zip(bid, q.get('orient', '1') == '1'), 'application/zip'
            if rest == ['fea'] and m == 'POST':
                return api.start_job('fea', dict(self.json_body(), bey=bid))
            if rest == ['orient']:
                return api.orient(bid, q.get('part'), q.get('process'), int(q.get('n', 160)), int(q.get('top', 5)))
            if rest == ['manufacture']:
                return api.manufacture_plan(bid, q.get('process'), float(q['stock']) if q.get('stock') else None, q.get('part'))
            if rest == ['manufacture', 'preview']:
                return api.manufacture_preview(bid, q['part'], q.get('process'), int(q.get('candidate', 0)), float(q['stock']) if q.get('stock') else None)
            if rest == ['manufacture.zip']:
                return (api.manufacture_pack(bid, q.get('process'), float(q['stock']) if q.get('stock') else None, q.get('fea', '1') == '1', q.get('quality', 'fast'), q.get('job')),
                        'application/zip', {'Content-Disposition': f'attachment; filename="{bid}-manufacture.zip"'})
            if rest == ['wear'] and m == 'POST':
                return api.start_job('wear', dict(self.json_body(), bey=bid))
            if rest == ['wear', 'apply'] and m == 'POST':
                bb = self.json_body()
                return api.apply_wear(bid, {k: v for k, v in bb.items() if k != 'name'}, bb.get('name'))
            if rest == ['durability'] and m == 'GET':
                return api.durability(bid, float(q['force']) if q.get('force') else None, q.get('job'), q.get('k'))
            if rest == ['balance'] and m == 'GET':
                return api.balance(bid)
            if rest == ['balance'] and m == 'POST':
                return api.apply_balance(bid, self.json_body().get('index'))
            if rest == ['versions'] and m == 'GET':
                return api.versions(bid)
            if rest == ['versions'] and m == 'POST':
                return api.snapshot(bid, self.json_body().get('note', ''))
            if len(rest) == 2 and rest[0] == 'versions' and m == 'GET':
                return api.version(bid, rest[1])
            if len(rest) == 3 and rest[0] == 'versions' and rest[2] == 'restore' and m == 'POST':
                return api.restore_version(bid, rest[1])
            if rest == ['link'] and m == 'GET':
                return livelink.status(bid)
            if rest == ['link'] and m == 'POST':
                b = self.json_body()
                return livelink.link(bid, b['dir'], b.get('map'), b.get('n', 4))
            if rest == ['link'] and m == 'DELETE':
                return livelink.unlink(bid)
            if rest == ['link', 'sync'] and m == 'POST':
                return livelink.sync(bid)
            if rest == ['diff'] and m == 'GET':
                return api.diff_versions(bid, q.get('a'), q.get('b', 'current'))
        if p == ['cad', 'solve'] and m == 'POST':
            b = self.json_body()
            return api.cad_solve(b['sketch'], b.get('variables'))
        if p == ['stadiums'] and m == 'GET':
            return api.list_stadiums()
        if p == ['stadiums'] and m == 'POST':
            b = self.json_body()
            return api.save_stadium(b['name'], b['spec'])
        if len(p) == 3 and p[0] == 'stadiums' and p[2] == 'profile':
            return api.stadium_profile(p[1], q.get('grid', 64), q.get('samples', 121))
        if p == ['stadium', 'preview'] and m == 'POST':
            b = self.json_body()
            return api.stadium_profile(b.get('spec', b), b.get('grid', 64), b.get('samples', 121))
        if p == ['uploads'] and m == 'POST':
            name = Path(q['name']).name
            if q.get('media'):
                import calibrate_media as CM
                if Path(name).suffix.lower() not in CM.MEDIA_EXT:
                    raise ValueError(f'unsupported media type. Use {", ".join(sorted(CM.MEDIA_EXT))}')
                if int(self.headers.get('Content-Length') or 0) > CM.MAX_BYTES:
                    raise ValueError(f'media files are limited to {CM.MAX_BYTES >> 20} MB')
            d = UPLOADS / uuid.uuid4().hex[:12]
            d.mkdir(parents=True)
            (d / name).write_bytes(self.body())
            return dict(path=str(d / name), name=name)
        if p == ['import', 'files'] and m == 'POST':
            b = self.json_body()
            paths = [Path(x) for x in b['paths']]
            if any(UPLOADS.resolve() not in x.resolve().parents for x in paths):
                raise ValueError('import only uploaded files')
            try:
                return api.import_paths(paths, b.get('name'))
            finally:
                for x in paths:
                    shutil.rmtree(x.parent, ignore_errors=True)
        if p == ['unpack'] and m == 'POST':
            return api.unpack(self.body(), q.get('name'))
        if p == ['import', 'url'] and m == 'POST':
            b = self.json_body()
            return api.import_url(b['url'], b.get('name'), b.get('files'))
        if p == ['catalog', 'beys'] and m == 'GET':
            return api.catalog_beys(q.get('q', ''), q.get('system'))
        if p == ['catalog', 'beys'] and m == 'POST':
            b = self.json_body()
            return api.create_from_catalog(b['id'], b.get('name'))
        if p == ['compare'] and m == 'GET':
            return api.compare(q.get('ids', ''))
        if p == ['catalog', 'parts']:
            return api.catalog_parts(q.get('kind'), q.get('q', ''))
        if p == ['calibration']:
            return api.get_calibration()
        if p == ['matches'] and m == 'GET':
            return matches.list_matches()
        if p == ['matches'] and m == 'POST':
            return matches.log_match(self.json_body())
        if len(p) == 2 and p[0] == 'matches' and m == 'DELETE':
            return matches.delete_match(p[1])
        if p == ['calibration', 'reset'] and m == 'POST':
            return api.reset_calibration()
        if p == ['media', 'apply'] and m == 'POST':
            b = self.json_body()
            return api.media_apply(b['apply'], b.get('stadium'), b.get('name', 'calibrated'))
        if p == ['search']:
            return api.search_designs(q.get('q', 'beyblade'), int(q.get('limit', 24)), int(q.get('offset', 0)))
        if p == ['design']:
            return api.design_files(q['url'])
        if p and p[0] in ('rulesets', 'legality'):
            import compete
            return compete.http(m, p, q, self.json_body)
        if p == ['jobs'] and m == 'POST':
            b = self.json_body()
            return api.start_job(b['kind'], b['params'])
        if p == ['jobs'] and m == 'GET':
            return [api.job(j) | dict(result=None) for j in list(api.JOBS)][::-1]
        if len(p) >= 2 and p[0] == 'jobs':
            if p[1] not in api.JOBS:
                raise KeyError('no such job')
            if len(p) == 2:
                return api.job(p[1])
            if len(p) == 4 and p[2] == 'replay':
                return api.replay(p[1], p[3])
        raise KeyError(f'no route {m} /api/{"/".join(p)}')

    def do_GET(self):
        self.route('GET')

    def do_POST(self):
        self.route('POST')

    def do_PUT(self):
        self.route('PUT')

    def do_DELETE(self):
        self.route('DELETE')


def make(port=8765):
    for p in range(port, port + 20):
        try:
            return ThreadingHTTPServer(('127.0.0.1', p), H)
        except OSError:
            continue
    raise OSError('no free port')


MAC_KEYS = {'enter': '\r', 'backspace': '\x08', 'delete': '\uf728', 'f2': '\uf705', 'f11': '\uf70e'}


def mac_menus():
    import AppKit, webview
    from webview.menu import Menu, MenuAction, MenuSeparator
    from webview.platforms import cocoa
    keys = {}

    def action(cid):
        def f():
            webview.windows[0].evaluate_js(f'window.beysimRun && window.beysimRun({json.dumps(cid)})')
        f.__name__ = cid
        return f

    def build(items):
        out = []
        for it in items:
            if it.get('mac') is False or it.get('id') == 'quit':
                continue
            if it.get('sep'):
                out.append(MenuSeparator())
            elif 'items' in it:
                out.append(Menu(it['label'], build(it['items'])))
            else:
                out.append(MenuAction(it['label'], action(it['id'])))
                if it.get('key') and it['id'] not in ('undo', 'redo'):
                    keys[it['id']] = it['key']
        while out and isinstance(out[-1], MenuSeparator):
            out.pop()
        return out

    spec = json.loads((GUI / 'menus.json').read_text(encoding='utf-8'))['menus']
    menus = [Menu('__app__' if m.get('app') else m['label'], build(m['items'])) for m in spec if m.get('mac') is not False]
    masks = {'mod': AppKit.NSEventModifierFlagCommand, 'shift': AppKit.NSEventModifierFlagShift,
             'alt': AppKit.NSEventModifierFlagOption, 'ctrl': AppKit.NSEventModifierFlagControl}

    def decorate(menu):
        for item in menu.itemArray():
            if item.submenu():
                decorate(item.submenu())
                continue
            ref = item.representedObject()
            cid = str(ref).rsplit('.', 1)[0] if ref else None
            if cid == 'fullscreen':
                item.setTarget_(None)
                item.setAction_('toggleFullScreen:')
            if cid in keys:
                *mods, key = keys[cid].split('+')
                item.setKeyEquivalent_(MAC_KEYS.get(key, key))
                mask = 0
                for m in mods:
                    mask |= masks[m]
                item.setKeyEquivalentModifierMask_(mask)

    original = cocoa.BrowserView._recreate_menus

    def recreate(self, user_menu):
        main = original(self, user_menu)
        try:
            app = main.itemAtIndex_(0).submenu()
            app.removeItemAtIndex_(0)
            app.removeItemAtIndex_(0)
            decorate(main)
            edit = main.itemWithTitle_('Edit').submenu()
            edit.addItem_(AppKit.NSMenuItem.separatorItem())
            for title, sel, key in [('Cut', 'cut:', 'x'), ('Copy', 'copy:', 'c'), ('Paste', 'paste:', 'v'), ('Select All', 'selectAll:', 'a')]:
                edit.addItemWithTitle_action_keyEquivalent_(title, sel, key)
        except Exception:
            traceback.print_exc()
        return main

    cocoa.BrowserView._recreate_menus = recreate
    cocoa.info['CFBundleName'] = 'beysim'
    webview.settings['SHOW_DEFAULT_MENUS'] = False
    return menus


def run(port=8765, browser=True):
    api._seed_workspace()
    session.start()
    livelink.start()
    srv = make(port)
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    print(f'beysim is running at {url}\nworkspace: {api.HOME}\npress Ctrl+C to stop', flush=True)
    if browser:
        try:
            import webview
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            menu = []
            if sys.platform == 'darwin':
                try:
                    menu, url = mac_menus(), url + '?native=mac'
                except Exception:
                    traceback.print_exc()
            webview.create_window('beysim', url, width=1440, height=900, min_size=(1024, 640), menu=menu)
            webview.start()
            return
        except ImportError:
            webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
