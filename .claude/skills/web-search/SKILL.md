---
name: web-search
description: "Searches DuckDuckGo for text, news, and image results with region and time-range filters through a local Python script. Use when the built-in WebSearch is unavailable or too limited, or when news, images, region, or date-range filtering and JSON output are needed."
version: "1.0.0"
license: MIT
---

# DuckDuckGo Web Search

DuckDuckGo 검색을 스크립트로 실행한다. 텍스트/뉴스/이미지 검색과 지역·기간·SafeSearch 필터를 지원하고 결과를 JSON으로 받을 수 있다.

## When to Use

- 빌트인 WebSearch 사용 불가 시 (US 외 지역).
- 뉴스/이미지 전용 검색이 필요할 때.
- 시간 범위/지역 필터가 필요할 때.
- 결과를 JSON으로 저장/처리해야 할 때.
- 빌트인 WebSearch를 우선할 때: US 지역 단순 텍스트 검색, 빠른 사실 확인.

## Workflow

1. **스크립트 호출**
   ```bash
   python3 ~/.claude/skills/web-search/scripts/search.py -q "검색어" -t text -n 5
   ```
2. **파라미터 지정**

   | Flag | 필수 | 기본값 | 설명 |
   |------|------|--------|------|
   | `-q` | Yes | - | 검색 키워드 |
   | `-t` | No | text | `text`, `news`, `images` |
   | `-n` | No | 5 | 최대 결과 수 |
   | `-r` | No | wt-wt | 지역: `kr-kr`, `us-en`, `jp-jp`, `uk-en` |
   | `-s` | No | moderate | SafeSearch: `on`, `moderate`, `off` |
   | `-p` | No | None | 기간: `d`(일), `w`(주), `m`(월), `y`(년) |

3. **검색 연산자 활용** — `site:example.com` | `filetype:pdf` | `"exact phrase"` | `-exclude`
4. **결과 처리** — 표준출력 또는 리다이렉트로 JSON 저장 후 필요한 필드만 사용.

## Output / Deliverables

- 검색 결과 JSON (기본은 표준출력). 예:
  ```bash
  # 한국 뉴스 (최근 1주)
  python3 ~/.claude/skills/web-search/scripts/search.py -q "AI 인공지능" -t news -n 10 -r kr-kr -p w

  # 이미지 검색
  python3 ~/.claude/skills/web-search/scripts/search.py -q "modern web design" -t images -n 5

  # 파일 저장
  python3 ~/.claude/skills/web-search/scripts/search.py -q "React 19" -n 20 > results.json
  ```

## Constraints & Error Handling

- **Rate Limit**: 재시도 또는 결과 수를 줄인다.
- **Timeout**: 네트워크 확인 후 재시도.
- **패키지 미설치**: 자동 설치를 시도하고, 실패하면 `pip install -U ddgs`.
- 검색 결과 스니펫을 사실로 단정하지 않는다. 원문 확인이 필요한 주장은 페이지를 따로 읽는다.
