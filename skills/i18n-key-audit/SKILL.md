---
name: i18n-key-audit
description: "Audits i18n locale files and source code for missing or extra keys, empty strings, interpolation placeholder mismatches, and translation keys that are used in code but undefined or never referenced. Use when a project ships multiple languages, before releasing a locale change or adding CI, when translation files have drifted apart, or when the user asks to check, sync, or clean up translation keys."
version: "1.0.0"
license: MIT
---

# i18n Key Audit

`locales/*.json`와 소스 코드를 서로 맞춰 둔다. 기준 로케일(en)을 축으로 다른 로케일의 누락 키·빈 문자열·보간 플레이스홀더 불일치를 잡고, `t('...')`·`$t('...')`·`useTranslations('ns')` 호출에서 미정의 키와 미사용 키를 찾아낸다. 표준 라이브러리만 쓰는 단일 Python 스크립트라 별도 설치가 필요 없다.

## When to Use

- "다국어 키 검사해줘", "i18n 누락 키 찾아줘", "번역 파일 싱크 맞춰줘", "새 언어 추가 전에 확인해줘" 같은 요청.
- 로케일 파일을 새로 추가했거나 번역가가 파일을 돌려줬는데 키가 어긋났을 때.
- `{{name}}`·`{count}`·`%s` 같은 플레이스홀더가 번역본에서 빠지거나 이름이 바뀌었을 때.
- 코드가 `t('key')`를 호출하는데 기준 로케일에 없는 키(=런타임에 키 문자열이 그대로 노출)를 잡고 싶을 때.
- 배포 전 CI에 i18n 검사를 넣으려 할 때, 또는 오래된 번역 키를 정리하려 할 때.

## Workflow

1. **로케일 위치 확인**
   - `--locales`를 지정하지 않으면 아래 후보 디렉토리를 순서대로 찾는다: `locales`, `messages`, `i18n`, `lang`, `src/locales`, `src/messages`, `src/i18n`, `public/locales`.
   - 로케일 파일 구조:
     - `locales/en.json`, `locales/ko.json` → 파일명이 로케일 이름.
     - `locales/en/common.json`, `locales/en/auth.json` → 최상위 폴더명이 로케일 이름이고 그 안의 JSON들을 합쳐 하나의 로케일로 본다.
   - 중첩 JSON은 점 표기 키로 펼친다 (`{"nav":{"home":"Home"}}` → `nav.home`). 리스트는 JSON 문자열로, 빈 객체·빈 배열은 빈 문자열로 취급한다.
   - 기준 로케일은 `--base`로 지정하거나, 없으면 `en`을 쓰고 그것도 없으면 알파벳 순 첫 로케일을 쓴다.

2. **구조 검사 실행**
   ```bash
   python3 scripts/i18n_audit.py check --locales locales --base en
   python3 scripts/i18n_audit.py check --locales locales --source src --json
   ```
   - `check`가 보는 것:
     - **누락 키** (`locale.missing`, 오류): 기준 로케일엔 있는데 대상 로케일에 없다.
     - **빈 문자열** (`locale.empty`, 오류): 값이 `""`이거나 공백뿐인 경우. 기준 로케일도 포함.
     - **보간 불일치** (`placeholder.missing` / `placeholder.extra`, 오류): 기준 문장과 대상 문장의 플레이스홀더 토큰을 개수까지 비교한다. `{{name}}`, `{name}`, `${name}`, `%s`·`%1$s`·`%d` 등을 인식한다.
     - **여분 키** (`locale.extra`, 경고): 대상 로케일에만 있는 키.
     - **코드 대조** (`--source` 지정 시): 아래 3~4단계의 코드 스캔을 함께 수행한다.
   - 출력 형식: 기본은 사람이 읽는 `ERROR`/`WARNING`/`INFO` 그룹, `--json`(기계 판독), `--ci`(GitHub Actions `::error`/`::warning` 주석), `--strict`(경고도 실패), `--quiet`(오류가 없으면 한 줄 요약).

3. **코드 스캔**
   ```bash
   python3 scripts/i18n_audit.py scan-code --locales locales --source src
   ```
   - `--source` 기본값은 현재 디렉토리(`.`). `--source`는 여러 번 지정할 수 있다.
   - 인식하는 호출: `t('key')`, `t("key")`, `` t(`key`) ``, `$t('key')`, `i18n.t('key')`, `translate('key')`. 템플릿 리터럴 안에 `${...}`가 있으면 동적 키로 보고 건너뛴다 (`t(someVar)`도 건너뜀).
   - 네임스페이스: 파일 안에 `useTranslations('ns')`·`getTranslations('ns')`·`useTranslation('ns')`·`withTranslation('ns')`가 있으면 `t('key')`를 먼저 `ns.key`로 풀어 보고, 없으면 원래 키로 본다. 네임스페이스가 기준 로케일에 없으면 `code.namespace` 경고.
   - 결과:
     - `code.undefined` (오류): 코드에서 쓴 키가 기준 로케일에 없음.
     - `code.unused` (경고): 기준 로케일에 있지만 스캔한 코드에서 한 번도 참조되지 않음.
     - `code.nocalls` (안내): 스캔한 파일에서 `t()`/`$t()` 호출을 못 찾음.
   - 스캔 대상 확장자: `.js .jsx .ts .tsx .mjs .cjs .vue .svelte .astro .html`. `node_modules`, `dist`, `build`, `.next`, `coverage`, `.git` 등은 건너뛴다.

4. **누락 키 동기화**
   ```bash
   python3 scripts/i18n_audit.py sync --locales locales --locale ko              # 미리보기
   python3 scripts/i18n_audit.py sync --locales locales --locale ko --write      # 실제 반영
   python3 scripts/i18n_audit.py sync --locales locales --locale ja --empty --write   # 빈 문자열 골격만 추가
   ```
   - 기준 로케일에만 있는 키를 대상 로케일 JSON의 같은 중첩 위치에 추가한다.
   - `--write`는 먼저 `<file>.bak-YYYYMMDD-HHMMSS` 백업을 만들고, 기존 값은 건드리지 않은 채 새 키만 붙인다. 기존 JSON은 `indent=2`, `ensure_ascii=False`로 다시 쓴다.
   - `--locale`을 생략하면 기준 로케일을 뺀 모든 로케일이 대상이다.
   - `check --sync`로 검사와 함께 동기화 미리보기를 볼 수 있고, `check --sync --write`면 실제로 반영한다.
   - 동기화는 로케일당 파일이 하나일 때만 지원한다. 여러 파일로 나뉜 로케일은 exit `2`로 알린다.

5. **CI에 연결**
   ```yaml
   - name: i18n key audit
     run: python3 scripts/i18n_audit.py check --locales locales --source src --ci
   ```
   - exit code `1`이면 job이 실패한다. 경고(여분 키·미사용 키)까지 막으려면 `--strict`를 붙인다.

6. **결과 해석 후 조치**
   - `locale.missing` → `sync --write`로 키를 채운 뒤 번역을 입힌다. 동기화는 기준 언어 문자열을 복사하므로 번역이 끝난 값은 사람이 확인해야 한다.
   - `placeholder.missing`/`placeholder.extra` → 번역문의 변수명을 기준 로케일에 맞춘다. 코드가 다른 변수를 넘기고 있다면 호출부도 확인한다.
   - `code.undefined` → 오타거나 아직 기준 로케일에 추가되지 않은 키다. 기준 로케일에 키를 추가하거나 코드를 고친다.
   - `code.unused` → 지워도 되는지 확인한다. 동적으로 조합되는 키(`t(\`errors.${code}\`)`)는 스캔에서 빠지므로 경고만 보고 바로 지우지 않는다.

## Output / Deliverables

- 검사 결과 리포트:
  - 기본: `ERROR (n)` / `WARNING (n)` / `INFO (n)` 그룹, 각 항목은 `코드: 메시지 [파일:줄]`, 마지막에 `i18n-audit: N error(s), N warning(s), N note(s) — result: OK|FAILED`.
  - `--json`: `{"ok", "version", "base", "locales", "counts", "findings", "sync", "written"}` — `findings[]`는 `severity`, `code`, `key`, `locale`, `file`, `line`, `message`. `sync`/`written`은 sync 실행 시에만 포함.
  - `--ci`: `::error file=...,line=...::[code] 메시지` 주석 + 한 줄 요약.
- `sync --write` 실행 시 갱신된 로케일 JSON과 `<file>.bak-<타임스탬프>` 백업 파일, `+ locale  key = value` 형태의 추가 목록.
- 종료 코드: `0` 정상, `1` 오류(또는 `--strict`에서 경고), `2` 사용법·파일·JSON 파싱 문제.

## Constraints & Error Handling

- **기준 로케일을 먼저 고치지 않는다.** 기준 로케일에 없는 키를 코드가 쓰고 있다면, 그 키가 정말 필요한지(오타인지, 다른 로케일에만 있는지) 확인한 뒤 기준 로케일에 추가한다.
- `code.unused` 경고는 동적 키 조합·외부 라이브러리 경유 호출 때문에 거짓일 수 있다. 확인 없이 키를 지우지 않는다.
- 로케일 경로가 없거나 JSON이 깨져 있으면 exit `2`와 함께 경로·파싱 오류를 알린다. JSON 최상위가 배열이거나 객체가 아니어도 exit `2`다.
- 중첩 객체는 점(`.`)으로 펼치므로, 키 이름 자체에 점이 들어간 평면 JSON과 중첩 JSON이 섞이면 구분되지 않는다. 한 프로젝트에서는 한 형태로 통일한다.
- `{{name}}`·`{name}`·`${name}`·printf(`%s`, `%1$s`, `%d` 등)만 플레이스홀더로 본다. ICU MessageFormat의 `{count, plural, ...}` 같은 복합 구문은 `{name}` 토큰으로 잡히지 않으므로 해당 문장은 수동으로 확인한다.
- 플레이스홀더 비교는 **토큰과 개수**만 본다. 문장부호·어순·의미는 검사하지 않는다. 문법·톤은 사람이 리뷰한다.
- 번역 품질이나 누락된 언어를 대신 판단하지 않는다. 번역문을 자동 생성하거나 덮어쓰지 않으며, `sync --write`는 기존 값에 손을 대지 않고 빠진 키만 추가한다.
- 스캔은 정적 정규식 기반이다. `t(\`key.${x}\`)`, `t(variable)`, 문자열 상수 간접 참조는 검사하지 못한다.
- 파이썬 3.10+가 필요하다 (타입 힌트 문법). 다른 런타임만 있는 저장소에서는 `python3 scripts/i18n_audit.py --version`으로 먼저 확인한다.
- 참고: `references/supported-formats.md` (지원 로케일 구조·플레이스홀더·코드 패턴·CLI·exit code 전체).
