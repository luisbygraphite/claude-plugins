---
name: csp-header-audit
description: "Statically audits Content-Security-Policy and security HTTP headers across _headers, vercel.json, netlify.toml, next.config.*, nginx.conf, HTML meta tags, or a raw header string — flagging missing HSTS/X-Content-Type-Options/X-Frame-Options/Referrer-Policy/Permissions-Policy, wildcard or plain-HTTP sources, unsafe-inline/unsafe-eval, data:/blob: allowances, and missing default-src/object-src/base-uri/frame-ancestors — with severities, safe fixes, and CI exit codes. Use when reviewing a site's security headers or CSP before deploy, when a PR changes header config, or when the user asks whether a CSP is safe or too permissive."
version: "1.0.0"
license: MIT
---

# CSP Header Audit

웹 프로젝트의 보안 헤더 설정 파일이나 CSP 문자열을 정적으로 분석해 누락된 보안 헤더와 위험한 CSP 지시문을 심각도별로 보고하고 안전한 설정을 제안한다. 표준 라이브러리만 쓰는 단일 Python 스크립트라 별도 설치가 필요 없다.

## When to Use

- "CSP 설정 점검해줘", "보안 헤더 빠진 거 있어?", "이 CSP 너무 느슨한가 봐줘" 같은 요청.
- `_headers`, `vercel.json`, `netlify.toml`, `next.config.*`, `nginx.conf`, HTML `<meta http-equiv="Content-Security-Policy">`를 배포 전에 점검하거나 PR에 보안 헤더 게이트를 걸고 싶을 때.
- `'unsafe-inline'`, `'unsafe-eval'`, `*`, `http:`, `data:`, `blob:` 같은 위험 지시문과 `default-src`·`object-src`·`base-uri`·`frame-ancestors` 누락을 한눈에 표로 보고 싶을 때.
- HSTS·`X-Content-Type-Options`·`X-Frame-Options`·`Referrer-Policy`·`Permissions-Policy` 중 빠진 헤더와 잘못된 값을 찾아 안전한 권장 설정을 받고 싶을 때.

## Workflow

1. **입력 확인**
   - 파일/디렉터리 인자로 설정 파일을 받는다. 디렉터리는 지원 파일(`_headers`, `vercel.json`, `netlify.toml`, `next.config.*`, `nginx.conf`/`*.conf`, `*.html`)을 재귀 수집해 경로 순으로 정렬한다. 파일은 UTF-8(BOM 허용)이어야 한다.
   - 파일 없이 직접 입력도 된다: `--header "Name: Value"`(반복 가능)는 헤더 묶음으로, `--csp "default-src 'self'; ..."`는 CSP 정책 문자열로 분석한다(`--csp`만 주면 CSP 정책 내부만 검사).
   - 지원 포맷과 탐지 방식:
     - `_headers` / `*.headers`: Netlify·Cloudflare Pages 문법(경로 스코프 + 들여쓴 `Name: Value`, `#` 주석).
     - `vercel.json`: `headers[].source`와 `headers[].headers[{key, value}]`.
     - `netlify.toml`: `[[headers]]` + `for = "..."` + `[headers.values]`.
     - `next.config.js|mjs|cjs|ts`: `{ key: '...', value: '...' }` 객체 리터럴과 `'Header-Name': 'value'` 맵에서 정적 문자열 리터럴 추출.
     - `nginx.conf` / `*.conf`: `add_header Name "value" [always];`, `more_set_headers "Name: Value"`.
     - `*.html`: `<meta http-equiv="Content-Security-Policy" content="...">`(다른 보안 헤더는 meta로 설정 불가하므로 CSP만 검사).

2. **분석 실행**
   ```bash
   python3 scripts/csp_audit.py _headers vercel.json public/index.html
   python3 scripts/csp_audit.py vercel.json --format json
   python3 scripts/csp_audit.py nginx.conf --format markdown > csp-report.md
   python3 scripts/csp_audit.py _headers --ci
   python3 scripts/csp_audit.py --header "Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'" --ci
   python3 scripts/csp_audit.py --csp "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
   ```
   - CSP 정책을 `;`로 지시문 단위로 파싱하고 지시문별 소스를 검사한다: `*` 와일드카드, `'unsafe-inline'`/`'unsafe-eval'`, `http:`·`https:` 같은 스킴 소스, `data:`/`blob:`, 따옴표 없는 키워드(`self` → `'self'`), `'none'`과 다른 소스 혼용, 중복 지시문.
   - 누락 검사: `default-src`, `object-src`(default-src도 없을 때), `base-uri`, `frame-ancestors`(X-Frame-Options와 대조), `form-action`.
   - 헤더 설정 스코프에서는 `Strict-Transport-Security`(`max-age` 유효성·0·180일 미만), `X-Content-Type-Options`(`nosniff` 여부), `X-Frame-Options`(값 유효성·`ALLOW-FROM`), `Referrer-Policy`(누락·`unsafe-url`·레거시 값), `Permissions-Policy`(누락·민감 기능 `*`)와 `Content-Security-Policy-Report-Only`만 있고 강제 CSP가 없는 경우를 잡는다.
   - meta CSP에서는 무시되는 지시문(`frame-ancestors`, `report-uri`, `sandbox`)을 `META_IGNORED_DIRECTIVE`로 표시한다.
   - 전체 규칙 코드·심각도·판정 기준·권장 기준선은 `references/header-rules.md`를 펼쳐 확인한다.

3. **결과 해석 후 조치**
   - `critical`(CSP 없음/빈 정책) → `default-src 'self'` 기준선으로 CSP를 추가하고, 사이트가 깨지면 `Content-Security-Policy-Report-Only`로 먼저 굴린다.
   - `high`(스크립트 `'unsafe-inline'`/`'unsafe-eval'`, `*`, `http:`, `data:` 스크립트, 스킴 전체 허용, HSTS `max-age=0`) → nonce/hash 기반 `script-src`, 명시적 호스트 목록으로 교체한다.
   - `medium`/`low` → `base-uri`·`form-action`·`frame-ancestors`, 헤더별 권장값을 채우고 필요하면 `--ignore`·`--fail-on`으로 기준선을 조정한다.
   - 각 발견 항목의 `suggestion` 문장은 리뷰 코멘트에 그대로 붙여도 된다.

4. **CI에 연결**
   ```yaml
   - name: CSP header audit
     run: python3 scripts/csp_audit.py _headers --ci --format markdown >> "$GITHUB_STEP_SUMMARY"
   ```
   - `--ci`는 `--fail-on`(기본 `high`) 이상 발견이 있으면 exit `1`, 없으면 exit `0`이다. `--fail-on critical|high|medium|low|none`으로 기준선을 바꾼다.
   - `--ignore CODE1,CODE2`로 특정 규칙만 끌 수 있다(반복 가능, 대소문자 무시).

## Output / Deliverables

- `--format text`(기본): 헤더(`CSP Header Audit — N source(s), N scope(s)` + 소스별 `[format] scopes:` 목록), `FINDINGS (n)` 아래 항목별 `[severity] CODE  file:line scope=... directive=...`, `risk:` / `fix:` 줄, 마지막 요약 `csp-header-audit: N critical, N high, N medium, N low — result: PASS|FAIL (fail-on: high)`.
- `--format json`: `{"ok", "version", "fail_on", "sources": [{"path", "format", "scopes"}], "counts": {"critical", "high", "medium", "low", "total"}, "findings": [{"severity", "code", "message", "file", "line", "scope", "directive", "suggestion"}]}`. `ok`는 `--fail-on` 기준 실패가 없을 때만 `true`.
- `--format markdown`: `# CSP Header Audit Report` + 결과·소스 요약 + `## Findings (n)` 표(`| Severity | Code | Location | Scope | Directive | Risk | Fix |`). PR 코멘트·`$GITHUB_STEP_SUMMARY`에 바로 붙일 수 있다.
- 종료 코드: `0` 정상(또는 `--ci`에서 기준선 미만), `1` `--ci`에서 기준선 이상 발견, `2` 사용법·파일·포맷·읽기/디코딩 오류.
- 참고 문서: `references/header-rules.md` (규칙 코드·심각도·권장 기준선·CLI·JSON 스키마).

## Constraints & Error Handling

- 파이썬 3.9+ 표준 라이브러리만 사용한다. 서드파티 패키지·네트워크 접근이 없다.
- 파일 인코딩은 UTF-8(BOM 허용)만 지원한다. 지원 파일 형식이 아니거나, 파일이 없거나, JSON이 깨졌거나, 설정 파일에서 헤더 정의를 하나도 찾지 못하면 exit `2`와 stderr 오류 메시지를 출력한다(`--format json`이면 `{"ok": false, "version": "...", "error": "..."}`도 stdout에 출력). `--ci`여도 오류는 `1`이 아니라 `2`로 구분된다.
- 정적 추출이다. `next.config.*`는 문자열 리터럴 `key`/`value` 객체와 맵 형식만 읽고, 변수·함수 호출·문자열 결합으로 동적으로 만든 값은 읽지 못한다(헤더를 하나도 못 찾으면 오류로 알린다). `nginx.conf`는 `add_header`/`more_set_headers`만 보고 `server`/`location` 블록 구조나 상속을 구분하지 않는다.
- `_headers`·`netlify.toml`·`vercel.json`은 경로 스코프별로 따로 검사한다. 같은 스코프에 같은 헤더가 여러 번 나오면 마지막 값을 쓴다. 한 헤더 값에 쉼표로 여러 CSP 정책을 합친 경우는 하나의 정책으로 파싱한다.
- HTML 파일은 meta CSP만 검사한다. meta로 설정할 수 없는 보안 헤더(`Strict-Transport-Security` 등)와 meta에서 무시되는 지시문(`frame-ancestors`, `report-uri`, `sandbox`)은 헤더 설정과 다르게 취급한다.
- `frame-ancestors` 판정은 `X-Frame-Options`와 함께 본다: 둘 다 없으면 `FRAME_ANCESTORS_MISSING`(medium), XFO만 있으면 `FRAME_ANCESTORS_MISSING`(low), CSP `frame-ancestors`만 있으면 `XFO_MISSING`(low).
- 결과는 결정적이다. 같은 입력이면 파일 → 줄 → 심각도 → 코드 → 스코프 순으로 같은 출력이 나온다.
- CSP 키워드는 반드시 작은따옴표로 감싸야 유효하다. `script-src self`처럼 따옴표가 빠진 토큰은 `UNQUOTED_KEYWORD`(medium)로 잡는다.
