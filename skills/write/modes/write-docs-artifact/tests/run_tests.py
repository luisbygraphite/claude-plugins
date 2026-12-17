#!/usr/bin/env python3
"""write-docs-artifact 스킬 회귀 검사.

사용법: python3 -I tests/run_tests.py
정상 템플릿은 빌드와 정적 검사를 통과하고, 위반 원고는 정해진 실패를 내는지 확인합니다.
"""
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
results = []


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(*args):
    proc = subprocess.run([sys.executable, '-I', *map(str, args)], capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def case(name, ok, detail=''):
    results.append((name, ok, detail))


def copy_project(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('dist'))
    return dst


def main():
    build = load('build')
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='docs-artifact-test-'))
    try:
        # 정상 템플릿 빌드와 정적 검사
        proj = tmp / 'template'
        proj.mkdir()
        shutil.copy(ROOT / 'templates/site.json', proj)
        shutil.copytree(ROOT / 'templates/pages', proj / 'pages')
        code, out = run(SCRIPTS / 'build.py', proj)
        case('템플릿 빌드 성공', code == 0, out.strip().splitlines()[-1] if out else '')
        code, out = run(SCRIPTS / 'check_static.py', proj)
        case('템플릿 정적 검사 실패 0건', code == 0 and '실패 0건' in out, out.strip().splitlines()[-1])
        html = (proj / 'dist/index.html').read_text()
        for needle, label in [
            ('class="ds-nav__link"', '헤더 메뉴'),
            ('class="ds-header__search"', '검색 버튼'),
            ('class="ds-sidebar__home"', '사이드바 홈'),
            ('data-depth="2"', '사이드바 들여쓰기'),
            ('ds-code-sample__pre ds-code', '코드 줄 번호 클래스'),
            ('class="ds-steps"', '단계 목록'),
            ('class="ds-icon-item"', '더 보기 링크 목록'),
            ('class="ds-alert ds-notice" data-variant="soft" data-color="warning"', '주의 콜아웃'),
            ('ds-search-overlay__hit', '검색 결과 항목'),
        ]:
            case(f'템플릿 출력에 {label}', needle in html)
        case('폰트 복사', (proj / 'dist/fonts/PretendardVariable.woff2').exists())

        # 위반 원고의 빌드 실패와 정적 검사 실패 항목
        bad = copy_project(ROOT / 'tests/fixtures/bad-content', tmp / 'bad-content')
        code, out = run(SCRIPTS / 'build.py', bad)
        case('리드 누락 시 빌드 실패', code != 0 and 'lead:' in out, out.strip().splitlines()[-1] if out else '')
        code, out = run(SCRIPTS / 'check_static.py', bad)
        expected = ['둘째 줄이 "lead:', 'h2에 {#id} 앵커 없음', '제목에 번호', '비유 표현 "봉투"', '금지 표현 "이 문서는"',
                    'em dash', '평서형 종결', '없는 문서 링크 #lesson99', '제목이 절 형태']
        case('위반 원고 정적 검사 종료 코드 1', code == 1)
        for e in expected:
            case(f'위반 검출 {e}', e in out)

        # 누락 문서, 닫히지 않은 펜스, 콜아웃 종류 구조 오류
        miss = copy_project(ROOT / 'templates', tmp / 'missing')
        site = json.loads((miss / 'site.json').read_text())
        site['groups'][0]['pages'].append('ghost')
        (miss / 'site.json').write_text(json.dumps(site, ensure_ascii=False))
        code, out = run(SCRIPTS / 'build.py', miss)
        case('site.json 에만 있는 문서 검출', code != 0 and "['ghost']" in out)

        fence = copy_project(ROOT / 'templates', tmp / 'fence')
        page = fence / 'pages/01-guide.md'
        page.write_text(page.read_text() + '\n```ts\nconst a = 1;\n')
        code, out = run(SCRIPTS / 'build.py', fence)
        case('닫히지 않은 코드 펜스 검출', code != 0 and '닫히지 않음' in out)

        kind = copy_project(ROOT / 'templates', tmp / 'kind')
        page = kind / 'pages/01-guide.md'
        page.write_text(page.read_text() + '\n:::tip 잘못된 종류\n본문\n:::\n')
        code, out = run(SCRIPTS / 'build.py', kind)
        case('잘못된 콜아웃 종류 검출', code != 0 and 'note 또는 warn' in out)

        # 변환 함수 단위 동작
        hl = build.highlight('const a = foo(1); // 주석', 'ts')
        case('ts 강조 키워드, 함수, 숫자, 주석',
             all(t in hl for t in ['tok-k">const', 'tok-f">foo', 'tok-n">1', 'tok-c">// 주석']))
        hl = build.highlight('<fb-table :columns="columns"></fb-table>', 'html')
        case('html 강조 태그, 속성, 문자열', all(t in hl for t in ['tok-t">&lt;fb-table', 'tok-v"> :columns', 'tok-s">"columns"']))
        norm = build.normalize('`x` 를 사용합니다. 요청 본문 (body)\n```ts\n`y` 를 유지\n```')
        case('조사와 괄호 붙여쓰기', '`x`를 사용' in norm and '본문(body)' in norm)
        case('코드 펜스 안은 정규화 제외', '`y` 를 유지' in norm)
        block = build.code_block('ts', '// src/a.ts:1-3\nconst a = 1;')
        case('경로 주석을 코드 제목으로 이동', 'ds-code-sample__title">src/a.ts:1-3<' in block and '// src/a.ts' not in block)
        block = build.code_block('text 구조', 'a\nb')
        case('text 코드는 줄 번호 없음', 'data-line-numbers' not in block and '구조' in block)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    width = max(len(n) for n, _, _ in results)
    fails = 0
    for name, ok, detail in results:
        fails += 0 if ok else 1
        print(f'{"PASS" if ok else "FAIL"}  {name.ljust(width)}  {detail}')
    print(f'결과: {len(results) - fails}/{len(results)} 통과')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
