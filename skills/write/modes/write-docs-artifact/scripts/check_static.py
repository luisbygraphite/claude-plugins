#!/usr/bin/env python3
"""문서 사이트 정적 검사.

사용법: python3 -I check_static.py <프로젝트 폴더>
원고(pages/*.md)와 빌드 결과(dist/index.html)를 함께 검사합니다.
실패 항목이 있으면 종료 코드 1을 반환합니다.
"""
import html.parser
import json
import pathlib
import re
import sys

METAPHOR = ['비유', '봉투', '바구니', '상자', '검문소', '두뇌', '레고', '전화선', '메모장', '도구함', '계산기', '안내도', '물을 붓']
HEADING_CLAUSE = re.compile(r'(는|하면|되면|이면|인가|일까|나요|할 수|\?)$')
BANNED_PROSE = ['이 문서는', '살펴보겠습니다', '알아보겠습니다', '마무리하며', '결론적으로', '사실상', '완전히', '무려', '놀랍게도']
VOID = {'br', 'img', 'input', 'meta', 'link', 'hr', 'path', 'circle', 'use', 'rect', 'source'}


class TagChecker(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f'</{tag}> 짝 불일치 (열린 태그: {self.stack[-3:]})')


def check(root):
    fails, warns, info = [], [], []
    site = json.loads((root / 'site.json').read_text())
    pages = sorted((root / 'pages').glob('*.md'))
    page_ids = {p.stem.split('-', 1)[1] for p in pages}

    # 원고 검사
    for f in pages:
        md = f.read_text()
        lines = md.split('\n')
        if not lines[0].startswith('# '):
            fails.append(f'{f.name}:1 첫 줄이 "# 제목" 형식이 아님')
        if len(lines) < 2 or not lines[1].startswith('lead: '):
            fails.append(f'{f.name}:2 둘째 줄이 "lead: 한 문장" 형식이 아님')
        elif lines[1].count('니다.') > 1:
            warns.append(f'{f.name}:2 리드가 두 문장 이상')
        in_code, fence_open = False, 0
        h2 = 0
        for n, ln in enumerate(lines, 1):
            if ln.startswith('```'):
                in_code = not in_code
                fence_open = n if in_code else 0
                continue
            if in_code:
                continue
            m = re.match(r'^(#{2,4}) (.*?)(\s*\{#[\w-]+\})?$', ln)
            if m:
                text = m.group(2).strip()
                if m.group(1) == '##':
                    h2 += 1
                    if not m.group(3):
                        fails.append(f'{f.name}:{n} h2에 {{#id}} 앵커 없음: {text}')
                if HEADING_CLAUSE.search(text):
                    warns.append(f'{f.name}:{n} 제목이 절 형태: {text}')
                if re.match(r'^\d', text):
                    fails.append(f'{f.name}:{n} 제목에 번호: {text}')
            for word in METAPHOR:
                if word in ln:
                    fails.append(f'{f.name}:{n} 비유 표현 "{word}"')
            for word in BANNED_PROSE:
                if word in ln:
                    fails.append(f'{f.name}:{n} 금지 표현 "{word}"')
            if '—' in ln or '―' in ln:
                fails.append(f'{f.name}:{n} em dash')
            if re.search(r'(했다|됐다|한다|이다|없다)\.(\s|$)', ln) and not ln.startswith('|'):
                fails.append(f'{f.name}:{n} 평서형 종결')
            for target in re.findall(r'\]\(#([\w-]+)\)', ln):
                if target.startswith('lesson') or target in page_ids:
                    if target not in page_ids:
                        fails.append(f'{f.name}:{n} 없는 문서 링크 #{target}')
        if fence_open:
            fails.append(f'{f.name}:{fence_open} 닫히지 않은 코드 블록')
        if h2 == 0:
            fails.append(f'{f.name} h2 없음 (TOC가 비게 됨)')
        if '## 더 보기' not in md and f.stem.split('-', 1)[1] != site['home']:
            warns.append(f'{f.name} "## 더 보기" 절 없음')
        callouts = len(re.findall(r'^:::(note|warn) ', md, re.M))
        if callouts > max(2, h2):
            warns.append(f'{f.name} 콜아웃 {callouts}개 (h2 {h2}개 대비 과다)')

    # 빌드 결과 검사
    dist = root / 'dist/index.html'
    if not dist.exists():
        fails.append('dist/index.html 없음. build.py 먼저 실행')
        return fails, warns, info
    s = dist.read_text()
    body = s[s.find('<header class="ds-header">'):]
    p = TagChecker()
    p.feed(body)
    fails += [f'index.html {e}' for e in p.errors[:5]]
    if p.stack:
        fails.append(f'index.html 닫히지 않은 태그 {p.stack[:5]}')
    ids = set(re.findall(r'id="([\w-]+)"', s)) | set(re.findall(r'data-page="([\w-]+)"', body))
    for target in sorted(set(re.findall(r'href="#([\w-]+)"', body)) - ids - {'top'}):
        fails.append(f'index.html 끊긴 내부 링크 #{target}')
    for icon in set(re.findall(r'href="#(i-[\w-]+)"', body)):
        if f'id="{icon}"' not in s:
            fails.append(f'index.html 스프라이트에 없는 아이콘 {icon}')
    noncode = re.sub(r'<pre[\s\S]*?</pre>|<code>[\s\S]*?</code>', '', body)
    if re.search(r'\*\*|```|:::|\]\(#', noncode):
        fails.append('index.html 변환되지 않은 마크다운 기호')
    spaced = re.findall(r'</code> (을|를|이|가|은|는|의|와|과|로|에|에서|으로)[ .,]', body)
    if spaced:
        fails.append(f'index.html 식별자와 조사 사이 공백 {len(spaced)}건')
    if '—' in s:
        fails.append('index.html em dash')

    required = {
        '헤더 메뉴(ds-nav__link)': 'class="ds-nav__link"',
        '헤더 검색(ds-header__search)': 'class="ds-header__search"',
        '검색 오버레이(ds-search-overlay)': 'class="ds-search-overlay"',
        '서브내비(ds-subnav__link)': 'class="ds-subnav__link"',
        '사이드바 홈(ds-sidebar__home)': 'class="ds-sidebar__home"',
        '사이드바 그룹(ds-sidebar__group-title)': 'class="ds-sidebar__group-title"',
        'TOC(ds-toc__link)': 'class="ds-toc__link"',
        '페이지 복사(ds-copy-page)': 'class="ds-copy-page"',
        '이전 다음(ds-pager__link)': 'class="ds-pager__link"',
        '드로어(ds-drawer__link)': 'class="ds-drawer__link"',
    }
    for label, needle in required.items():
        if needle not in body:
            fails.append(f'index.html 셸 요소 누락: {label}')
    if site.get('button') and 'data-variant="solid" data-color="primary" data-size="lg" data-pill' not in body:
        fails.append('index.html 헤더 알약 버튼 누락')

    samples = body.count('class="ds-code-sample"')
    bare = len(re.findall(r'<pre class="ds-code"', body))
    if bare:
        fails.append(f'index.html 제목 바 없는 코드 블록 {bare}개')
    numbered = body.count('data-line-numbers')
    toks = body.count('class="tok-')
    if numbered and toks == 0:
        fails.append('index.html 구문 강조 토큰 0개')
    if 'fonts/PretendardVariable.woff2' in s and not (root / 'dist/fonts/PretendardVariable.woff2').exists():
        fails.append('dist/fonts 폰트 파일 누락')
    size = len(s.encode())
    if size > 15 * 1024 * 1024:
        fails.append(f'index.html 크기 {size // 1024}KB, 16MB 한도 근접')

    info.append(f'페이지 {len(pages)}개, 코드 샘플 {samples}개(줄 번호 {numbered}), 토큰 {toks}개, 크기 {size // 1024}KB')
    return fails, warns, info


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('사용법: python3 -I check_static.py <프로젝트 폴더>')
    fails, warns, info = check(pathlib.Path(sys.argv[1]).resolve())
    for line in info:
        print('info', line)
    for line in warns:
        print('warn', line)
    for line in fails:
        print('FAIL', line)
    print(f'결과: 실패 {len(fails)}건, 경고 {len(warns)}건')
    sys.exit(1 if fails else 0)
