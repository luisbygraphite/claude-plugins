#!/usr/bin/env python3
"""문서 사이트 아티팩트 빌더.

사용법: python3 -I build.py <프로젝트 폴더>
프로젝트 폴더 구성: site.json, pages/NN-<id>.md
출력: <프로젝트 폴더>/dist/index.html, <프로젝트 폴더>/dist/fonts/*.woff2
"""
import html
import json
import os
import pathlib
import re
import shutil
import sys

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
DS_DIR = pathlib.Path(os.environ.get('DS_DIR', pathlib.Path.home() / '.claude/design-system'))
SHELL = SKILL_DIR / 'scripts/shell.html'
GSAP_URL = 'https://cdnjs.cloudflare.com/ajax/libs/gsap/3.13.0/gsap.min.js'  # 아티팩트 CSP 허용 CDN, 버전 고정 기준
ICONS = ['copy', 'check', 'sun', 'moon', 'menu', 'close', 'link', 'chevron-left', 'chevron-right',
         'chevron-down', 'info', 'warning', 'book', 'search', 'arrow-ur']
LANG_NAME = {'ts': 'TypeScript', 'js': 'JavaScript', 'html': 'HTML', 'vue': 'Vue', 'bash': 'Bash',
             'json': 'JSON', 'scss': 'SCSS', 'css': 'CSS', 'c': 'C', 'py': 'Python', 'java': 'Java', 'jsp': 'JSP', 'text': '구조', '': '텍스트'}
PARTICLES = ('에는|에도|으로는|로는|와는|과는|이라도|라도|으로부터|으로서|으로|에서는|에서|에게|까지|부터|처럼|보다|이라는|라는|이나|'
             '입니다|이고|이며|이면|을|를|이|가|은|는|의|와|과|로|에|도|만|나|면|란')

esc = lambda s: html.escape(s, quote=False)
attr = lambda s: html.escape(s, quote=True)


# ---------- 구문 강조 ----------
TS_KW = set('''import export default from const let var function return async await if else for while of in new class
extends interface type as typeof keyof private public protected readonly static try catch finally throw this
switch case break continue void'''.split())
C_KW = set('''int char float double void long short unsigned signed const static struct typedef sizeof return
if else for while do switch case break continue default'''.split())
JAVA_KW = set('''public private protected static final void class interface extends implements new return if else
for while do switch case break continue default try catch finally throw throws import package this super int long
short byte char float double boolean var abstract synchronized instanceof'''.split())
PY_KW = set('''import from as def return if elif else for while in not and or is class try except finally with
pass lambda yield global'''.split())
PY_RE = re.compile(r'''(?P<c>#[^\n]*)|(?P<s>'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*")|(?P<n>\b\d+(?:\.\d+)?\b)|(?P<w>[A-Za-z_][\w]*)''')
TS_RE = re.compile(r'''(?P<c>//[^\n]*|/\*[\s\S]*?\*/)|(?P<s>`(?:\\.|[^`\\])*`|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*")|(?P<n>\b\d+(?:\.\d+)?\b)|(?P<w>[A-Za-z_$][\w$]*)''')
HTML_RE = re.compile(r'''(?P<c><!--[\s\S]*?-->)|(?P<t></?[A-Za-z][\w-]*|/?>)|(?P<a>\s[:@#]?[\w.:\[\]-]+(?==))|(?P<s>"[^"]*")''')
SH_RE = re.compile(r'''(?P<c>#[^\n]*)|(?P<s>'[^']*'|"[^"]*")|(?P<f>^\s*[\w./-]+)''', re.M)
JSON_RE = re.compile(r'''(?P<v>"[^"]*"(?=\s*:))|(?P<s>"[^"]*")|(?P<n>\b(?:true|false|null|\d+)\b)''')
SCSS_RE = re.compile(r'''(?P<c>//[^\n]*|/\*[\s\S]*?\*/)|(?P<s>'[^']*'|"[^"]*")|(?P<k>@[\w-]+)|(?P<v>\$[\w-]+)|(?P<n>\b\d+(?:\.\d+)?(?:px|rem|em|%)?)''')


def _scan(regex, code, kind_map=None):
    out, pos = [], 0
    for m in regex.finditer(code):
        out.append((None, code[pos:m.start()]))
        kind = m.lastgroup
        out.append(((kind_map or {}).get(kind, kind), m.group(0)))
        pos = m.end()
    out.append((None, code[pos:]))
    return out


def _ts_tokens(code, regex=None, keywords=None):
    regex, keywords = regex or TS_RE, keywords or TS_KW
    tokens = []
    for kind, text in _scan(regex, code):
        if kind != 'w':
            tokens.append((kind, text))
            continue
        tokens.append(('w', text))
    out = []
    for i, (kind, text) in enumerate(tokens):
        if kind == 'w':
            nxt = tokens[i + 1][1] if i + 1 < len(tokens) else ''
            if text in ('true', 'false', 'null', 'undefined', 'None', 'True', 'False', 'NULL'):
                kind = 'n'
            elif text in keywords:
                kind = 'k'
            elif nxt.startswith('('):
                kind = 'f'
            elif re.fullmatch(r'[A-Z][A-Z0-9_]+', text):
                kind = 'n'
            elif text[0].isupper():
                kind = 'v'
            else:
                kind = None
        out.append((kind, text))
    return out


def highlight(code, lang):
    if lang in ('ts', 'js'):
        toks = _ts_tokens(code)
    elif lang == 'c':
        toks = _ts_tokens(code, keywords=C_KW)
    elif lang == 'java':
        toks = _ts_tokens(code, keywords=JAVA_KW)
    elif lang == 'py':
        toks = _ts_tokens(code, PY_RE, PY_KW)
    elif lang in ('html', 'vue', 'jsp'):
        toks = _scan(HTML_RE, code, {'a': 'v'})
    elif lang == 'bash':
        toks = _scan(SH_RE, code)
    elif lang == 'json':
        toks = _scan(JSON_RE, code)
    elif lang in ('scss', 'css'):
        toks = _scan(SCSS_RE, code)
    else:
        toks = [(None, code)]
    lines, cur = [], ''
    for kind, text in toks:
        for i, part in enumerate(text.split('\n')):
            if i > 0:
                lines.append(cur)
                cur = ''
            if part:
                cur += f'<span class="tok-{kind}">{esc(part)}</span>' if kind else esc(part)
    lines.append(cur)
    return '\n'.join(f'<span class="line">{l}</span>' for l in lines)


# ---------- 원고 변환 ----------
TITLE_RE = re.compile(r'^\s*(?://|<!--|#)\s*((?:[\w.@-]+/)*[\w.-]+\.(?:ts|vue|html|json|md|cjs|mjs|js|scss|css|yml|txt)|Dockerfile|Jenkinsfile[\w-]*|\.[\w.-]+)\b(.*?)(?:-->)?\s*$')
LINK_ITEM = re.compile(r'^\[([^\]]+)\]\((#[\w-]+)\):\s*(.*)$')


def normalize(md):
    out, in_code = [], False
    for ln in md.split('\n'):
        if ln.startswith('```'):
            in_code = not in_code
        elif not in_code:
            ln = re.sub(r'(`[^`]+`) (' + PARTICLES + r')(?=[\s.,)]|$)', r'\1\2', ln)
            ln = re.sub(r'(\*\*[^*]+\*\*|\]\(#[\w-]+\)) (' + PARTICLES + r')(?=[\s.,)]|$)', r'\1\2', ln)
            ln = re.sub(r'([\w가-힣`\]*]) \((?!#)', r'\1(', ln)
        out.append(ln)
    return '\n'.join(out)


def inline(t):
    out = []
    for p in re.split(r'(`[^`]+`)', t):
        if p.startswith('`') and p.endswith('`') and len(p) > 1:
            out.append('<code>' + esc(p[1:-1]) + '</code>')
            continue
        s = esc(p)
        s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
        s = re.sub(r'\[([^\]]+)\]\((#[\w-]+)\)', r'<a href="\2">\1</a>', s)
        s = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
        out.append(s)
    return ''.join(out)


def code_block(info, code):
    lang, _, title = info.partition(' ')
    lines = code.split('\n')
    if not title and len(lines) > 1:
        m = TITLE_RE.match(lines[0])
        if m:
            title = re.sub(r'^(//|#)\s*|^<!--\s*|\s*-->$', '', lines[0].strip())
            lines = lines[1:]
    title = title or LANG_NAME.get(lang, lang)
    numbered = lang not in ('text', '')
    lang_sel = (f'<select class="ds-code-sample__select" aria-label="언어"><option>{esc(LANG_NAME.get(lang, lang))}</option></select>'
                if numbered else '')
    attrs = f' data-line-numbers style="--ln:{len(str(len(lines)))}"' if numbered else ''
    return ('<div class="ds-code-sample">'
            f'<div class="ds-code-sample__header"><div class="ds-code-sample__title">{esc(title)}</div>{lang_sel}'
            '<button type="button" class="ds-btn ds-code-sample__copy" data-variant="ghost" data-color="primary" data-size="sm" '
            'data-uniform data-copy-code aria-label="코드 복사"><svg><use href="#i-copy"/></svg></button></div>'
            f'<div class="ds-code-sample__body"><pre class="ds-code-sample__pre ds-code"{attrs}><code>{highlight(chr(10).join(lines), lang)}</code></pre></div></div>')


def table(rows):
    protect = lambda r: re.sub(r'`[^`]*`', lambda m: m.group(0).replace('|', '\x00'), r)
    cells = [[c.strip().replace('\x00', '|') for c in protect(r).strip().strip('|').split('|')] for r in rows]
    head, body = cells[0], cells[2:]
    h = ''.join(f'<th>{inline(c)}</th>' for c in head)
    b = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in body)
    return f'<div class="ds-table-wrapper"><table class="ds-table"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def notice(kind, title, body_md):
    warn = kind == 'warn'
    body = ''.join(f'<p>{inline(x.strip())}</p>' for x in re.split(r'\n\s*\n', body_md) if x.strip())
    return (f'<div class="ds-alert ds-notice" data-variant="{"soft" if warn else "outline"}" data-color="{"warning" if warn else "primary"}" role="note">'
            f'<div class="ds-alert__indicator"><svg><use href="#i-{"warning" if warn else "info"}"/></svg></div>'
            '<div class="ds-alert__content"><div class="ds-alert__message">'
            f'<div class="ds-alert__title">{inline(title)}</div><div class="ds-alert__description">{body}</div></div></div></div>')


def icon_items(items):
    out = []
    for it in items:
        m = LINK_ITEM.match(it)
        out.append(f'<a class="ds-icon-item" href="{m.group(2)}"><span class="ds-icon-item__icon"><svg><use href="#i-book"/></svg></span>'
                   f'<span class="ds-icon-item__right"><span class="ds-icon-item__title">{esc(m.group(1))}</span>'
                   f'<span class="ds-icon-item__desc">{inline(m.group(3))}</span></span></a>')
    return '<div class="ds-icon-items">' + ''.join(out) + '</div>'


def anchor_btn(aid, text):
    return f'<button type="button" class="ds-anchor-btn" data-anchor="{aid}" aria-label="{attr(text)} 링크 복사"><svg><use href="#i-link"/></svg></button>'


def convert(md, pid):
    lines = md.split('\n')
    out, toc, para, n3, i = [], [], [], 0, 0

    def flush():
        if para:
            out.append('<p>' + inline(' '.join(para)) + '</p>')
            para.clear()

    while i < len(lines):
        ln = lines[i]
        if ln.startswith('```'):
            flush()
            info, buf, start = ln[3:].strip(), [], i + 1
            i += 1
            while i < len(lines) and not lines[i].startswith('```'):
                buf.append(lines[i])
                i += 1
            if i >= len(lines):
                raise SystemExit(f'{pid}: {start}행 코드 펜스가 닫히지 않음')
            out.append(code_block(info, '\n'.join(buf)))
        elif ln.startswith(':::'):
            flush()
            kind, _, title = ln[3:].partition(' ')
            buf, start = [], i + 1
            i += 1
            while i < len(lines) and not lines[i].startswith(':::'):
                buf.append(lines[i])
                i += 1
            if i >= len(lines):
                raise SystemExit(f'{pid}: {start}행 콜아웃 ::: 가 닫히지 않음')
            if kind.strip() not in ('note', 'warn'):
                raise SystemExit(f'{pid}: {start}행 콜아웃 종류는 note 또는 warn')
            out.append(notice(kind.strip(), title.strip(), '\n'.join(buf)))
        elif ln.startswith('|'):
            flush()
            buf = []
            while i < len(lines) and lines[i].startswith('|'):
                buf.append(lines[i])
                i += 1
            out.append(table(buf))
            continue
        elif re.match(r'^#{2,4} ', ln):
            flush()
            level = len(ln.split(' ')[0])
            text = ln[level + 1:].strip()
            m = re.match(r'(.*)\{#([\w-]+)\}$', text)
            if m:
                text, aid = m.group(1).strip(), m.group(2)
            else:
                n3 += 1
                aid = f'{pid}-s{n3}'
            out.append(f'<h{level} id="{aid}">{inline(text)}{anchor_btn(aid, text)}</h{level}>')
            if level == 2:
                toc.append((aid, text))
        elif re.match(r'^\d+\. ', ln) or ln.startswith('- '):
            flush()
            ordered = bool(re.match(r'^\d+\. ', ln))
            items = []
            while i < len(lines) and (re.match(r'^\d+\. ', lines[i]) if ordered else lines[i].startswith('- ')):
                items.append(re.sub(r'^(\d+\. |- )', '', lines[i]))
                i += 1
            if not ordered and all(LINK_ITEM.match(x) for x in items):
                out.append(icon_items(items))
            elif ordered:
                out.append('<ol class="ds-steps">' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ol>')
            else:
                out.append('<ul>' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ul>')
            continue
        elif ln.strip() == '':
            flush()
        else:
            para.append(ln.strip())
        i += 1
    flush()
    return '\n'.join(out), toc


# ---------- 조립 ----------
def sprite():
    src = (DS_DIR / 'src/sprite.svg').read_text()
    syms = []
    for name in ICONS:
        m = re.search(r'<symbol id="i-' + re.escape(name) + r'"[\s\S]*?</symbol>', src)
        if not m:
            raise SystemExit(f'아이콘 없음: i-{name}')
        syms.append(m.group(0))
    return '<svg width="0" height="0" style="position:absolute" aria-hidden="true">' + ''.join(syms) + '</svg>'


def load_pages(root):
    pages = {}
    for f in sorted((root / 'pages').glob('*.md')):
        md = normalize(f.read_text())
        pid = f.stem.split('-', 1)[1]
        first, rest = md.split('\n', 1)
        if not first.startswith('# '):
            raise SystemExit(f'{f.name}: 첫 줄은 "# 제목" 이어야 합니다')
        m = re.match(r'lead: (.*)\n', rest)
        if not m:
            raise SystemExit(f'{f.name}: 둘째 줄은 "lead: 한 문장" 이어야 합니다')
        body, toc = convert(rest[m.end():], pid)
        pages[pid] = dict(id=pid, title=first[2:].strip(), lead=m.group(1).strip(), body=body, toc=toc)
    return pages


def build(root):
    site = json.loads((root / 'site.json').read_text())
    pages = load_pages(root)
    home = site['home']
    groups = site['groups']
    order = [home] + [p for g in groups for p in g['pages']]
    missing = [p for p in order if p not in pages]
    if missing:
        raise SystemExit(f'site.json 에 있지만 pages/ 에 없는 문서: {missing}')
    extra = [p for p in pages if p not in order]
    if extra:
        raise SystemExit(f'pages/ 에 있지만 site.json 에 없는 문서: {extra}')
    group_of = {p: g['id'] for g in groups for p in g['pages']}
    group_of[home] = 'home'

    # 헤더 메뉴
    nav = []
    for item in site.get('nav', []):
        if item.get('menu') == 'groups':
            menu = ''.join(
                f'<a class="ds-nav__menu-item" role="menuitem" href="#{g["pages"][0]}"><span class="ds-nav__menu-title">{esc(g["label"])}</span>'
                f'<span class="ds-nav__menu-desc">{esc(g.get("desc", ""))}</span></a>' for g in groups)
            nav.append(f'<div class="ds-nav__item"><a class="ds-nav__link" href="#{groups[0]["pages"][0]}" aria-haspopup="menu" data-nav-scope="docs">'
                       f'{esc(item["label"])}<svg><use href="#i-chevron-down"/></svg></a><div class="ds-nav__menu" role="menu">{menu}</div></div>')
        elif item.get('href', '').startswith('http'):
            nav.append(f'<div class="ds-nav__item"><a class="ds-nav__link" href="{attr(item["href"])}" target="_blank" rel="noopener">'
                       f'{esc(item["label"])}<svg><use href="#i-arrow-ur"/></svg></a></div>')
        else:
            nav.append(f'<div class="ds-nav__item"><a class="ds-nav__link" href="{attr(item["href"])}" data-nav-scope="home">{esc(item["label"])}</a></div>')
    button = ''
    if site.get('button'):
        b = site['button']
        button = (f'<a class="ds-btn" data-variant="solid" data-color="primary" data-size="lg" data-pill href="{attr(b["href"])}" '
                  f'target="_blank" rel="noopener">{esc(b["label"])}<svg><use href="#i-arrow-ur"/></svg></a>')

    subnav = ''.join(
        f'<a class="ds-subnav__link" href="#{g["pages"][0]}" data-group-link="{g["id"]}"><span class="ds-subnav__label">{esc(g["label"])}</span>'
        '<span class="ds-subnav__bar" aria-hidden="true"></span></a>' for g in groups)

    home_title = esc(pages[home]['title'])
    side = (f'<div class="ds-sidebar__home"><ul class="ds-sidebar__list"><li><a class="ds-sidebar__link" href="#{home}" data-page-link="{home}">'
            f'<span class="ds-sidebar__label">{home_title}</span></a></li></ul></div>')
    drawer = f'<section><ul class="ds-drawer__list"><li><a class="ds-drawer__link" href="#{home}" data-page-link="{home}">{home_title}</a></li></ul></section>'
    for g in groups:
        items = ''.join(f'<li><a class="ds-sidebar__link" data-depth="2" href="#{p}" data-page-link="{p}"><span class="ds-sidebar__label">{esc(pages[p]["title"])}</span></a></li>' for p in g['pages'])
        side += f'<div class="ds-sidebar__group"><h3 class="ds-sidebar__group-title">{esc(g["label"])}</h3><ul class="ds-sidebar__list">{items}</ul></div>'
        ditems = ''.join(f'<li><a class="ds-drawer__link" href="#{p}" data-page-link="{p}">{esc(pages[p]["title"])}</a></li>' for p in g['pages'])
        drawer += f'<section><h3 class="ds-drawer__heading">{esc(g["label"])}</h3><ul class="ds-drawer__list">{ditems}</ul></section>'

    # 검색 결과 항목
    label_of = {g['id']: g['label'] for g in groups}
    label_of['home'] = pages[home]['title']
    hits = []
    for pid in order:
        p = pages[pid]
        crumb = esc(label_of[group_of[pid]])
        hits.append(f'<a class="ds-search-overlay__hit" href="#{pid}" data-keywords="{attr(p["title"])}">'
                    f'<div class="ds-search-overlay__hit-crumbs"><span>{crumb}</span></div>'
                    f'<div class="ds-search-overlay__hit-title">{esc(p["title"])}</div>'
                    f'<div class="ds-search-overlay__hit-snippet">{inline(p["lead"])}</div></a>')
        for aid, text in p['toc']:
            hits.append(f'<a class="ds-search-overlay__hit" href="#{aid}" data-keywords="{attr(p["title"] + " " + text)}">'
                        f'<div class="ds-search-overlay__hit-crumbs"><span>{crumb}</span><span>/</span><span>{esc(p["title"])}</span></div>'
                        f'<div class="ds-search-overlay__hit-title">{inline(text)}</div></a>')
    chips = ''.join(f'<button type="button" class="ds-search-overlay__chip" data-query="{attr(q)}">{esc(q)}</button>' for q in site.get('searchChips', []))

    copy_btn = ('<button type="button" class="ds-copy-page" data-copy-page><span data-icon="copy"><svg><use href="#i-copy"/></svg></span>'
                '<span data-icon="check"><svg><use href="#i-check"/></svg></span><span data-copy-label>페이지 복사</span></button>')
    grids = []
    for n, pid in enumerate(order):
        p = pages[pid]
        toc_items = ''.join(f'<li class="ds-toc__item"><a class="ds-toc__link" href="#{a}">{inline(t)}</a></li>' for a, t in p['toc'])
        prev_p = pages[order[n - 1]] if n > 0 else None
        next_p = pages[order[n + 1]] if n + 1 < len(order) else None
        pager = '<nav class="ds-pager" aria-label="이전 다음 문서">'
        if prev_p:
            pager += (f'<a class="ds-pager__link" href="#{prev_p["id"]}"><svg><use href="#i-chevron-left"/></svg><span>'
                      f'<span class="ds-pager__eyebrow">이전</span><br><span class="ds-pager__title">{esc(prev_p["title"])}</span></span></a>')
        if next_p:
            pager += (f'<a class="ds-pager__link" data-dir="next" href="#{next_p["id"]}"><span><span class="ds-pager__eyebrow">다음</span><br>'
                      f'<span class="ds-pager__title">{esc(next_p["title"])}</span></span><svg><use href="#i-chevron-right"/></svg></a>')
        pager += '</nav>'
        grids.append(
            f'<div class="ds-article-grid" data-page="{pid}" data-group="{group_of[pid]}"{"" if n == 0 else " hidden"}>'
            '<div class="ds-toc"><nav class="ds-toc__nav" aria-label="이 페이지 목차"><div class="ds-toc__body"><div class="ds-toc__track"></div>'
            f'<div class="ds-toc__thumb"></div><ul class="ds-toc__list">{toc_items}</ul></div></nav><div class="ds-toc__actions">{copy_btn}</div></div>'
            '<div class="ds-article"><header class="ds-article__header">'
            f'<h1 class="ds-article__title">{esc(p["title"])}</h1><p class="ds-article__lead">{inline(p["lead"])}</p></header>'
            f'<article class="ds-prose" data-article>{p["body"]}</article>{pager}</div></div>')

    page = SHELL.read_text()
    page = page.replace('</title>', '</title>' + search_meta(root, site), 1)
    for key, value in {
        '__TITLE__': esc(site['title']),
        '/*DS_CSS*/': (DS_DIR / 'ds.css').read_text(),
        '<!--SPRITE-->': sprite(),
        '<!--NAV-->': ''.join(nav),
        '<!--BUTTON-->': button,
        '<!--SUBNAV-->': subnav,
        '<!--SIDEBAR-->': side,
        '<!--DRAWER-->': drawer,
        '<!--SEARCH_CHIPS-->': chips,
        '<!--SEARCH_HITS-->': ''.join(hits),
        '<!--GRIDS-->': '\n'.join(grids),
    }.items():
        page = page.replace(key, value)
    page = motion(root, page)
    out = root / 'dist'
    (out / 'fonts').mkdir(parents=True, exist_ok=True)
    for f in ('PretendardVariable.woff2', 'JetBrainsMono-Variable.woff2'):
        shutil.copyfile(DS_DIR / 'fonts' / f, out / 'fonts' / f)
    (out / 'index.html').write_text(page)
    print(f'ok {len(order)} pages {len(page.encode()) // 1024}KB -> {out / "index.html"}')


def search_meta(root, site):
    text = site.get('search')
    if not text:
        raise SystemExit('site.json 에 search 없음. 2~4문장 600자 이하 페이지 설명 필요')
    return f'\n<meta name="claude:search" content="{esc(text)}">'


def motion(root, page):
    """@motion <이름> 문단을 <폴더>/motion/scenes.html 장면으로 바꾸고 엔진을 넣음"""
    marks = re.findall(r'<p>@motion ([a-z0-9-]+)</p>', page)
    mdir = root / 'motion'
    if not marks:
        return page.replace('/*MO_CSS*/', '')
    files = {n: mdir / n for n in ('scenes.html', 'scenes.css', 'scenes.js')}
    missing = [n for n, f in files.items() if not f.exists()]
    if missing:
        raise SystemExit(f'@motion 사용 중인데 motion/ 파일 없음: {missing}')
    parts = re.split(r'<!-- scene:([a-z0-9-]+) -->\n', files['scenes.html'].read_text())
    scenes = dict(zip(parts[1::2], (x.strip() for x in parts[2::2])))
    for name in marks:
        if name not in scenes:
            raise SystemExit(f'motion/scenes.html 에 scene:{name} 없음')
        page = page.replace(f'<p>@motion {name}</p>', scenes[name], 1)
    mo = SKILL_DIR / 'scripts/motion'
    page = page.replace('/*MO_CSS*/', (mo / 'engine.css').read_text() + files['scenes.css'].read_text())
    js = (mo / 'engine.js').read_text().replace('/*MO_SCENES*/', files['scenes.js'].read_text())
    return page.rstrip() + f'\n<script src="{GSAP_URL}"></script>\n<script>\n' + js + '</script>\n'


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('사용법: python3 -I build.py <프로젝트 폴더>')
    build(pathlib.Path(sys.argv[1]).resolve())
