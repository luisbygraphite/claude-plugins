---
name: openapi-diff-guard
description: "Compares two OpenAPI 3.x JSON specs and classifies every change as breaking or non-breaking — removed endpoints or methods, newly required parameters or fields, type changes, and narrowed enums — with text, JSON, or Markdown reports and CI-friendly exit codes. Use when reviewing an API contract change, before releasing a backend update, when a pull request touches an OpenAPI spec, or when the user asks whether an API diff is safe or breaking."
version: "1.0.0"
license: MIT
---

# OpenAPI Diff Guard

OpenAPI 3.x JSON 스펙 두 개(`base.json`, `head.json`)를 비교해 계약 변경을 breaking / non-breaking으로 분류한다. 로컬 `$ref`를 해소하고 순환 참조를 안전하게 끊으며, 표준 라이브러리만 쓰는 단일 Python 스크립트라 별도 설치가 필요 없다.

## When to Use

- "OpenAPI 변경 비교해줘", "이 API 스펙 바뀐 거 breaking 있어?", "구버전 클라이언트 깨지나 확인해줘" 같은 요청.
- 백엔드가 `openapi.json`을 새로 뽑았는데 기존 소비자와 계약이 깨졌는지 배포 전에 확인할 때.
- PR에서 API 스펙이 바뀌었을 때 CI에 breaking-change 게이트를 걸려 할 때.
- 파라미터 필수 여부, 요청/응답 필드, 타입, enum, 엔드포인트 삭제 여부를 한눈에 표로 보고 싶을 때.

## Workflow

1. **스펙 준비 확인**
   - 입력은 OpenAPI **3.x JSON** 파일 두 개다. 첫 번째가 기준(base, 이전 버전), 두 번째가 변경본(head, 새 버전)이다.
   - 최상위에 `openapi: "3.x.x"`와 `paths` 객체가 있어야 한다. Swagger 2.0이나 YAML은 지원하지 않으며 exit `2`로 알린다.
   - `base.json`/`head.json`은 각자 완전한 문서여야 한다. 로컬 `$ref`(`#/components/schemas/...`, `#/components/parameters/...`, `#/components/requestBodies/...`, `#/components/responses/...`)는 각 문서 안에서 해소한다.

2. **비교 실행**
   ```bash
   python3 scripts/openapi_diff.py base.json head.json
   python3 scripts/openapi_diff.py base.json head.json --format json
   python3 scripts/openapi_diff.py base.json head.json --format markdown > diff-report.md
   python3 scripts/openapi_diff.py base.json head.json --ci
   ```
   - 스크립트가 보는 것: 경로·HTTP 메서드 추가/삭제, 경로·오퍼레이션 파라미터(필수 전환·신규 필수·삭제·스키마), 요청 본문(필수 여부·미디어 타입·스키마), 응답 상태 코드·미디어 타입·스키마.
   - 스키마 비교는 `parameters[].schema`, `requestBody.content.*.schema`는 **요청 방향(request)**, `responses.*.content.*.schema`는 **응답 방향(response)** 으로 판정한다.
   - `properties`, `required`, `type`, `enum`, `items`, `nullable`(3.0), `additionalProperties`, `allOf`(병합), `oneOf`/`anyOf`(개수·브랜치 비교)를 따라 내려간다.
   - `$ref`는 체인 해소 후 비교하고, 같은 `(base_ref, head_ref, 방향)` 쌍이 현재 재귀 경로에 다시 나타나면 순환 참조로 보고 한 번만 비교한 뒤 멈춘다(깊이 상한 40).

3. **판정 기준 적용**
   - breaking: 엔드포인트/메서드 삭제, 선택 파라미터→필수 전환, 새 필수 파라미터 추가, 파라미터 삭제, 요청 본문 필수화·삭제, 응답 상태·미디어 타입 삭제, 필수 필드 삭제/필수 해제(응답), 요청 필드 필수화, 타입 변경, enum 축소, 요청 제약 추가 등.
   - non-breaking: 새 엔드포인트/메서드, 새 선택 파라미터, 선택 필드 추가, 응답 필수 필드 추가, enum 확장, 요청 필수 필드 완화 등.
   - 전체 코드·방향별 해설은 `references/breaking-rules.md`를 펼쳐 확인한다.

4. **결과 해석 후 조치**
   - breaking 항목이 있으면 소비자 영향 범위(어느 엔드포인트·필드인지)를 먼저 보고, 메이저 버전 올리기·병행 기간 유지·필드 복구 중 하나를 제안한다.
   - 요청 필수 필드 추가·타입 변경은 클라이언트 배포 순서를, 응답 필드 삭제·필수 해제는 서버 배포 순서를 확인한다.
   - `ref.unresolved`가 나오면 외부 `$ref`거나 문서가 잘린 것일 수 있으니 해당 스펙을 보완한다.

5. **CI에 연결**
   ```yaml
   - name: OpenAPI diff guard
     run: python3 scripts/openapi_diff.py api/base.json api/head.json --ci --format markdown >> "$GITHUB_STEP_SUMMARY"
   ```
   - `--ci`는 breaking change가 1건 이상이면 exit `1`, 없으면 exit `0`이다. 플래그 없이 실행하면 breaking이 있어도 exit `0`(리포트만 출력)이다.

## Output / Deliverables

- `--format text`(기본): `BREAKING CHANGES (n)` / `NON-BREAKING CHANGES (n)` 두 섹션과 항목별 `[code] METHOD /path — 설명 (location)`, 마지막 요약 줄 `openapi-diff-guard: N breaking, N non-breaking — result: PASS|FAIL`.
- `--format json`: `{"ok", "version", "base", "head", "counts": {"breaking", "non_breaking", "total"}, "findings": [{"breaking", "code", "message", "method"?, "path"?, "location"?}]}`. `ok`는 breaking이 없을 때만 `true`.
- `--format markdown`: `# OpenAPI Diff Report` + `## Breaking Changes (n)` / `## Non-Breaking Changes (n)` 표(`| Method | Path | Code | Detail |`). PR 코멘트·`$GITHUB_STEP_SUMMARY`에 바로 붙일 수 있다.
- 종료 코드: `0` 정상(또는 `--ci`에서 breaking 없음), `1` `--ci`에서 breaking 발견, `2` 사용법·파일·JSON 파싱·OpenAPI 형식 오류.
- 참고 문서: `references/breaking-rules.md` (Breaking vs Non-Breaking 판정 기준표, `$ref` 동작, 제약).

## Constraints & Error Handling

- **외부 `$ref`는 해소하지 않는다.** `http://...`, `./other.json#/...` 같은 비로컬 참조와 대상이 없는 로컬 참조는 `ref.unresolved`(non-breaking 경고)로 남기고 그 하위 비교는 건너뛴다. 원격 스펙을 받아오지 않는다.
- **순환 참조는 무한 재귀 대신 정상 종료한다.** 같은 `$ref` 쌍이 현재 경로에 다시 나오면 그 지점 비교를 멈추고 이미 수집한 변경만 보고한다.
- 경로 템플릿은 문자열 그대로 매칭한다. `/users/{id}`를 `/users/{userId}`로 바꾸면 경로 추가+삭제로 잡힌다(경로 파라미터 이름 변경 감지 시 사람이 확인).
- 요청 본문·파라미터 스키마의 `content`는 첫 번째 미디어 타입 스키마만 비교한다.
- 응답 헤더, `security`, `servers`, `tags`, `description`/`summary` 같은 문서 메타데이터와 `format`·`pattern`·숫자 범위 같은 세부 제약은 비교하지 않는다. 계약의 구조·필수·타입·enum 변경에 집중한다.
- JSON이 깨졌거나 파일이 없거나 최상위가 객체가 아니거나 `openapi` 필드가 `3.`으로 시작하지 않으면 exit `2`와 오류 메시지를 stderr에 출력한다(`--format json`이면 `{"ok": false, "error": ...}`도 stdout에 출력). `--ci`여도 오류는 `1`이 아니라 `2`로 구분된다.
- 파이썬 3.9+ 표준 라이브러리만 사용한다. 서드파티 패키지·네트워크 접근이 없다.
- diff는 결정적이다. 같은 입력이면 같은 순서의 결과가 나오며, 중복 발견은 한 번만 보고한다.
- 참고: `references/breaking-rules.md` (규칙 코드·방향별 판정표·CLI·exit code 전체).
