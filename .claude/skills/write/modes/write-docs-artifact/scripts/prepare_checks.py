#!/usr/bin/env python3
"""Playwright MCP 실행본 생성기.

사용법: python3 -I prepare_checks.py <출력 폴더> [포트]
render-check.js, compare-reference.js 의 자리표시자(__URL__, __SHOT_DIR__)를 채워
<출력 폴더>/render-check.run.js, compare-reference.run.js 로 씁니다.

Playwright MCP 는 허용 루트(보통 현재 작업 폴더) 안의 파일만 실행하므로
출력 폴더는 <작업 폴더>/.playwright-mcp/docs-artifact 처럼 gitignore 된 경로를 씁니다.
"""
import pathlib
import sys
import time

SCRIPTS = pathlib.Path(__file__).resolve().parent

if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = pathlib.Path(sys.argv[1]).resolve()
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 48731
    out.mkdir(parents=True, exist_ok=True)
    url = f'http://127.0.0.1:{port}/preview.html?v={int(time.time())}'
    for name in ('render-check.js', 'compare-reference.js'):
        src = (SCRIPTS / name).read_text()
        run = out / name.replace('.js', '.run.js')
        run.write_text(src.replace('__URL__', url).replace('__SHOT_DIR__', str(out)))
        print(run)
