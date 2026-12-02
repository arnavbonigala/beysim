import ast, ctypes, ipaddress, pprint, re, rlcompleter, sys, threading, time, traceback, types
import session

OUT_CAP = 200_000
SESSIONS = {}
_tls = threading.local()
_glock = threading.Lock()


class _Buf:
    def __init__(self):
        self.chunks, self.size, self.truncated = [], 0, False

    def add(self, stream, s):
        if self.size >= OUT_CAP:
            self.truncated = True
            return
        s = s[:OUT_CAP - self.size]
        self.size += len(s)
        if self.chunks and self.chunks[-1][0] == stream:
            self.chunks[-1][1] += s
        else:
            self.chunks.append([stream, s])


class _Route:
    def __init__(self, real, stream):
        self.real, self.stream = real, stream

    def write(self, s):
        buf = getattr(_tls, 'buf', None)
        if buf is None:
            return self.real.write(s)
        buf.add(self.stream, str(s))
        return len(s)

    def flush(self):
        if getattr(_tls, 'buf', None) is None:
            self.real.flush()

    def isatty(self):
        return False

    def __getattr__(self, k):
        return getattr(self.real, k)


def _install():
    for name, stream in (('stdout', 'out'), ('stderr', 'err')):
        cur = getattr(sys, name)
        if not isinstance(cur, _Route):
            setattr(sys, name, _Route(cur, stream))


def _local(host):
    if host in (None, '', 'localhost'):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _repr(v):
    try:
        s = pprint.pformat(v, width=100, compact=True) if isinstance(v, (dict, list, tuple, set)) else repr(v)
    except Exception as e:
        s = f'<unprintable {type(v).__name__}: {e}>'
    return s if len(s) <= 20000 else s[:20000] + f'\n… {len(s) - 20000} more characters'


class Bey:
    def __init__(self, bid):
        import api
        self._api, self.id = api, str(bid)
        self.reload()

    def reload(self):
        self.cfg = self._api.get_bey(self.id, details=False)['cfg']
        return self

    @property
    def name(self):
        return self.cfg.get('name', self.id)

    @property
    def parts(self):
        return self.cfg.setdefault('parts', {})

    def __getitem__(self, k):
        return self.cfg[k]

    def __setitem__(self, k, v):
        self.cfg[k] = v

    def save(self):
        self._api.save_bey(self.id, self.cfg)
        return self.reload()

    def summary(self):
        return self._api.get_bey(self.id).get('summary')

    def check(self, rules=None):
        return self._api.check(self.id, rules=rules)

    def props(self):
        return self._api.properties(self.id)

    def versions(self):
        return self._api.versions(self.id)

    def stamina(self, **kw):
        return run('stamina', self.id, **kw)

    def battle(self, *opponents, **kw):
        return run('battle', self.id, *opponents, **kw)

    def __repr__(self):
        return f'<bey {self.id}: {self.name}, {len(self.parts)} parts>'


def run(kind, *beys, wait=True, **params):
    import api
    if beys:
        if kind in ('robustness', 'combos', 'optimize'):
            params.setdefault('bey', beys[0])
            if len(beys) > 1 and kind == 'robustness':
                params.setdefault('opponent', beys[1])
        else:
            params.setdefault('beys', [b.id if isinstance(b, Bey) else b for b in beys])
    j = api.start_job(kind, params)
    if not wait:
        return j['id']
    while api.JOBS[j['id']]['state'] == 'running':
        time.sleep(.1)
    j = api.job(j['id'])
    if j['state'] == 'error':
        raise RuntimeError(j['error'])
    return j['result']


def _sess(sid):
    sid = str(sid or 'default')[:64]
    with _glock:
        if sid not in SESSIONS:
            import api, engine, numpy as np
            s = SESSIONS[sid] = dict(events=[], lock=threading.Lock(), count=0)

            def show(bid):
                bid = bid.id if isinstance(bid, Bey) else str(bid)
                api.folder(bid)
                s['events'].append(dict(type='show', bey=bid))
                return bid

            def no_input(*a):
                raise RuntimeError('input() is not available in the console. Set values in code instead.')

            helpers = dict(api=api, engine=engine, np=np, bey=Bey, run=run, show=show, beys=lambda: [b['id'] for b in api.list_beys()])
            s['ns'] = dict(__name__='__console__', __builtins__=__builtins__, input=no_input, beysim=types.SimpleNamespace(**helpers), **helpers)
        return SESSIONS[sid]


def console_exec(code, session_id='default', host=None, timeout=None):
    if not _local(host) and not session.pref('console.allow_remote'):
        raise PermissionError('The console only runs when beysim listens on this computer. Turn on "Allow console on a network address" in Preferences to change that.')
    if not isinstance(code, str):
        raise ValueError('code must be text')
    _install()
    s = _sess(session_id)
    if not s['lock'].acquire(blocking=False):
        raise RuntimeError('This console session is still running the previous command.')
    timeout = float(timeout or session.pref('console.timeout'))
    ns, res, buf = s['ns'], {}, _Buf()
    s['count'] += 1

    def go():
        _tls.buf = buf
        try:
            tree = ast.parse(code, '<console>', 'exec')
            last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            exec(compile(tree, '<console>', 'exec'), ns)
            if last is not None:
                v = eval(compile(ast.Expression(last.value), '<console>', 'eval'), ns)
                if v is not None:
                    ns['_'] = v
                    res['result'] = _repr(v)
        except BaseException as e:
            res['exception'] = type(e).__name__
            res['error'] = ''.join(traceback.format_exception_only(type(e), e) if isinstance(e, SyntaxError)
                                   else traceback.format_exception(type(e), e, e.__traceback__.tb_next))
        finally:
            _tls.buf = None
            s['lock'].release()

    t0 = time.time()
    t = threading.Thread(target=go, daemon=True, name=f'console-{session_id}')
    t.start()
    t.join(timeout)
    if t.is_alive():
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(t.ident), ctypes.py_object(KeyboardInterrupt))
        t.join(3)
        res['timed_out'] = True
        res.setdefault('error', f'Stopped after {timeout:g} s (console time limit).')
        if t.is_alive():
            res['error'] += ' The command is still finishing in the background.'
    events, s['events'][:] = list(s['events']), []
    out = ''.join(c[1] for c in buf.chunks if c[0] == 'out')
    err = ''.join(c[1] for c in buf.chunks if c[0] == 'err')
    return dict(res, session=str(session_id), n=s['count'], stdout=out, stderr=err, output=[dict(stream=a, text=b) for a, b in buf.chunks],
                truncated=buf.truncated, events=events, seconds=round(time.time() - t0, 3))


def console_complete(text, session_id='default', host=None):
    if not _local(host) and not session.pref('console.allow_remote'):
        raise PermissionError('console is disabled on network addresses')
    text = str(text or '')
    if not text.strip() or not re.fullmatch(r'[\w.]*', text):
        return dict(text=text, matches=[])
    c, out = rlcompleter.Completer(_sess(session_id)['ns']), []
    for i in range(500):
        try:
            m = c.complete(text, i)
        except Exception:
            break
        if m is None:
            break
        if not m.split('.')[-1].startswith('__') or text.split('.')[-1].startswith('_'):
            out.append(m)
    return dict(text=text, matches=sorted(set(out))[:200])


def console_reset(session_id='default'):
    SESSIONS.pop(str(session_id or 'default')[:64], None)
    return dict(reset=str(session_id))


def _sdir():
    return session.HOME / 'scripts'


def _spath(name):
    stem = str(name)[:-3] if str(name).endswith('.py') else str(name)
    if not re.fullmatch(r'[A-Za-z0-9][\w-]{0,63}', stem):
        raise ValueError('Script names use letters, digits, "-" and "_".')
    return _sdir() / f'{stem}.py'


def list_scripts():
    d = _sdir()
    return [dict(name=p.stem, size=p.stat().st_size, modified=time.strftime('%Y-%m-%d %H:%M', time.localtime(p.stat().st_mtime)))
            for p in sorted(d.glob('*.py'))] if d.exists() else []


def get_script(name):
    p = _spath(name)
    if not p.exists():
        raise KeyError(f'no script "{p.stem}"')
    return dict(name=p.stem, code=p.read_text(encoding='utf-8'))


def save_script(name, code):
    if not isinstance(code, str) or len(code) > 1_000_000:
        raise ValueError('script must be text under 1 MB')
    p = _spath(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(code, encoding='utf-8')
    return dict(name=p.stem, path=str(p), size=len(code.encode()))


def delete_script(name):
    p = _spath(name)
    if not p.exists():
        raise KeyError(f'no script "{p.stem}"')
    p.unlink()
    return dict(deleted=p.stem)


def run_script(name, session_id='scripts', host=None, timeout=None):
    return dict(console_exec(get_script(name)['code'], session_id, host, timeout), script=_spath(name).stem)
