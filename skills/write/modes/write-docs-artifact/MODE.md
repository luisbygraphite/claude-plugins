---
name: write-docs-artifact
description: "코드베이스나 주제를 설명하는 개발자 문서 사이트를 claude.ai 아티팩트로 만듭니다. 레퍼런스 개발자 문서(developers.openai.com/api/docs)와 같은 셸(헤더 메뉴와 알약 버튼, 서브내비, 그룹 사이드바, TOC, 줄 번호 코드 샘플, 이전·다음)을 ~/.claude/design-system 의 ds.css 로 고정 생성하고, 정적 검사와 Playwright 렌더 검사, 레퍼런스 치수 비교를 통과한 결과만 게시합니다. \"문서 사이트 만들어줘\", \"온보딩 문서 아티팩트\", \"강의 문서로 정리\", \"개발자 문서처럼 만들어줘\", \"아티팩트로 문서화\", \"같은 형태로 문서 하나 더\" 라고 할 때 사용."
argument-hint: "[주제 또는 대상 저장소 경로 | 기존 프로젝트 폴더]"
model: opus
effort: high
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Agent, Artifact, mcp__playwright__browser_run_code_unsafe
user-invocable: true
disable-model-invocation: false
---

# 개발자 문서 사이트 아티팩트

원고(Markdown 방언)만 작성하고, 화면 구성은 `scripts/build.py` 와 `scripts/shell.html` 이 결정합니다. 같은 스크립트로 만든 문서는 항상 같은 셸, 같은 컴포넌트, 같은 치수를 가집니다.

## Source of Truth

| 대상 | 정본 |
|---|---|
| 시각 규격(토큰, 컴포넌트, 셸 기하) | `~/.claude/DESIGN.md`, `~/.claude/design-system/ds.css` |
| 문장 규칙 | `~/.claude/DOC-STYLE.md`. 이 스킬의 `references/writing-rules.md` 는 적용 목록만 둠 |
| 레이아웃 레퍼런스 | `https://developers.openai.com/api/docs/quickstart`. 치수 비교는 `scripts/compare-reference.js` |
| 원고 문법과 변환 | `scripts/build.py`. 문법 설명은 `references/authoring-format.md` |
| 셸 마크업과 동작 | `scripts/shell.html` |
| 합격 기준 | 이 문서의 "합격 기준" 절 |

디자인 시스템과 이 스킬이 충돌하면 디자인 시스템이 우선합니다. 디자인 시스템이 바뀌면 `compare-reference` 를 다시 실행해 `references/layout-contract.md` 의 실측표를 갱신합니다.

## 고정 산출물

| 영역 | 구성 | 생성 위치 |
|---|---|---|
| 헤더 | 워드마크, 가운데 메뉴(홈, 문서 드롭다운), 검은 알약 버튼, 테마 토글, 검색 버튼 | `shell.html`, `site.json` 의 `nav`, `button` |
| 서브내비 | 문서 그룹 탭. 현재 그룹에 밑줄 | `site.json` 의 `groups` |
| 사이드바 | 홈 링크, 그룹 제목, 그룹 하위 링크(들여쓰기 20px) | `site.json` 의 `home`, `groups` |
| 본문 | 제목, 리드 한 문장, `ds-prose` 본문, 이전·다음 | `pages/*.md` |
| TOC | h2 목록, 스크롤 위치 표시, 페이지 복사 | h2 `{#id}` 앵커 |
| 코드 | 제목 바, 언어 표시, 복사 버튼, 줄 번호, `tok-*` 구문 강조 | 코드 펜스 |
| 검색 | `Cmd+K` 오버레이. 페이지 제목과 h2 검색 | 자동 생성 |
| 모바일 | 1024px 미만에서 사이드바 대신 드로어 | `shell.html` |
| 모션 장면 | 페이지마다 커서 시연 장면 1개(여러 커서, 클릭, 타이핑, 끌어다 놓기). 기본 포함 | `@motion <이름>` + `motion/`, 규격은 `references/motion.md` |
| 인라인 코드 | 본문, 표, 리드의 인라인 코드는 `--color-text-danger-surface` 글자색 | `shell.html` |
| 검색 메타 | `claude:search` 메타 태그 | `site.json` 의 `search` |

스타일은 `~/.claude/design-system/ds.css` 를 빌드 시점에 인라인합니다. `shell.html` 의 보조 규칙 외에 CSS를 추가하지 않습니다.

## 절차

1. 원고 폴더를 만듭니다. 위치는 스크래치패드의 `<slug>/` 입니다.
   ```bash
   S=~/.claude/skills/write/modes/write-docs-artifact
   mkdir -p <폴더> && cp $S/templates/site.json <폴더>/ && cp -r $S/templates/pages <폴더>/
   ```
2. 자료를 조사합니다. 조사 규칙과 탐색 에이전트 지시문은 `references/research.md` 를 따릅니다.
3. `site.json`(`search` 포함)과 `pages/NN-<id>.md` 를 작성합니다. 페이지마다 `@motion` 장면을 넣고 `motion/scenes.html`, `scenes.css`, `scenes.js` 를 작성합니다(`references/motion.md`, 예제 `examples/metacommerce-mcp/`). 문법은 `references/authoring-format.md`, 문체는 `references/writing-rules.md` 를 따릅니다. 템플릿 예시 페이지는 지웁니다.
4. 빌드합니다.
   ```bash
   python3 -I $S/scripts/build.py <폴더>
   ```
5. 정적 검사를 실행합니다. `결과: 실패 0건` 이 나올 때까지 원고를 고칩니다.
   ```bash
   python3 -I $S/scripts/check_static.py <폴더>
   ```
6. 미리보기 서버와 Playwright 실행본을 준비합니다. 실행본은 Playwright MCP 허용 루트 안(작업 폴더의 `.playwright-mcp/`)에 둡니다.
   ```bash
   python3 -I $S/scripts/preview.py start <폴더>
   python3 -I $S/scripts/prepare_checks.py "$PWD/.playwright-mcp/docs-artifact"
   ```
7. `mcp__playwright__browser_run_code_unsafe` 에 `filename` 으로 `render-check.run.js` 를 실행합니다. `결과: 실패 0건` 이어야 합니다.
8. 같은 방식으로 `compare-reference.run.js` 를 실행합니다. `결과: 차이 0건 / 20개 요소` 여야 합니다.
9. 렌더 검사가 저장한 `render-light-1440.png`, `render-dark-390.png` 를 Read로 한 번씩 확인합니다.
10. 서버를 종료합니다.
    ```bash
    python3 -I $S/scripts/preview.py stop <폴더>
    ```
11. 게시합니다. 절차는 `references/verification.md` 의 "게시" 절을 따릅니다.
12. 결과를 보고합니다. 보고 형식은 이 문서 마지막 절을 따릅니다.

기존 원고를 고칠 때는 1~3단계를 건너뛰고 해당 `.md` 만 수정한 뒤 4단계부터 다시 실행합니다. 출력 `dist/index.html` 은 직접 수정하지 않습니다.

## 합격 기준

| 검사 | 명령 | 합격 |
|---|---|---|
| 정적 | `check_static.py` | 실패 0건. 경고는 사유를 보고 |
| 렌더 | `render-check.run.js` | 실패 0건(라이트·다크 × 1440·390 × 전 페이지, 검색, 드롭다운, 폰트) |
| 레퍼런스 | `compare-reference.run.js` | 차이 0건 / 20개 요소 |
| 눈 확인 | 스크린샷 2장 Read | 겹침, 잘림, 빈 영역 없음 |

하나라도 통과하지 않으면 게시하지 않습니다. 레퍼런스 사이트 접속이 실패하면 비교 결과를 "미확인"으로 보고하고 나머지 검사로 판정합니다.

## 금지

- `dist/index.html` 직접 편집, `shell.html` 에 문서별 CSS 추가
- 디자인 시스템 밖의 스타일시트, 폰트, 아이콘 사용
- 코드 펜스 없이 HTML로 코드 삽입, 제목 바 없는 코드 블록
- 비유, 과제, 요약 절, 독자 호칭, 질문형 제목
- 확인하지 않은 동작의 단정. 근거 없는 내용은 `추정` 또는 `미확인` 으로 표기
- 레퍼런스의 로고, 서체, 문구 복제

## 참고 문서

| 문서 | 내용 |
|---|---|
| `references/authoring-format.md` | 원고 문법, `site.json` 스키마, 변환 결과 |
| `references/writing-rules.md` | 문체, 표기, 근거, 문서 골격 |
| `references/research.md` | 코드베이스 조사 규칙과 탐색 에이전트 지시문 |
| `references/layout-contract.md` | 셸 구조, 디자인 시스템 클래스, 레퍼런스 실측값, 의도한 차이 |
| `references/verification.md` | 검사 명령, 출력 해석, 문제 해결, 게시 |
| `references/pitfalls.md` | 실제로 발생한 실패와 방지 규칙 |
| `references/motion.md` | 모션 장면 파일 구성, 엔진 API, 동작 규칙, Aside 확인 |
| `examples/metacommerce-mcp/` | 모션 장면 6개가 들어간 기준 예제(6페이지) |
| `tests/run_tests.py` | 스킬 자체 회귀 검사(정상 원고 통과, 위반 원고 실패). `python3 -I tests/run_tests.py` 로 실행, 32개 항목 |
| `examples/metacommerce-admin-onboarding/` | 기준 예제 원고(13페이지). 빌드 결과가 게시본과 같은 해시. 문체와 구성의 기준으로 참고 |
| `templates/` | 새 원고 시작용 `site.json` 과 문법 예시 페이지 2개 |

스킬 스크립트나 셸을 고친 뒤에는 `tests/run_tests.py` 와 예제 원고의 렌더 검사, 레퍼런스 비교를 다시 실행합니다.

## 보고 형식

1. 첫 줄에 아티팩트 링크와 버전을 씁니다.
2. 문서 구성(그룹, 페이지 수)을 표로 씁니다.
3. 검사 결과를 명령별 한 줄로 씁니다(정적 실패 수, 렌더 실패 수, 레퍼런스 차이 수).
4. `추정`, `미확인` 항목과 확인 방법을 씁니다.
5. 게시 페이지 자체를 열어 보지 않았으면 그 사실을 씁니다.
