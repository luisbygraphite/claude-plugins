---
name: code-changelog
description: "Records every AI-made code change as a Markdown entry under reviews/ and serves a dark-mode HTML viewer so the history can be read in the browser. Use when the user wants a reviewable log of AI code changes, a change history browser, or a per-edit MD record with a local server."
version: "1.0.0"
license: MIT
---

# Code Changelog with HTML Viewer

AI가 만든 모든 코드 변경사항을 `reviews/` 폴더에 MD 파일로 기록하고, HTML 뷰어로 브라우저에서 확인한다. 매 수정마다 문서가 생기고, 저장 시 뷰어 인덱스가 자동 갱신된다.

## When to Use

- AI 수정 내역을 사람이 읽을 수 있는 형태로 남기고 싶을 때 (프로젝트별 변경 이력).
- 브라우저에서 변경 이력을 넘겨보는 뷰어가 필요할 때.
- 매 수정마다 `reviews/YYYYMMDD_HHMMSS.md` 파일을 만들고 싶을 때.
- GitHub Pages / Netlify / Vercel로 변경 이력 사이트를 배포하려 할 때.

## Workflow

1. **초기 설정**
   ```bash
   python3 create_changelog.py
   ```

2. **변경사항 기록** — 코드에서 로거를 사용한다.
   ```python
   from code_changelog_tracker import CodeChangeLogger

   logger = CodeChangeLogger("프로젝트명", user_request="요구사항")
   logger.log_file_creation("main.py", "코드", "이유")
   logger.log_file_modification("auth.py", "old", "new", "암호화 추가")
   logger.log_file_deletion("old_file.py", "이유")
   logger.save_and_build()  # MD 저장 + SUMMARY + index.html 자동 갱신
   ```
   - `save_and_build()` 호출 시 index.html이 자동 업데이트된다 (파일 목록, 최신 문서 기본 표시).

3. **서버 실행**
   ```bash
   cd reviews && python3 -m http.server 4000
   # http://localhost:4000 에서 확인
   # 백그라운드: cd reviews && python3 -m http.server 4000 &
   ```
   | 작업 | 명령어 |
   |------|--------|
   | 서버 시작 | `cd reviews && python3 -m http.server 4000` |
   | 백그라운드 | `cd reviews && python3 -m http.server 4000 &` |
   | 포트 변경 | `python3 -m http.server 3000` |
   | 서버 종료 | `lsof -ti:4000 \| xargs kill -9` |

4. **확인** — 브라우저에서 파일 목록과 렌더링된 MD를 확인한다.

5. **배포 (선택)**
   - GitHub Pages: `git subtree push --prefix reviews origin gh-pages`
   - Netlify: Publish directory `reviews`
   - Vercel: `vercel reviews`

## Output / Deliverables

- `reviews/YYYYMMDD_HHMMSS.md` — 수정 1회당 변경 이력 문서 1개.
- `reviews/SUMMARY.md` — 네비게이션 (자동 생성).
- `reviews/index.html` — HTML 뷰어 (자동 생성/갱신). 다크 모드 GitHub 스타일 UI, Markdown 렌더링(marked.js), 코드 하이라이팅.
- `reviews/README.md` — 폴더 안내.
- 프로젝트 구조:
  ```
  project/
  ├── reviews/
  │   ├── index.html          # HTML 뷰어 (자동 생성/갱신)
  │   ├── README.md
  │   ├── SUMMARY.md           # 네비게이션 (자동 생성)
  │   └── 20260406_140000.md  # 변경 이력
  ├── code_changelog_tracker.py
  └── create_changelog.py
  ```

## Constraints & Error Handling

- **포트 충돌**: 다른 포트 사용 또는 `lsof -ti:4000 | xargs kill -9`.
- **파일 미표시**: `logger.save_and_build()` 재실행으로 index.html 재생성.
- **렌더링 오류**: 브라우저 캐시 삭제 (Cmd+Shift+R).
- 변경 이력 MD를 손으로 고치지 않는다. 다음 `save_and_build()`에서 인덱스가 어긋난다.
