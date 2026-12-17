# 검증과 게시

검증은 정적 검사, 렌더 검사, 레퍼런스 비교, 눈 확인 4단계입니다. 모든 단계를 통과한 빌드만 게시합니다.

## 정적 검사

```bash 정적 검사
S=~/.claude/skills/write/modes/write-docs-artifact
python3 -I $S/scripts/check_static.py <폴더>
```

```text 합격 출력 예
info 페이지 13개, 코드 샘플 128개(줄 번호 115), 토큰 2171개, 크기 591KB
결과: 실패 0건, 경고 0건
```

| 검사 대상 | 실패 조건 |
|---|---|
| 문서 머리 | 1행이 `# 제목` 아님, 2행이 `lead:` 아님 |
| h2 | `{#id}` 없음, 제목에 번호, h2가 하나도 없음 |
| 문체 | 비유어, 금지 표현("이 문서는" 등), 평서형 종결(`했다.` 등), em dash |
| 링크 | 없는 문서 id로 연결 |
| 코드 펜스 | 닫히지 않음 |
| 빌드 HTML | 태그 짝 불일치, 끊긴 내부 링크, 스프라이트에 없는 아이콘, 변환 안 된 마크다운 기호, `</code>` 뒤 조사 공백 |
| 셸 요소 | 헤더 메뉴, 검색, 검색 오버레이, 서브내비, 사이드바 홈과 그룹, TOC, 페이지 복사, 이전·다음, 드로어 중 누락. `site.json` 에 `button` 이 있으면 알약 버튼 |
| 코드 | 제목 바 없는 `pre.ds-code`, 코드가 있는데 강조 토큰 0개 |
| 크기 | 15MB 초과 |

| 경고 조건 | 처리 |
|---|---|
| 리드 두 문장 이상 | 한 문장으로 줄임 |
| 절 형태 제목(`하는`, `되는`, `하면` 등으로 끝남) | 사전형 명사로 바꿈 |
| `## 더 보기` 없음(홈 제외) | 관련 문서 2~4개 추가 |
| 콜아웃이 h2 수보다 많음 | 본문 문단이나 표로 옮김 |

## 미리보기 서버

Playwright는 `file://` 주소를 열 수 없으므로 로컬 정적 서버로 렌더링합니다.

```bash 서버 시작과 실행본 생성
python3 -I $S/scripts/preview.py start <폴더>
python3 -I $S/scripts/prepare_checks.py "$PWD/.playwright-mcp/docs-artifact"
```

- `preview.py start` 는 `dist/preview.html`(아티팩트 게시 골격과 같은 doctype, viewport)을 만들고 `127.0.0.1:48731` 에서 `dist/` 를 엽니다.
- 같은 포트에 이 원고의 서버가 이미 있으면 재사용합니다. 다른 포트는 세 번째 인자로 지정합니다.
- `prepare_checks.py` 는 브라우저 캐시를 피하는 `?v=<시각>` 주소를 넣은 실행본을 만듭니다. 빌드할 때마다 다시 실행합니다.
- 실행본 폴더는 Playwright MCP 허용 루트 안이어야 합니다. 작업 폴더의 `.playwright-mcp/` 는 보통 gitignore 대상입니다(`git check-ignore -v` 로 확인).

## 렌더 검사

`mcp__playwright__browser_run_code_unsafe` 를 `filename` 인자로 호출합니다.

```text 호출
filename: <작업 폴더>/.playwright-mcp/docs-artifact/render-check.run.js
```

```text 합격 출력 예
info pages 13
info 검색 "시작하기 전에" 1건
결과: 실패 0건
```

| 검사 | 조건 |
|---|---|
| 범위 | 라이트, 다크 × 1440px, 390px × 전 페이지 |
| 페이지 전환 | 해시 이동 후 해당 문서만 표시 |
| 가로 넘침 | `body.scrollWidth - clientWidth` 0 |
| TOC | 링크 1개 이상 |
| 테마 | 배경이 라이트 `rgb(255, 255, 255)`, 다크 `rgb(0, 0, 0)`. 제목 색이 배경과 다름 |
| 코드 | 코드 샘플이 있으면 `tok-*` 토큰 존재 |
| 셸 표시 | 1440px에서 가운데 메뉴, 검색, 서브내비, 사이드바 표시와 햄버거 숨김. 390px에서 햄버거 표시와 사이드바 숨김 |
| 글꼴 | Pretendard Variable 로드 |
| 검색 | 첫 h2 제목으로 검색해 결과 1건 이상, ESC로 닫힘 |
| 드롭다운 | 헤더 "문서" 메뉴 hover 시 표시 |
| 콘솔 | 오류 0건 |

검사가 끝나면 `render-light-1440.png`, `render-light-390.png`, `render-dark-1440.png`, `render-dark-390.png` 가 실행본 폴더에 저장됩니다.

## 레퍼런스 비교

```text 호출
filename: <작업 폴더>/.playwright-mcp/docs-artifact/compare-reference.run.js
```

```text 합격 출력 예
same header
same header.logo
...
결과: 차이 0건 / 20개 요소 (글꼴 계열은 비교 제외: 레퍼런스 전용 서체, 이 문서는 Pretendard)
```

| 출력 | 의미 | 처리 |
|---|---|---|
| `same` | 높이, 글자 크기, 줄 높이, 굵기, 모서리, 여백이 같음 | 없음 |
| `DIFF <요소> <속성>: ref=… ours=…` | 값이 다름 | 셸 마크업이나 `site.json` 확인. 디자인 시스템 규격 차이면 `layout-contract.md` 의 의도한 차이 표에 기록 |
| `MISSING <요소>` | 이 문서에 요소가 없음 | 셸 요소 누락. `site.json` 의 `nav`, `button` 확인 |
| `ref-missing <요소>` | 레퍼런스 구조가 바뀌어 요소를 못 찾음 | `compare-reference.js` 의 레퍼런스 탐색식 갱신 |

레퍼런스 사이트 접속에 실패하면 비교 결과를 "미확인"으로 보고합니다.

## 눈 확인

렌더 검사 스크린샷 가운데 `render-light-1440.png`, `render-dark-390.png` 를 Read로 확인합니다.

| 확인 항목 | 기준 |
|---|---|
| 헤더 | 워드마크, 가운데 메뉴, 알약 버튼, 테마, 검색이 한 줄 |
| 본문 | 표, 코드 샘플, 단계 목록이 겹치지 않음 |
| 다크 | 글자, 표 테두리, 코드 강조 색이 배경과 구분됨 |
| 모바일 | 코드와 표는 자기 영역 안에서만 가로 스크롤 |

## 서버 종료

```bash 서버 종료
python3 -I $S/scripts/preview.py stop <폴더>
```

## 게시

1. 같은 대화에서 처음 게시하면 Artifact 도구 규약에 따라 `action: "quickstart"`(`intent: "other"`)를 한 번 호출합니다. 디자인 지침은 이 스킬과 디자인 시스템이 대신합니다.
2. 첫 게시는 `file_path` 에 `dist/index.html`, `icon` 에 `book`, `description` 에 한 문장, `files` 에 폰트 2개를 지정합니다.
   ```json files 인자
   {
     "fonts/PretendardVariable.woff2": "<폴더>/dist/fonts/PretendardVariable.woff2",
     "fonts/JetBrainsMono-Variable.woff2": "<폴더>/dist/fonts/JetBrainsMono-Variable.woff2"
   }
   ```
3. 재게시는 같은 `file_path` 로 호출합니다. `icon`, `files` 는 생략하면 기존 값이 유지됩니다.
4. 다른 대화에서 만든 아티팩트를 갱신하면 `action: "read"` 로 먼저 읽고 `url` 을 지정해 게시합니다.
5. 게시 결과의 버전 번호를 보고에 씁니다.

## 문제 해결

| 증상 | 원인 | 해결 |
|---|---|---|
| Playwright `Access to "file:" protocol is blocked` | 파일 주소 차단 | `preview.py start` 로 서버 사용 |
| `File access denied ... outside allowed roots` | 실행본이 허용 루트 밖 | 실행본 폴더를 작업 폴더의 `.playwright-mcp/` 아래로 지정 |
| 스크린샷이 이전 빌드 | 브라우저 캐시 | `prepare_checks.py` 재실행으로 `?v=` 갱신 |
| `서버 시작 실패` | 포트 사용 중 | 다른 포트 지정, 또는 `lsof -nP -iTCP:<포트> -sTCP:LISTEN` 확인 |
| 줄 번호 없음 | `pre` 에 `ds-code` 클래스 누락 | `build.py` 의 `code_block()` 확인 |
| 드로어 그룹 간격 없음 | 그룹이 한 `section` 에 있음 | 그룹마다 `section` 분리 |
| `require is not defined` | MCP 코드 실행 환경에 Node 모듈 없음 | 파일 읽기 대신 `filename` 인자로 실행본 전달 |
