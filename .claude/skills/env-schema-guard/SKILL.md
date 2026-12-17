---
name: env-schema-guard
description: "Declares every environment variable in a JSON schema and checks .env files against it for missing, mistyped, or out-of-range values, drift with the example file, variables read in code but never declared, and values that look like live credentials. Use when a project's env config breaks between machines, before deploying or adding CI, when an env template has drifted from the code, or when the user asks to audit, validate, or generate .env files and their schema."
version: "1.0.0"
license: MIT
---

# Env Schema Guard

`.env`, `.env.example`, 그리고 코드가 서로 어긋나지 않게 묶어 둔다. 하나의 JSON 스키마에 환경변수를 선언하면, 값의 타입·범위·필수 여부를 검사하고, 코드가 읽는 변수와 스키마를 대조하고, 커밋될 파일에 실제 자격증명이 들어갔는지 잡아낸다. 표준 라이브러리만 쓰는 단일 스크립트라 별도 설치가 필요 없다.

## When to Use

- "환경변수 검사해줘", "env 검증", "`.env` 정리해줘", "왜 배포에서만 죽지" 같은 요청.
- 새로 합류한 사람의 `.env`가 동작하지 않을 때 (누락·오타·타입 문제).
- 코드가 `process.env.X`를 읽는데 스키마에 없는 변수가 생겼을 때 (drift).
- `.env.example`에 실제 키가 커밋됐을까 걱정될 때.
- 배포 전 CI에 env 검사를 넣으려 할 때. 또는 `envguard.json`을 처음 만들 때.

## Workflow

1. **스키마 확인 또는 생성**
   - 이미 `envguard.json`이 있으면 그대로 쓴다.
   - 없으면 기존 env 파일에서 추론한다.
     ```bash
     python3 scripts/envguard.py init --env .env --out envguard.json
     ```
     - 추론 규칙: 값이 `true/false/yes/no`면 `bool`, 정수면 `int`(`PORT`는 `port`), 소수면 `float`, `http(s)://`면 `url`, 이메일 모양이면 `email`, 나머지는 `string`. 이름에 `SECRET|PASSWORD|TOKEN|API_KEY|PRIVATE|CREDENTIAL|DSN|AUTH`가 들어가면 `secret: true`(+16자 이상이면 `min_length: 16`). 추론된 변수는 모두 `required: true`.
   - 추론 결과는 시작점일 뿐이다. `enum`, `pattern`, `default`, `required_if`는 사람이 채운다. 필드 의미는 `references/schema-format.md`에 있다.
   - 예시 골격: `templates/envguard.json`.

2. **검사 실행**
   ```bash
   python3 scripts/envguard.py check \
     --schema envguard.json --env .env \
     --example .env.example --scan src
   ```
   - `--schema` 기본 `envguard.json`, `--env` 기본 `.env`.
   - `--example`은 커밋되는 템플릿(`.env.example` 등)이다. 키 집합 차이와 자격증명 노출을 검사한다.
   - `--scan`은 코드에서 env 참조를 찾을 디렉토리 또는 단일 파일이다.
   - 출력 형식: `--json`(기계 판독), `--ci`(GitHub Actions `::error` 주석), 기본은 사람이 읽는 그룹 출력.
   - `--strict`는 경고도 실패로 처리하고, `--strict-keys`는 `allow_extra: true`여도 선언 밖 변수를 오류로 본다. `--quiet`는 오류가 없을 때 한 줄만 낸다.

3. **검사 항목 확인** — 스크립트가 보는 것:
   - **누락**: `required: true`인데 없거나 빈 값. `required_if` 조건이 성립하면 그 변수도 필수로 바뀐다 (`"required_if": "STORAGE_DRIVER=s3"`).
   - **타입**: `string`, `int`, `float`, `bool`, `url`, `email`, `json`, `uuid`, `port`.
   - **범위·형태**: `min_length`/`max_length`, `min`/`max`, `pattern`(Python 정규식, `re.search`), `enum`/`values`/`one_of`.
   - **선언 밖 변수**: 스키마에 없는 키는 `allow_extra`가 `false`면 오류, `true`면 경고.
   - **템플릿 드리프트**: `--example`에만 있는 키, `.env`에만 있는 키.
   - **자격증명 노출**: AWS 키, `sk-` 키, GitHub·Slack·Google 토큰, JWT, 개인 키 블록, 비밀번호가 들어간 연결 문자열, 그리고 비밀스러운 이름 + 높은 엔트로피 값. 템플릿 파일에서 발견되면 오류, 로컬 env 파일에서 발견되면 경고/참고.
   - **코드 대조** (`--scan`): `process.env.X`, `import.meta.env.X`, `os.environ["X"]`, `os.getenv("X")`, `ENV["X"]`, `os.Getenv("X")`, `Deno.env.get("X")`, `getenv("X")`, `$_ENV["X"]`를 찾아 (a) 코드가 읽지만 스키마에 없음=오류, (b) 스키마에 있고 읽히지만 값도 기본값도 없음=경고, (c) 선언됐지만 코드에서 안 읽힘=경고.

4. **누락 키 보충**
   ```bash
   python3 scripts/envguard.py sync --env .env --example .env.example          # 미리보기
   python3 scripts/envguard.py sync --env .env --example .env.example --write  # 실제 추가
   ```
   - `--write`는 `.env.bak-YYYYMMDD-HHMMSS` 백업을 먼저 만들고 템플릿의 키·값을 파일 끝에 덧붙인다. 기존 값은 건드리지 않는다.

5. **CI에 연결**
   ```yaml
   - name: env schema
     run: python3 scripts/envguard.py check --schema envguard.json --env .env --example .env.example --scan src --ci
   ```
   - exit code `1`이면 job이 실패한다. 경고까지 막으려면 `--strict`를 붙인다.

6. **결과 해석 후 조치** — 오류는 스키마 또는 env 파일 중 틀린 쪽을 고친다. 코드 대조에서 `code.undeclared`가 나오면 스키마에 항목을 추가하는 것이 보통이고, 변수를 지운 흔적이면 코드를 고친다.

## Output / Deliverables

- `envguard.json` — 프로젝트 env 스키마 (필요 시 `init`이 생성, 이후 수동 보강).
- 검사 결과 리포트:
  - 기본: `ERROR (n)` / `WARNING (n)` / `INFO (n)` 그룹과 `파일:줄` 위치, 마지막에 `envguard: N error(s), N warning(s), N note(s)` + `result: OK|FAILED`.
  - `--json`: `{"ok", "version", "files", "counts", "findings"}` — `findings[]`는 `severity`, `code`, `key`, `file`, `line`, `message`.
  - `--ci`: `::error file=...,line=...::message` 주석 + 한 줄 요약.
- `sync --write` 실행 시 갱신된 `.env`와 `.env.bak-<타임스탬프>` 백업.
- 종료 코드: `0` 정상, `1` 오류(또는 `--strict`에서 경고), `2` 사용법·파일 문제.

## Constraints & Error Handling

- **스키마를 코드보다 먼저 고치지 않는다.** 실제로 쓰이는 변수인지 확인한 뒤 스키마를 늘린다. `code.unused` 경고는 동적 키 접근(`process.env[name]`)일 수 있으니 그대로 지우지 않는다.
- 스키마가 없거나 읽히지 않으면 exit `2`와 함께 경로를 알린다. env 파일이 없으면 역시 `2`다.
- 값의 실제 유효성을 애플리케이션 대신 판단하지 않는다. `url`은 스킴 유무만, `email`은 모양만 본다. 원격 도달성·자격증명 유효성은 이 도구의 범위가 아니다.
- 비밀값을 출력하지 않는다. 리포트는 변수 이름과 이유만 남기고 값은 절대 싣지 않는다.
- `.env`를 커밋 대상으로 옮기지 않는다. 자격증명 경고는 위치를 알려줄 뿐 파일을 옮기거나 지우지 않는다.
- 여러 줄 따옴표 값은 지원하지 않는다. 그런 값이 있으면 파싱 경고가 나므로 해당 키를 한 줄로 바꾼다.
- 파이썬 3.10+가 필요하다 (타입 힌트 문법). 다른 런타임만 있는 저장소에서는 `python3 scripts/envguard.py --version`으로 먼저 확인한다.
- 참고: `references/schema-format.md` (필드·타입·코드 패턴·CI·exit code 전체), `templates/envguard.json` (시작용 스키마).
