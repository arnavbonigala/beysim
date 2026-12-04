import { readFileSync, writeFileSync, mkdirSync, rmSync, cpSync, readdirSync, existsSync } from 'fs';
import { execFileSync } from 'child_process';
import { dirname, join } from 'path';
import { fileURLToPath } from 'url';

globalThis.navigator ??= { platform: '' };
const { renderMarkdown } = await import('../gui/help.js');

const DOCS = dirname(fileURLToPath(import.meta.url)), ROOT = join(DOCS, '..'), OUT = join(DOCS, '_site');
const REPO = 'https://github.com/arnavbonigala/beysim';
const PY = process.env.PYTHON || 'python3';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const md = s => renderMarkdown(s, false);

const help = JSON.parse(readFileSync(join(ROOT, 'gui/help.json'), 'utf8')).topics;
const ref = JSON.parse(execFileSync(PY, [join(DOCS, 'reference.py')], { encoding: 'utf8', maxBuffer: 1 << 26 }));

const page = (id, file, title, body, summary) => ({ id, file, title, body, summary });
const fromMd = (id, path) => {
  const src = readFileSync(join(DOCS, path), 'utf8'), m = src.match(/^# (.+)\n+([^\n]+)/);
  return { ...page(id, `${id}.html`, m[1], src.replace(/^# .+\n/, ''), m[2]), src: path };
};

const GUIDES = [['guide-first', 'first-bey'], ['guide-cad', 'cad'], ['guide-battles', 'battles'], ['guide-optimize', 'optimize'],
  ['guide-calibrate', 'calibrate'], ['guide-make', 'make'], ['guide-compete', 'compete'], ['guide-agents', 'agents']].map(([id, f]) => fromMd(id, `guides/${f}.md`));
const install = fromMd('install', 'install.md');

const cliBody = [`${esc(ref.cli.description)} Every command below runs as \`python3 beysim.py COMMAND\`.\n`,
  ...ref.cli.commands.map(c => {
    const rows = c.args.map(a => `| \`${a.name}\` | ${a.kind}${a.many ? ', repeatable' : ''} | ${(a.help || '').replace(/\|/g, '/')}${a.default ? ` (default ${a.default})` : ''} |`);
    return `## ${c.name}\n\n${c.help ? c.help[0].toUpperCase() + c.help.slice(1) + '.' : ''}\n\n\`\`\`\n${c.usage}\n\`\`\`${rows.length ? `\n\n| Argument | Kind | Meaning |\n| --- | --- | --- |\n${rows.join('\n')}` : ''}`;
  })].join('\n\n');
const mcpBody = [`beysim's MCP server exposes ${ref.mcp.length} tools. Start it with \`python3 beysim.py mcp\`, or add it to Claude Code with \`claude mcp add beysim -- python3 /path/to/beysim/beysim.py mcp\`. See [Use beysim with an AI agent](#guide-agents).`,
  ...ref.mcp.map(t => `## ${t.name}\n\n${t.help}${t.params.length ? `\n\n| Parameter | Type | Meaning |\n| --- | --- | --- |\n${t.params.map(p => `| \`${p.name}\`${p.required ? ' (required)' : ''} | ${p.type} | ${(p.help || '').replace(/\|/g, '/').replace(/\n/g, ' ')} |`).join('\n')}` : ''}`)].join('\n\n');
const cli = page('ref-cli', 'ref-cli.html', 'Command line reference', cliBody, `All ${ref.cli.commands.length} commands with their arguments.`);
const mcp = page('ref-mcp', 'ref-mcp.html', 'MCP tool reference', mcpBody, `All ${ref.mcp.length} tools with their parameters.`);

const topics = help.map(t => page(t.id, `${t.id}.html`, t.title, t.body, t.body.split('\n')[0]));
const all = [install, ...GUIDES, ...topics, cli, mcp];
const byId = Object.fromEntries(all.map(p => [p.id, p]));

const kids = id => help.filter(t => (t.parent || null) === id);
const NAV = [
  ['Get started', [install, GUIDES[0], byId.accuracy, byId.workspaces]],
  ['Guides', GUIDES.slice(1)],
  ['App reference', kids(null).filter(t => t.id !== 'start').map(t => byId[t.id])],
  ['Command line and agents', [cli, mcp, byId.formats]],
];
const section = id => { let t = help.find(x => x.id === id); while (t?.parent) t = help.find(x => x.id === t.parent); return t?.id; };

function link(html) {
  return html.replace(/<a href="#([\w-]+)" data-topic="[\w-]+">/g, (m, id) => {
    if (!byId[id]) throw new Error(`broken link #${id}`);
    return `<a href="${byId[id].file}">`;
  }).replace(/<button type="button" class="btn hp-show" data-run="[\w:-]+">(.*?)<\/button>/g, '<strong>$1</strong>');
}

function headings(html) {
  const toc = [];
  const out = html.replace(/<h([23])>(.*?)<\/h\1>/g, (m, l, inner) => {
    const id = inner.replace(/<[^>]+>/g, '').toLowerCase().replace(/&\w+;/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    toc.push({ l: +l, id, text: inner.replace(/<[^>]+>/g, '') });
    return `<h${l} id="${id}"><a class="anchor" href="#${id}" aria-hidden="true" tabindex="-1">#</a>${inner}</h${l}>`;
  });
  return { out, toc };
}

function navHTML(cur) {
  const curTop = section(cur.id);
  const item = p => {
    const sub = help.some(t => t.id === p.id) ? kids(p.id).map(t => byId[t.id]) : [];
    const open = p.id === cur.id || p.id === curTop || sub.some(s => s.id === cur.id);
    return `<li><a href="${p.file}"${p.id === cur.id ? ' aria-current="page"' : ''}>${esc(p.title)}</a>${sub.length && open ? `<ul>${sub.map(item).join('')}</ul>` : ''}</li>`;
  };
  return NAV.map(([h, ps]) => `<section><h2>${esc(h)}</h2><ul>${ps.map(item).join('')}</ul></section>`).join('');
}

const order = NAV.flatMap(([, ps]) => ps.flatMap(function walk(p) { return [p, ...(help.some(t => t.id === p.id) ? kids(p.id).map(t => walk(byId[t.id])).flat() : [])]; }));

const shell = (title, desc, main, extra = '') => `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title><meta name="description" content="${esc(desc)}">
<meta property="og:title" content="${esc(title)}"><meta property="og:description" content="${esc(desc)}"><meta property="og:image" content="img/battle.jpg">
<link rel="icon" href="img/icon.svg"><link rel="stylesheet" href="site.css"></head>
<body${extra}><a class="skip" href="#main">Skip to content</a>
<header class="top"><a class="brand" href="index.html"><img src="img/icon.svg" alt="" width="22" height="22">beysim</a>
<nav aria-label="Site"><a href="install.html">Install</a><a href="guide-first.html">Guides</a><a href="design.html">Reference</a><a href="${REPO}">GitHub</a></nav></header>
${main}
<footer class="foot"><p>beysim is free software under the <a href="${REPO}/blob/main/LICENSE">GNU AGPL v3</a>. Stock part data comes from the <a href="https://beyblade.fandom.com/">Beyblade Wiki</a> under CC BY-SA 3.0. Beyblade is a trademark of Takara Tomy and Hasbro; beysim is an independent project.</p></footer>
</body></html>`;

function docPage(p) {
  const { out, toc } = headings(link(md(p.body)).replace(/<(\/?)h([3-5])\b/g, (m, c, l) => `<${c}h${l - 1}`));
  const i = order.indexOf(p), prev = order[i - 1], next = order[i + 1];
  const sub = help.some(t => t.id === p.id) ? kids(p.id).filter(k => !p.body.includes(`(#${k.id})`)).map(k => byId[k.id]) : [];
  const src = p.src ? `${REPO}/blob/main/docs/${p.src}` : help.some(t => t.id === p.id) ? `${REPO}/blob/main/gui/help.json` : null;
  return shell(`${p.title} · beysim`, p.summary.replace(/[*`\[\]]|\(#[\w-]+\)/g, '').slice(0, 160), `<div class="doc">
<nav class="side" aria-label="Documentation">${navHTML(p)}</nav>
<main id="main" class="article"><article><h1>${esc(p.title)}</h1>${out}
${sub.length ? `<ul class="children">${sub.map(k => `<li><a href="${k.file}">${esc(k.title)}</a></li>`).join('')}</ul>` : ''}</article>
${src ? `<p class="edit"><a href="${src}">Edit this page on GitHub</a></p>` : ''}
<nav class="pager" aria-label="Previous and next">${prev ? `<a class="prev" href="${prev.file}"><span>Previous</span>${esc(prev.title)}</a>` : '<span></span>'}${next ? `<a class="next" href="${next.file}"><span>Next</span>${esc(next.title)}</a>` : ''}</nav></main>
${toc.length > 2 ? `<nav class="toc" aria-label="On this page"><h2>On this page</h2><ul>${toc.map(h => `<li class="l${h.l}"><a href="#${h.id}">${esc(h.text)}</a></li>`).join('')}</ul></nav>` : '<div class="toc"></div>'}
</div>`);
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
cpSync(join(DOCS, 'assets'), OUT, { recursive: true });
cpSync(join(ROOT, 'gui/fonts'), join(OUT, 'fonts'), { recursive: true });
for (const p of all) writeFileSync(join(OUT, p.file), docPage(p));
writeFileSync(join(OUT, 'index.html'), shell('beysim: design, battle and 3D print Beyblades', 'A design suite for Beyblades: CAD, physics battles in MuJoCo, analysis, FEA and print-ready export for Metal Saga, Burst and X.', readFileSync(join(DOCS, 'home.html'), 'utf8'), ' class="home"'));
writeFileSync(join(OUT, '.nojekyll'), '');
console.log(`built ${all.length + 1} pages into ${OUT}`);
