import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))


class Got(Exception):
    pass


def cli():
    import beysim
    seen = {}

    def grab(self, *a, **k):
        seen['p'] = self
        raise Got

    argparse.ArgumentParser.parse_args = grab
    try:
        beysim.main([])
    except Got:
        pass
    p = seen['p']
    sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    helps = {c.dest: c.help for c in sub._choices_actions}
    out = []
    for name, sp in sub.choices.items():
        args = []
        for a in sp._actions:
            if isinstance(a, argparse._HelpAction):
                continue
            if isinstance(a, argparse._SubParsersAction):
                for n2, s2 in a.choices.items():
                    args.append(dict(name=n2, kind='command', help=next((c.help for c in a._choices_actions if c.dest == n2), '') or ''))
                continue
            args.append(dict(name=', '.join(a.option_strings) or a.dest, kind='option' if a.option_strings else 'argument',
                             help=(a.help or '') % {'default': a.default} if a.help and '%(' in a.help else a.help or '',
                             default=None if a.default in (None, False, argparse.SUPPRESS) or isinstance(a, argparse._StoreTrueAction) else str(a.default),
                             many=a.nargs in ('*', '+')))
        out.append(dict(name=name, help=helps.get(name) or '', usage=sp.format_usage().replace('usage: ', '').strip(), args=args))
    return dict(description=p.description, commands=out)


def mcp():
    import mcp_server
    out = []
    for name, (desc, schema, _) in mcp_server.TOOLS.items():
        req = set(schema.get('required', []))
        params = [dict(name=k, type=v.get('type', 'any') if isinstance(v.get('type', 'any'), str) else '/'.join(v['type']), required=k in req, help=v.get('description', ''))
                  for k, v in schema.get('properties', {}).items()]
        out.append(dict(name=name, help=desc, params=params))
    return out


if __name__ == '__main__':
    json.dump(dict(cli=cli(), mcp=mcp()), sys.stdout, indent=1)
