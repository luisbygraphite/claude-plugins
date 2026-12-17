---
name: web-to-markdown
description: "Converts a web page URL into a saved Markdown file, in plain, AI-optimized, or dual mode, with a Playwright fallback for JavaScript-rendered pages. Use when the user wants a page saved as Markdown, an article turned into AI-readable context, or both formats from one URL."
version: "1.0.0"
license: MIT
---

# Web to Markdown Converter

웹페이지 URL을 마크다운으로 변환해 저장한다. 일반 모드, AI 컨텍스트 최적화 모드, 두 파일을 함께 만드는 듀얼 모드를 지원하고, 동적 콘텐츠는 Playwright로 폴백한다.

## When to Use

- 웹페이지를 마크다운으로 저장해 달라고 할 때.
- "AI가 읽기 좋게", "컨텍스트로 사용" — AI 최적화 변환이 필요할 때.
- "원본이랑", "둘 다", "both" — 원본과 AI 최적화본을 함께 원할 때.
- JS 렌더링 페이지라 WebFetch 결과가 빈약할 때.

## Workflow

1. **URL 입력 확인** — `http://` 또는 `https://`로 시작해야 한다 (HTTP는 자동 HTTPS 업그레이드).
2. **모드 자동 감지** — 사용자 요청의 키워드로 판별한다.

   | 모드 | 트리거 키워드 | 출력 |
   |------|--------------|------|
   | **일반** (기본) | - | `article.md` |
   | **AI 최적화** | "AI가 읽기 좋게", "컨텍스트로 사용" | `article.context.md` |
   | **듀얼** | "원본이랑", "둘 다", "both" | 원본 `.md` + AI `.context.md` 2개 파일 |

3. **저장 위치/파일명 확인** — 기본: 현재 디렉토리, `webpage.md`.
4. **WebFetch로 변환**
   - **일반 모드 프롬프트**:
     ```
     웹페이지 전체 내용을 마크다운으로 변환. 제목/본문/링크/이미지 포함, 네비게이션/광고 제외.
     ```
   - **AI 최적화 모드 프롬프트**:
     ```
     AI 컨텍스트 최적화 형태로 변환:

     필수 구조:
     1. YAML 프론트매터: title, url, author, date, word_count, topics, summary, main_points, content_type, difficulty
     2. 본문: 핵심 요약 -> 주요 내용 (H2/H3 계층) -> 핵심 인사이트 -> 실용적 적용 -> 관련 리소스 -> 결론

     변환 규칙: 광고/네비/푸터 제거, 코드블록 언어 명시, 간결하게, 중요 개념 볼드
     ```
   - **듀얼 모드**: WebFetch를 2회 호출 (일반 프롬프트 + AI 최적화 프롬프트), 각각 저장.
5. **동적 콘텐츠 처리** — WebFetch 결과가 빈약할 때(< 500자):
   1. `AskUserQuestion`으로 Playwright 사용 여부 확인.
   2. **MCP Playwright** (권장): `browser_navigate` → `browser_wait_for`(networkidle) → `browser_snapshot` → 마크다운 변환.
   3. **Node Playwright** (대안): `node` 스크립트로 `page.goto` + `page.content()` 실행.
6. **저장 및 결과 보고** — 파일 경로, 크기, 용도를 안내한다.

## Output / Deliverables

- 변환된 마크다운 파일 1개 또는 2개 (모드에 따라 `article.md`, `article.context.md`, 또는 둘 다).
- 기본 파일명은 `webpage.md`, 저장 위치는 현재 디렉토리 (사용자가 지정하면 그 경로).
- AI 최적화본의 YAML 프론트매터: title, url, author, date, word_count, topics, summary, main_points, content_type, difficulty.
- 고급 기능: 일괄 변환(여러 URL 순차 처리), 섹션 추출(프롬프트에 특정 섹션명 명시), 포맷 커스텀(프롬프트에 스타일 요구사항 추가).

## Constraints & Error Handling

- **잘못된 URL**: http/https 여부를 확인하고 요청한다.
- **접근 불가**: 삭제/권한/네트워크 오류를 안내한다.
- **저장 실패**: 경로/권한/디렉토리 존재 여부를 확인해 안내한다.
- WebFetch 캐시는 15분이다. 같은 URL을 다시 받으면 이전 결과일 수 있다.
- 이미지는 원본 URL 링크로만 남는다 (다운로드하지 않는다). 인코딩은 UTF-8.
- 변환 결과가 500자 미만이면 내용이 잘린 것으로 보고 Playwright 폴백을 먼저 제안한다.
