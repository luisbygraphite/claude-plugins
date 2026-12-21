# CSP Header Audit — Header Rules Reference

이 문서는 `scripts/csp_audit.py`가 탐지하는 규칙 코드, 심각도, 판정 기준, 안전한 권장 설정,
CLI·출력 스키마, 지원 범위를 정리한다.

## 심각도 단계

| Severity | 의미 | 기본 `--ci` 실패 여부 |
|---|---|---|
| `critical` | CSP가 아예 없거나 빈 정책 | 실패 (기본 `--fail-on high`) |
| `high` | 스크립트 실행을 막지 못하는 CSP 지시문(`'unsafe-inline'`, `'unsafe-eval'`, `*`, `http:`, `data:` 스크립트 등) | 실패 |
| `medium` | 방어력이 약해지는 누락·설정(`base-uri`·`frame-ancestors` 누락, HSTS 누락, 잘못된 헤더 값 등) | 통과 (`--fail-on medium`부터 실패) |
| `low` | 권장 개선 사항(`form-action` 누락, 약한 Referrer-Policy, meta에서 무시되는 지시문 등) | 통과 (`--fail-on low`부터 실패) |

`--fail-on {critical,high,medium,low,none}`으로 실패 기준선을 바꾼다. `--ci`가 없으면
발견이 있어도 종료 코드는 항상 `0`(리포트만 출력)이다.

## 규칙 코드

### CSP 헤더 존재

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `CSP_HEADER_MISSING` | critical | 헤더 설정 스코프에 `Content-Security-Policy` 없음 | XSS·데이터 주입을 막을 정책이 없음 | 헤더 스코프에 CSP 추가. 아래 기준선으로 시작 |
| `CSP_REPORT_ONLY` | medium | `Content-Security-Policy-Report-Only`만 있고 강제 CSP 없음 | 위반을 보고만 하고 차단하지 않음 | Report-Only로 튜닝 후 같은 정책을 `Content-Security-Policy`로 전송 |
| `CSP_EMPTY` | critical | CSP 헤더는 있으나 값이 비어 있음 | 아무것도 보호하지 않음 | 실제 지시문 채우기 |
| `META_CSP_MISSING` | medium | HTML에 `<meta http-equiv="Content-Security-Policy">` 없음 | 메타 기반 CSP 없음 | 가능하면 HTTP 헤더로 설정, 정적 사이트면 meta 추가 |

### CSP 지시문 누락

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `DEFAULT_SRC_MISSING` | high | `default-src` 없음 | 명시하지 않은 지시문이 모두 허용됨 | `default-src 'self'` |
| `OBJECT_SRC_MISSING` | high | `object-src`도 `default-src`도 없음 | `<object>`/`<embed>` 플러그인 콘텐츠 무제한 | `object-src 'none'` |
| `BASE_URI_MISSING` | medium | `base-uri` 없음 (default-src에서 상속되지 않음) | 주입된 `<base>` 태그로 상대 URL 경로 탈취 | `base-uri 'self'` (또는 `'none'`) |
| `FRAME_ANCESTORS_MISSING` | medium / low | CSP `frame-ancestors` 없음. XFO도 없으면 medium, XFO만 있으면 low | 클릭재킹(다른 사이트에 iframe 삽입) 허용 | `frame-ancestors 'none'` 또는 `'self'`, 레거시용 `X-Frame-Options: DENY\|SAMEORIGIN` |
| `XFO_MISSING` | low | CSP `frame-ancestors`는 있으나 `X-Frame-Options` 없음(헤더 설정 스코프만) | 아주 오래된 브라우저만 영향 | 레거시 지원용 `X-Frame-Options: DENY\|SAMEORIGIN` 추가 |
| `FORM_ACTION_MISSING` | low | `form-action` 없음 (default-src에서 상속되지 않음) | 폼 제출이 외부 도메인으로 리다이렉트 가능 | `form-action 'self'` |

### 약한 CSP 지시문·소스

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `UNSAFE_INLINE_SCRIPT` | high | `script-src*`/`default-src`(스크립트 폴백)에 `'unsafe-inline'` | 주입된 인라인 스크립트 실행 | 응답별 nonce(`'nonce-…'`) 또는 hash(`'sha256-…'`), `'strict-dynamic'`+nonce, 인라인 핸들러 제거 |
| `UNSAFE_INLINE_IGNORED` | low | `'unsafe-inline'`과 nonce/hash/`'strict-dynamic'`이 함께 있음 | 최신 브라우저는 무시하지만 구형 브라우저는 허용 | `'unsafe-inline'` 삭제 |
| `UNSAFE_INLINE_STYLE` | medium | `style-src*`/`default-src`(스타일 폴백)에 `'unsafe-inline'` | 스타일 주입·CSS 기반 데이터 유출 | `style-src 'self'` + 필요한 해시/nonce, `style-src-attr 'none'` 검토 |
| `UNSAFE_EVAL` | high | `script-src*`/`default-src`(스크립트 폴백)에 `'unsafe-eval'` | `eval()`·`new Function()`·문자열 타이머로 텍스트가 코드가 됨 | 제거하고 직접 코드로 교체, `require-trusted-types-for 'script'` |
| `WILDCARD_SOURCE` | high (스크립트·`default-src`·`object-src`), medium (그 외) | 소스에 `*` | 모든 출처 허용 | 명시적 출처 목록 또는 nonce/hash 기반 `script-src` |
| `INSECURE_HTTP_SOURCE` | high (`script-src*`·`default-src`·`object-src`·`connect-src`·`form-action`·`frame-src`), medium (그 외) | `http:` 또는 `http://…` | 평문 HTTP 콘텐츠 변조 가능 | `https://`만 허용 + `upgrade-insecure-requests` |
| `BROAD_SCHEME_SOURCE` | high (스크립트·`default-src`·`object-src`), medium (그 외) | `https:`·`ws:`·`wss:` 같은 스킴 단독 소스 | 해당 스킴의 모든 호스트를 신뢰 | 정확한 호스트 나열 |
| `DATA_URI_SOURCE` | high (스크립트·`default-src`·`object-src`), low (`img-src`·`font-src`·`media-src`·스타일 지시문), medium (그 외) | `data:` | 인라인 페이로드로 출처 제한 우회 | 민감 지시문에서 제거, `img-src` 정도만 허용 |
| `BLOB_URI_SOURCE` | medium (스크립트·`default-src`·`object-src`), low (그 외) | `blob:` | DOM 생성 콘텐츠 로드 | 꼭 필요한 지시문(`media-src`/`worker-src`)만 허용 |
| `UNQUOTED_KEYWORD` | medium | `self`·`none`·`unsafe-inline` 등 키워드를 작은따옴표 없이 씀 | 호스트명으로 해석돼 의도가 무시됨 | 키워드를 `'self'`처럼 작은따옴표로 감싸기 |
| `NONE_WITH_OTHERS` | low | 한 지시문에 `'none'`과 다른 소스가 함께 있음 | `'none'`이 무시됨 | `'none'` 단독 또는 명시적 소스만 |
| `DUPLICATE_DIRECTIVE` | low | 같은 지시문이 두 번 이상 등장 | 브라우저가 뒤의 중복을 무시 | 지시문당 하나만 |
| `META_IGNORED_DIRECTIVE` | low | HTML meta CSP에 `frame-ancestors`·`report-uri`·`sandbox` | meta에서는 무시됨 | HTTP 헤더로 CSP 전송 |

### 보안 HTTP 헤더 (`_headers`·`vercel.json`·`netlify.toml`·`next.config.*`·`nginx.conf`·`--header` 스코프)

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `HSTS_MISSING` | medium | `Strict-Transport-Security` 없음 | 첫 HTTP 요청이 다운그레이드·스트리핑에 노출 | `Strict-Transport-Security: max-age=31536000; includeSubDomains` |
| `HSTS_MAX_AGE_ZERO` | high | HSTS `max-age=0` | HSTS 비활성화 | `max-age=31536000; includeSubDomains` |
| `HSTS_MAX_AGE_SHORT` | low | HSTS `max-age` < 15552000(180일) | 보호 기간이 짧음 | `max-age=31536000`(1년) + `includeSubDomains` |
| `HSTS_INVALID` | medium | HSTS에 유효한 `max-age` 없음 | 브라우저가 헤더를 무시 | `max-age=<초>` 형식으로 수정 |
| `XCTO_MISSING` | medium | `X-Content-Type-Options` 없음 | MIME 스니핑으로 콘텐츠가 다른 타입으로 실행될 수 있음 | `X-Content-Type-Options: nosniff` |
| `XCTO_INVALID` | medium | 값이 `nosniff`가 아님 | 무효한 헤더 | `nosniff` |
| `XFO_INVALID` | medium | `X-Frame-Options` 값이 `DENY`/`SAMEORIGIN`이 아님(예: `ALLOW-FROM`) | 프레이밍 보호 무효 | `DENY` 또는 `SAMEORIGIN` (최신 표준은 CSP `frame-ancestors`) |
| `REFERRER_POLICY_MISSING` | low | `Referrer-Policy` 없음 | 전체 URL이 `Referer`로 유출될 수 있음 | `strict-origin-when-cross-origin` |
| `REFERRER_POLICY_UNSAFE` | medium | `unsafe-url` | 경로·쿼리까지 교차 출처로 전송 | `strict-origin-when-cross-origin` 또는 `no-referrer` |
| `REFERRER_POLICY_LEGACY` | low | `no-referrer-when-downgrade` | 레거시 기본값 | `strict-origin-when-cross-origin` |
| `REFERRER_POLICY_INVALID` | low | 알 수 없는 정책 값 | 무시될 수 있음 | 표준 값 사용 |
| `PERMISSIONS_POLICY_MISSING` | low | `Permissions-Policy` 없음 | 브라우저 기능이 기본 권한으로 열림 | `camera=(), microphone=(), geolocation=()` |
| `PERMISSIONS_POLICY_WILDCARD` | low | 민감 기능에 `=*` | 모든 출처에 기능 허용 | `'self'` 또는 명시적 출처 목록 |

## 안전한 권장 기준선

```text
Content-Security-Policy: default-src 'self'; script-src 'self' 'nonce-<random>'; style-src 'self' 'nonce-<random>';
  img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self';
  form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
```

- `frame-ancestors 'none'`은 외부 iframe 삽입을 완전히 막는다. 사이트가 다른 곳에 임베드돼야 하면 `'self'`나 특정 출처로 바꾼다.
- 인라인 data: 이미지가 필요하면 `img-src 'self' data:`처럼 해당 지시문에만 `data:`를 추가한다(`img-src`는 low로만 표시됨).
- 인라인 스크립트가 많은 레거시 페이지라면 `Content-Security-Policy-Report-Only`로 먼저 배포해 위반 로그를 모은 뒤 강제 CSP로 전환한다.
- `next.config.*`의 nonce는 요청마다 달라야 하므로 미들웨어에서 헤더를 생성하는 패턴과 함께 쓴다(정적 리터럴은 예시일 뿐이다).

## 절대 잡지 않는(안전으로 통과시키는) 패턴

- `default-src 'self'` 아래의 일반 출처(`https://example.com`, `'self'`, `'none'` 단독, `'strict-dynamic'`, nonce/hash).
- `object-src`가 없어도 `default-src`가 있으면 상속으로 보고 `OBJECT_SRC_MISSING`을 내지 않는다.
- `script-src`가 명시돼 있으면 `default-src`의 `'unsafe-inline'`/`'unsafe-eval'`을 스크립트 위험으로 세지 않는다(스타일 폴백이 열려 있을 때만 `UNSAFE_INLINE_STYLE`).
- `script-src`에 nonce/hash나 `'strict-dynamic'`이 있으면 `'unsafe-inline'`은 `UNSAFE_INLINE_IGNORED`(low)로 낮춘다.
- `img-src data:`는 `DATA_URI_SOURCE`가 `low`로 낮아진다.
- `X-Frame-Options`와 `frame-ancestors`가 둘 다 있으면 클릭재킹 관련 발견을 내지 않는다. `X-Frame-Options`가 없고 `frame-ancestors`만 있으면 `XFO_MISSING`(low)만 낸다.
- `Permissions-Policy`의 `feature=()`(빈 허용 목록), `feature=(self "https://…")`, `camera=()`는 정상이다.
- `_headers`의 `#` 주석과 빈 줄은 무시한다.

## CLI

```bash
python3 scripts/csp_audit.py _headers vercel.json public/index.html
python3 scripts/csp_audit.py nginx.conf --format json
python3 scripts/csp_audit.py . --format markdown > report.md
python3 scripts/csp_audit.py _headers --ci
python3 scripts/csp_audit.py _headers --ci --fail-on critical
python3 scripts/csp_audit.py _headers --ignore WILDCARD_SOURCE,REFERRER_POLICY_MISSING
python3 scripts/csp_audit.py --header "Content-Security-Policy: default-src 'self'; object-src 'none'" --ci
python3 scripts/csp_audit.py --csp "default-src 'self'; script-src 'self' 'unsafe-inline'"
```

| Flag | 기본값 | 설명 |
|---|---|---|
| `paths...` | (없음) | 설정 파일 또는 디렉터리(지원 파일 재귀 수집, 정렬) |
| `--header` | 없음 | 직접 헤더 `"Name: Value"` (반복 가능). 헤더 묶음으로 전체 누락 검사 |
| `--csp` | 없음 | 직접 CSP 정책 문자열 (반복 가능, `;`로 연결). `--header` 없이 주면 CSP 정책 내부만 검사 |
| `--format` | `text` | `text` \| `json` \| `markdown` |
| `--ci` | off | `--fail-on` 이상 발견 시 exit `1` |
| `--fail-on` | `high` | `critical` \| `high` \| `medium` \| `low` \| `none` |
| `--ignore` | 없음 | 쉼표 구분 규칙 코드 무시(반복 가능, 대소문자 무시) |

`--csp`와 `--header`에 같은 `Content-Security-Policy`가 함께 들어오면 오류(exit `2`)로 알린다.

## 종료 코드

| Code | 의미 |
|---|---|
| `0` | `--fail-on` 이상 발견 없음 (또는 `--ci` 미사용) |
| `1` | `--ci` 사용 중 `--fail-on` 이상 발견 |
| `2` | 사용법 오류, 파일 없음, 지원하지 않는 포맷, JSON/헤더 정의 없음, 읽기/디코딩 실패 |

## 출력 스키마 (`--format json`)

```json
{
  "ok": false,
  "version": "1.0.0",
  "fail_on": "high",
  "sources": [
    {"path": "_headers", "format": "netlify _headers", "scopes": ["/*", "/api/*"]}
  ],
  "counts": {"critical": 0, "high": 1, "medium": 1, "low": 2, "total": 4},
  "findings": [
    {
      "severity": "high",
      "code": "UNSAFE_INLINE_SCRIPT",
      "message": "script-src allows 'unsafe-inline' — any injected inline script executes.",
      "file": "_headers",
      "line": 3,
      "scope": "/*",
      "directive": "script-src",
      "suggestion": "Replace 'unsafe-inline' with per-response nonces ('nonce-…') or hashes ('sha256-…'), ..."
    }
  ]
}
```

- `ok`는 `--fail-on` 기준으로 실패가 없을 때만 `true`.
- `line`은 헤더·메타 태그가 시작되는 줄 번호(1부터)다. `scope`는 `_headers`/`vercel.json`/`netlify.toml`의 경로 패턴, `nginx`, `headers()`(next.config), `meta`(HTML), `*`(CLI) 중 하나다.
- `directive`는 CSP 지시문 이름(예: `script-src`) 또는 소문자 헤더 이름(예: `strict-transport-security`)이다.
- 입력 오류(exit `2`) 시 `{"ok": false, "version": "...", "error": "..."}`를 stdout에, 메시지를 stderr에 출력한다.

## 지원 범위와 한계

- 단일 Python 3.9+ 표준 라이브러리만 사용한다. 네트워크·서드파티 의존성 없음.
- `next.config.*`는 `{ key: '...', value: '...' }` 리터럴과 `'Header-Name': 'value'` 맵만 정적으로 읽는다. 변수·함수·문자열 결합·스프레드로 만든 값은 읽지 못하며, 헤더를 하나도 못 찾으면 exit `2`로 알린다. 같은 파일의 여러 `source` 블록은 하나의 `headers()` 스코프로 합쳐서 검사한다.
- `nginx.conf`는 `add_header`, `more_set_headers`만 추출하고 `server`/`location` 블록별 적용 범위나 상속은 구분하지 않는다.
- HTML은 `<meta http-equiv="Content-Security-Policy">`만 검사하고 meta로 설정할 수 없는 헤더나 meta에서 무시되는 지시문은 별도 규칙으로 알린다.
- 정적 분석이므로 실제 응답 헤더(CDN·프록시가 덮어쓰거나 추가하는 헤더), nonce 회전 여부, 런타임 위반 보고는 판단하지 못한다. 강제 CSP 전환 전에는 실제 배포에서 `Content-Security-Policy-Report-Only` 위반 로그를 함께 확인한다.
- 결과는 결정적이다: 입력이 같으면 같은 순서(파일 → 줄 → 심각도 → 코드 → 스코프 → 지시문)로 출력된다.
