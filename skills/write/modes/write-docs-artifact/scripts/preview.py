#!/usr/bin/env python3
"""로컬 미리보기 서버.

사용법:
  python3 -I preview.py start <프로젝트 폴더> [포트]   # 기본 포트 48731
  python3 -I preview.py stop <프로젝트 폴더>

start: dist/preview.html(아티팩트 게시 골격과 같은 doctype, viewport)을 만들고
       127.0.0.1 에서 dist 폴더를 정적 서버로 엽니다. 브라우저 캐시를 피하려면 주소에 ?v=<시각>을 붙입니다.
stop : 서버를 종료하고 preview.html 과 pid 파일을 지웁니다.
Playwright 는 file:// 주소를 열 수 없으므로 렌더 검사는 이 서버로 합니다.
"""
import os
import pathlib
import signal
import subprocess
import sys
import time
import urllib.request

SKELETON = ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><link rel="icon" href="data:,"></head><body>{}</body></html>')


def start(root, port):
    dist = root / 'dist'
    page = dist / 'index.html'
    if not page.exists():
        raise SystemExit('dist/index.html 없음. build.py 먼저 실행')
    (dist / 'preview.html').write_text(SKELETON.format(page.read_text()))
    pid_file = dist / '.preview.pid'
    url = f'http://127.0.0.1:{port}/preview.html'
    if pid_file.exists():
        pid, old_port = (int(v) for v in pid_file.read_text().split())
        if _alive(pid) and old_port == port:
            print(f'ok {url}?v={int(time.time())}  (pid {pid}, 기존 서버 재사용)')
            return
        stop(root, quiet=True)
        (dist / 'preview.html').write_text(SKELETON.format(page.read_text()))
        time.sleep(0.5)
    proc = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '--bind', '127.0.0.1', '--directory', str(dist)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    pid_file.write_text(f'{proc.pid} {port}')
    for _ in range(25):
        if proc.poll() is not None:
            pid_file.unlink()
            raise SystemExit(f'서버 시작 실패(포트 {port} 사용 중일 수 있음). 다른 포트를 인자로 지정')
        try:
            urllib.request.urlopen(url, timeout=1)
            print(f'ok {url}?v={int(time.time())}  (pid {proc.pid})')
            return
        except Exception:
            time.sleep(0.2)
    raise SystemExit(f'서버 응답 없음: {url}')


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop(root, quiet=False):
    dist = root / 'dist'
    pid_file = dist / '.preview.pid'
    if pid_file.exists():
        pid = int(pid_file.read_text().split()[0])
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        pid_file.unlink()
    preview = dist / 'preview.html'
    if preview.exists():
        preview.unlink()
    if not quiet:
        print('stopped')


if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('start', 'stop'):
        raise SystemExit(__doc__)
    project = pathlib.Path(sys.argv[2]).resolve()
    if sys.argv[1] == 'start':
        start(project, int(sys.argv[3]) if len(sys.argv) > 3 else 48731)
    else:
        stop(project)
