# Breaking vs Non-Breaking 판정 기준

`openapi_diff.py`는 `base.json`(이전)에서 `head.json`(신규)로의 모든 변경을 아래 규칙 코드로 분류한다.
`--format json`의 `findings[].code`와 `findings[].breaking`이 이 표와 1:1로 대응한다.

방향(direction)은 스키마가 어디에 붙어 있느냐로 정해진다.

- **request**: `parameters[].schema`(또는 `parameters[].content.*.schema`), `requestBody.content.*.schema` — 소비자가 서버로 **보내는** 데이터.
- **response**: `responses.*.content.*.schema` — 서버가 소비자에게 **돌려주는** 데이터.

같은 변경도 방향에 따라 breaking 여부가 달라진다. 예를 들어 필수 필드가 선택으로 풀리면 요청에서는 완화(non-breaking)지만 응답에서는 클라이언트가 믿고 있던 필드가 사라질 수 있어 breaking이다.

## 엔드포인트·오퍼레이션

| Code | Breaking | 조건 |
|------|----------|------|
| `path.removed` | 예 | base의 경로가 head에 없음 (엔드포인트 전체 삭제) |
| `path.changed` | 예 | 경로 항목이 더 이상 객체가 아님 |
| `method.removed` | 예 | 경로는 남았지만 base의 HTTP 메서드(GET/POST/...)가 head에 없음 |
| `path.added` | 아니오 | head에 새 경로 추가 |
| `method.added` | 아니오 | 기존 경로에 새 HTTP 메서드 추가 |
| `response.added` | 아니오 | head에 새 응답 상태 코드 추가 |
| `response.removed` | 예 | base의 응답 상태 코드(`default` 포함) 삭제 |

## 파라미터

경로 수준 `parameters`와 오퍼레이션 수준 `parameters`를 합치고(같은 `in`+`name`이면 오퍼레이션 쪽이 우선), `(in, name)` 키로 비교한다.

| Code | Breaking | 조건 |
|------|----------|------|
| `param.added_required` | 예 | base에 없던 필수 파라미터가 head에 추가 |
| `param.became_required` | 예 | `required: false`(또는 생략)였던 파라미터가 `required: true`로 변경 |
| `param.removed` | 예 | base에 있던 파라미터가 head에서 삭제 |
| `param.added_optional` | 아니오 | 선택 파라미터 신규 추가 |

파라미터 스키마(`schema` 또는 `content`의 첫 미디어 타입 스키마)는 `request` 방향으로 재귀 비교한다.

## 요청 본문

| Code | Breaking | 조건 |
|------|----------|------|
| `request_body.removed` | 예 | base의 `requestBody`가 head에 없음 |
| `request_body.added_required` | 예 | 새 `requestBody`가 `required: true`로 추가 |
| `request_body.became_required` | 예 | 선택이던 `requestBody`가 필수로 변경 |
| `request_body.added_optional` | 아니오 | 선택 `requestBody` 신규 추가 |
| `request_body.media_type_removed` | 예 | 기존 미디어 타입(예: `application/json`)이 head에서 삭제 |
| `request_body.media_type_added` | 아니오 | 새 미디어 타입 추가 |

응답에도 같은 규칙 코드가 `response.media_type_removed` / `response.media_type_added`로 적용된다.

## 스키마 공통

스키마는 `$ref`를 해소한 뒤 비교하고, `allOf`는 멤버를 병합한 유효 스키마 뷰로 본다. `oneOf`/`anyOf`는 브랜치 개수와 같은 인덱스 브랜치를 비교한다.

| Code | Breaking | 조건 |
|------|----------|------|
| `schema.type_changed` | 예 | `type` 집합 변경(예: `string` → `integer`, `nullable` 변경 포함). request에서 무제약(`type` 없음)→유형 제한, response에서 유형→무제약도 해당 |
| `schema.enum_narrowed` | 예 | `enum`에서 값이 하나 이상 제거됨 |
| `schema.enum_added` | request만 예 / response 아니오 | base에 없던 `enum` 제약이 추가됨 (요청 입력 제한) |
| `schema.enum_removed` | response만 예 / request 아니오 | `enum` 제약 자체가 사라짐 (응답이 임의 값 가능) |
| `schema.enum_expanded` | 아니오 | `enum`에 새 값이 추가됨 |
| `schema.removed` | response만 예 / request 아니오 | 스키마 자체가 사라짐 |
| `schema.added` | request만 예 / response 아니오 | 스키마 자체가 새로 생김 |
| `schema.items_removed` | 예 | 배열 `items` 스키마 삭제 |
| `schema.additional_properties_restricted` | request만 예 | `additionalProperties`가 `false`로 바뀌어 여분 필드를 거부 |
| `schema.additional_properties_relaxed` | 아니오 | `additionalProperties: false` 제약 해제 |
| `schema.oneOf_reduced` / `schema.anyOf_reduced` | 예 | 조합 브랜치 개수가 줄어듦 |
| `schema.oneOf_removed` / `schema.anyOf_removed` | 예 | `oneOf`/`anyOf` 정의가 사라짐 |
| `schema.oneOf_added` / `schema.anyOf_added` | request만 예 / response 아니오 | `oneOf`/`anyOf` 정의가 새로 생김 |
| `schema.oneOf_expanded` / `schema.anyOf_expanded` | 아니오 | 조합 브랜치 개수가 늘어남 |

## 객체 필드(`properties` / `required`)

| Code | Breaking | 조건 |
|------|----------|------|
| `schema.required_field_removed` | 예 | base에서 `required`였던 필드가 head `properties`에서 삭제되거나, 필드는 남았지만 `required` 목록에서 빠짐(response에서 보장이 깨짐 / request에서도 계약에서 빠짐) |
| `schema.property_removed` | 예 | 선택 필드가 `properties`에서 삭제됨 |
| `schema.required_field_added` | request만 예 / response 아니오 | request: 새 필수 필드 추가 또는 선택→필수 전환. response: 필수로 보장(강화) |
| `schema.required_field_relaxed` | request 아니오 / response 해당 없음 | request 필드가 필수→선택으로 완화 |
| `schema.field_added` | 아니오 | 새 필드 추가(응답 필수 포함, 메시지에 `(required)` 표시) |

필드 스키마는 이름이 같은 필드끼리 재귀 비교한다.

## `$ref` 해소와 순환 참조

- 로컬 JSON Pointer(`#/...`)만 해소한다. `~1`(→ `/`), `~0`(→ `~`) 이스케이프와 배열 인덱스를 지원한다.
- `$ref` 체인(`A -> B -> C`)은 끝까지 따라가고, 같은 참조가 체인에 다시 나오면 `circular $ref chain` 오류로 중단한다.
- 스키마 재귀 비교에서는 현재 재귀 경로에 같은 `(base_ref, head_ref, 방향)` 쌍이 다시 등장하면 순환 참조로 보고 그 지점 비교를 건너뛴다. 예: `Node.properties.children.items = $ref Node` 같은 자기 참조 스키마.
- 대상이 없는 로컬 `$ref`, `http://...`·`file.json#/...` 같은 외부 `$ref`는 `ref.unresolved`(non-breaking, 경고성)로 기록하고 해당 하위 비교만 건너뛴다. 원격 문서를 내려받지 않는다.
- 재귀 깊이 상한은 40, `$ref` 체인 상한은 20이다.

## 비교하지 않는 것 (의도적 범위 밖)

- 응답 헤더(`headers`), `security`/`securitySchemes`, `servers`, `tags`, `operationId`, `summary`/`description` 같은 메타데이터.
- `format`, `pattern`, `minimum`/`maximum`, `minLength`/`maxLength`, `multipleOf` 등 값 수준 제약.
- `discriminator`, `not`, `if/then/else`, `xml`, `example(s)`.
- YAML 입력과 OpenAPI 2.0(Swagger) 문서. 입력은 OpenAPI 3.x **JSON**만 지원한다.
- 경로 템플릿 정규화. `/users/{id}` → `/users/{userId}`는 경로 삭제+추가 두 건으로 보고된다.

## CLI와 종료 코드

```
python3 scripts/openapi_diff.py <base.json> <head.json> [--format text|json|markdown] [--ci]
```

| 옵션 | 설명 |
|------|------|
| `--format text` | 기본값. `BREAKING CHANGES (n)` / `NON-BREAKING CHANGES (n)` + 요약 줄 |
| `--format json` | `{ok, status, version, base, head, counts, findings}` 기계 판독용 |
| `--format markdown` | PR 코멘트·Step Summary용 표 리포트 |
| `--ci` | breaking change가 있으면 exit `1`, 없으면 exit `0` |
| `--version` | `openapi-diff-guard 1.0.0` 출력 |

| 종료 코드 | 의미 |
|-----------|------|
| `0` | 정상(또는 `--ci`에서 breaking 없음) |
| `1` | `--ci`에서 breaking change 1건 이상 |
| `2` | 인자 누락·파일 없음·JSON 파싱 실패·OpenAPI 3.x 형식 아님(`openapi` 필드가 `3.`으로 시작하지 않음) |

`--format json` 결과 예시:

```json
{
  "ok": false,
  "status": "fail",
  "version": "1.0.0",
  "base": "base.json",
  "head": "head.json",
  "counts": {"breaking": 2, "non_breaking": 1, "total": 3},
  "findings": [
    {
      "breaking": true,
      "code": "param.became_required",
      "message": "Parameter 'limit' (in query) changed from optional to required",
      "method": "GET",
      "path": "/users",
      "location": "parameters.query.limit"
    }
  ]
}
```
