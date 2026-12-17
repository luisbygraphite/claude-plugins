# 실패 사례

2026-10-13 온보딩 문서 작성에서 실제로 발생한 실패와 재발 방지 규칙입니다. 각 규칙은 스크립트 검사나 빌드 동작으로 고정했습니다.

| 실패 | 원인 | 방지 규칙 | 고정 위치 |
|---|---|---|---|
| TOC, 사이드바가 없는 단일 열 화면 | 디자인 시스템 토큰만 가져오고 셸 없이 직접 조립 | 셸은 `shell.html` 만 사용 | `build.py`, `check_static.py` 셸 요소 검사 |
| 코드 블록이 단색 | `tok-*` 강조 미적용 | 모든 코드 펜스를 언어별 강조 | `build.py` `highlight()`, 토큰 0개 검사 |
| 조사가 줄 첫머리로 떨어짐 | `` `x` 를 `` 처럼 백틱과 조사 사이 공백, `keep-all` 줄바꿈 | 조사와 괄호 붙여쓰기 | `build.py` `normalize()`, 공백 검사 |
| 비유 위주 설명(봉투, 상자, 검문소) | 신입 대상 설명을 비유로 작성 | 기술 용어만 사용 | `check_static.py` 비유어 검사 |
| 절 형태, 번호 붙은 제목 | "요청이 내려가는 4개 층", "1단계 server.ts" | 사전형 명사 1~3단어 | `check_static.py` 제목 검사 |
| 헤더가 레퍼런스와 다름 | 가운데 메뉴, 알약 버튼, 검색 누락 | `site.json` `nav`, `button` 필수 구성 | `check_static.py`, `compare-reference.js` |
| 사이드바 들여쓰기 차이 | 그룹 하위 링크에 `data-depth="2"` 누락 | 그룹 하위 링크 자동 부여 | `build.py` |
| 줄 번호 미표시 | `pre` 에 `ds-code` 클래스 누락 | `ds-code-sample__pre ds-code` 함께 부여 | `build.py` |
| 표 첫 열 식별자 줄바꿈 | 좁은 첫 열에서 `fb-search-layout` 이 둘로 나뉨 | 첫 열 코드 `nowrap` | `shell.html` 보조 CSS |
| 드로어 그룹 간격 없음 | 모든 그룹을 한 `section` 에 넣음 | 그룹마다 `section` | `build.py` |
| 사실과 다른 서술 | 확인 창 순서, prop 이름, 함수 이름을 추측으로 작성 | 조사 후 작성, 정정 절 반영 | `references/research.md` |
| 발췌 코드 재구성 | 두 줄을 한 줄로 합치거나 버튼 문구를 임의로 넣음 | 원문 복사, 생략은 `// ...` | `references/writing-rules.md` |
| 근거 없는 이유 서술 | "URL 길이를 줄이기 위해" | 근거 없으면 삭제 또는 `(추정)` | `references/writing-rules.md` |
| 렌더 확인 없이 게시 | `file://` 미리보기 차단 후 확인 생략 | 서버로 렌더 검사 후 게시 | `preview.py`, `render-check.js` |
| 이전 빌드 스크린샷 | 브라우저 캐시 | 실행본마다 `?v=` 갱신 | `prepare_checks.py` |
| 비교 스크립트 오탐 | 모드 문자열 `'box'` 에 `x` 포함, 숨은 요소 선택 | 모드는 쉼표 분리, 표시 요소만 선택 | `compare-reference.js` |
| 같은 포트 재시작 실패 | 종료 직후 같은 포트 바인딩 | 살아 있는 서버 재사용, 시작 실패 감지 | `preview.py` |
| 모션 스타일 미적용 | `dist/index.html` 은 `<head>` 없는 조각이라 `</head>` 치환이 무시됨 | 셸의 `/*MO_CSS*/` 자리에 주입 | `build.py` `motion()` |
| 인라인 코드 색 미적용 | 같은 특이도의 `.ds-prose` 규칙이 뒤에서 덮어씀 | `.ds-article .ds-prose` 로 특이도 상향 | `shell.html` |
| 미리보기 글자 깨짐 | `index.html` 직접 열면 charset 없음 | `preview.html` 로 확인 | `preview.py` |
