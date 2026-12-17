# 레이아웃 계약

문서 사이트의 화면 구성은 레퍼런스 개발자 문서(`https://developers.openai.com/api/docs/quickstart`)의 셸을 디자인 시스템 클래스로 재현한 것입니다. 디자인 시스템(`~/.claude/design-system/ds.css`)의 문서 셸 규격이 레퍼런스 치수와 같으므로, 이 스킬은 셸 요소를 빠짐없이 배치하는 것만 책임집니다.

## 셸 구성

| 레퍼런스 요소 | 디자인 시스템 클래스 | 생성 위치 |
|---|---|---|
| 상단 헤더(64px) | `.ds-header`, `.ds-header__inner` | `shell.html` |
| 로고 | `.ds-header__logo` > `.ds-header__wordmark`(텍스트) | `site.json` `title` |
| 가운데 메뉴 Home, API, ChatGPT, Resources | `.ds-nav` > `.ds-nav__item` > `.ds-nav__link`, `.ds-nav__menu` | `site.json` `nav` |
| 활성 메뉴 회색 배경 | `.ds-nav__link[aria-current]` | 스크립트 `showPage()` |
| API Dashboard 버튼 | `.ds-btn[data-variant=solid][data-color=primary][data-size=lg][data-pill]` | `site.json` `button` |
| 테마 토글(16px 아이콘) | `.ds-theme-toggle.ds-header__theme` | `shell.html` |
| 검색 버튼(44px 원형, 1536px 이상 검색창) | `.ds-header__search` + `.ds-search-overlay` | `shell.html`, 검색 결과는 빌드 시 생성 |
| 서브내비 Overview, Models … (48px, 회색 배경) | `.ds-subnav` > `.ds-subnav__link` > `__label`, `__bar` | `site.json` `groups` |
| 왼쪽 사이드바 Home + 그룹 | `.ds-sidebar__home`, `.ds-sidebar__group`, `__group-title`, `.ds-sidebar__link[data-depth="2"]` | `site.json` `home`, `groups` |
| 본문 제목, 리드 | `.ds-article__title`, `.ds-article__lead` | 원고 1~2행 |
| 본문 | `.ds-prose` | 원고 |
| 코드 샘플(제목 바, 언어 선택, 복사, 줄 번호) | `.ds-code-sample` > `__header`(`__title`, `__select`, `__copy`) + `pre.ds-code-sample__pre.ds-code[data-line-numbers]` | 코드 펜스 |
| 아이콘 링크 목록 | `.ds-icon-items` > `.ds-icon-item` | `## 더 보기` 링크 목록 |
| 오른쪽 TOC, Copy Page | `.ds-toc` > `__track`, `__thumb`, `__link`, `.ds-copy-page` | h2 앵커 |
| 하단 Next | `.ds-pager` > `.ds-pager__link[data-dir=next]` | 문서 순서 |
| 모바일 메뉴 | `.ds-header__burger`, `.ds-drawer` | `shell.html` |

## 레퍼런스 실측값

1440px 너비, 라이트 테마, `scripts/compare-reference.js` 기준입니다. 20개 요소 모두 레퍼런스와 같은 값입니다(2026-10-13 측정, 차이 0건).

| 요소 | 높이 | 글자 | 굵기 | 모서리 | 여백 |
|---|---|---|---|---|---|
| 헤더 | 64px | 16/24px | 400 | 0 | 0 |
| 헤더 메뉴 링크 | 28px | 14/20px | 400 | 8px | 4px 10px |
| 헤더 활성 메뉴 | 28px | 14/20px | 400 | 8px | 4px 10px, 배경 회색 |
| 헤더 알약 버튼 | 36px | 14/14px | 500 | 9999px | 0 16px |
| 테마 토글 | 16px | | | | |
| 검색 버튼 | 44px | | | 9999px | |
| 서브내비 | 48px(헤더 아래 64px 위치) | | | | 배경 회색, 아래 테두리 |
| 서브내비 링크 | | 14/20px | 500 | | 4px 10px |
| 사이드바 그룹 하위 링크 | 32px | 14/20px | 400 | 8px | 6px 12px 6px 20px |
| 본문 제목 | | 30/42px | 600 | | |
| 리드 | | 18/29px | 400 | | |
| h2 | | 20/26px | 600 | | |
| 본문 문단 | | 16/25.6px | 400 | | |
| 인라인 코드 | | 14/25.6px | 400 | 6px | 2px 8px |
| 코드 샘플 | | | | 8px, 테두리 0.5px | |
| 코드 본문 | | 14/20px | 400 | 0 0 8px 8px | 12px 16px |
| 본문 시작 위치 | 왼쪽 269px(사이드바 240px 뒤) | | | | |
| 로고 시작 위치 | 왼쪽 24px | | | | |

헤더 알약 버튼의 좌우 여백은 디자인 시스템 계산값이 15.96px(12px × 1.33)입니다. 비교 스크립트는 0.1px 미만 차이를 같은 값으로 판정합니다.

## 반응형 동작

| 너비 | 변화 |
|---|---|
| 1024px 미만 | 사이드바, 서브내비, 가운데 메뉴 숨김. 햄버거 버튼과 드로어 표시 |
| 1024px 이상 | 사이드바(고정 218px), 서브내비, 가운데 메뉴 표시. 본문 왼쪽 여백 240px |
| 1280px 이상 | 오른쪽 TOC 열 표시 |
| 1536px 이상 | 검색 원형 버튼이 208px 검색창으로 바뀜 |

## 의도한 차이

| 항목 | 레퍼런스 | 이 스킬 | 이유 |
|---|---|---|---|
| 글꼴 | 레퍼런스 전용 서체 | Pretendard Variable, 코드는 JetBrains Mono | 디자인 시스템 정본 |
| 로고 | 이미지 로고 | 텍스트 워드마크 | 타사 브랜드 복제 금지 |
| 메뉴, 버튼 문구 | 제품 메뉴 | `site.json` 의 문서 고유 문구 | 타사 문구 복제 금지 |
| 탭 전환 코드 예시(언어별 탭) | 있음 | 언어 표시만 있고 탭 전환 없음 | 원고 문법에 언어별 변형 없음 |
| 색상 값 | 레퍼런스 값 | 디자인 시스템 토큰 | 라이트, 다크 테마 일관성 |

## 페이지 전환

모든 문서는 `index.html` 한 파일에 들어 있고, `.ds-article-grid[data-page]` 하나만 표시합니다.

| 주소 해시 | 동작 |
|---|---|
| `#<문서 id>` | 해당 문서 표시, 맨 위로 이동 |
| `#<h2 id>` | 해당 절이 있는 문서 표시 후 절로 이동 |
| 없음 또는 없는 id | 홈 문서 표시 |

아티팩트는 `#key=value` 형식 해시를 전달하지 않으므로 id에는 영문, 숫자, 하이픈만 씁니다.

## 보조 CSS

`shell.html` 의 보조 규칙만 허용합니다. 규칙을 추가하면 이 표와 `compare-reference` 결과를 함께 갱신합니다.

| 규칙 | 이유 |
|---|---|
| 다크 테마 `color-scheme: dark` | 아티팩트 게시 규약 |
| `body` 배경과 글자색 토큰 | 아티팩트 뷰어 배경 노출 방지 |
| `.ds-article-grid[hidden]` | 페이지 단위 전환 |
| `.ds-article .ds-pager` 위 여백 48px | 본문과 이전·다음 간격 |
| 본문 안 코드 샘플, 표 위아래 20px | `ds-prose` 간격과 일치 |
| 표 첫 열 인라인 코드 줄바꿈 금지 | 컴포넌트 이름이 중간에서 끊기는 문제 방지 |
