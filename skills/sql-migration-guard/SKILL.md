---
name: sql-migration-guard
description: "Statically analyzes SQL migration files for destructive or locking changes — DROP TABLE/COLUMN, TRUNCATE, ADD COLUMN NOT NULL without default, non-concurrent index builds, UPDATE/DELETE without WHERE, LOCK TABLE, and risky constraint additions — and reports each with a severity, location, and safe alternative plus CI-friendly exit codes. Use when reviewing a SQL migration before deploying, when a pull request adds or edits schema migrations, or when the user asks whether a migration is safe or will lock a table."
version: "1.0.0"
license: MIT
---

# SQL Migration Guard

SQL 마이그레이션 파일(`.sql`)을 정적으로 분석해 되돌릴 수 없는 데이터 손실, 테이블 락·리라이트, 배포 호환성 깨짐을 심각도별로 보고한다. 표준 라이브러리만 쓰는 단일 Python 스크립트라 별도 설치가 필요 없다.

## When to Use

- "이 마이그레이션 위험한 거 있어?", "배포 전에 SQL 리뷰해줘", "락 걸릴 만한 변경 확인해줘" 같은 요청.
- PR에서 `migrations/*.sql`이 추가·수정됐을 때 CI에 위험 변경 게이트를 걸려 할 때.
- `DROP COLUMN`, `TRUNCATE`, `NOT NULL` 컬럼 추가, `CREATE INDEX`, `UPDATE`/`DELETE` 같은 변경이 실제 운영 DB에 안전한지 한눈에 표로 보고 싶을 때.
- PostgreSQL·MySQL·SQLite 중 대상 엔진에 맞는 안전한 대안(`CONCURRENTLY`, `NOT VALID`, 온라인 DDL 등)을 제안받고 싶을 때.

## Workflow

1. **입력 확인**
   - `.sql` 파일 하나 이상 또는 디렉터리(하위 `*.sql` 재귀 수집, 경로 정렬)를 인자로 받는다. 파일은 UTF-8(BOM 허용)이어야 한다.
   - `--dialect`로 대상 엔진을 고른다: `postgres`(기본), `mysql`, `sqlite`. 제안 문구와 일부 규칙(`CONCURRENTLY`, `NOT VALID`, MySQL `MODIFY`/`ADD INDEX`, SQLite 인덱스 심각도)이 달라진다.

2. **분석 실행**
   ```bash
   python3 scripts/sql_migration_guard.py migrations/
   python3 scripts/sql_migration_guard.py migrations/ --dialect mysql --format json
   python3 scripts/sql_migration_guard.py migrations/ --format markdown > sql-report.md
   python3 scripts/sql_migration_guard.py migrations/ --ci
   ```
   - 토크나이저가 주석(`--`, `/* */`, MySQL 또는 줄 시작의 `#`)·문자열 리터럴·따옴표 식별자·PostgreSQL 달러 인용(`$$ ... $$`)을 건너뛰며 문장을 `;`로 분리하고, 각 문장의 시작 줄 번호를 기록한다.
   - 파괴적 DDL: `DROP TABLE`·`DROP SCHEMA`·`DROP DATABASE`·`DROP COLUMN`·`TRUNCATE`·`DROP CONSTRAINT`·`DROP INDEX`(비동시).
   - 파괴적 DML: 최상위 `WHERE`가 없는 `DELETE`/`UPDATE`, `WHERE 1=1`/`WHERE TRUE` 같은 `TAUTOLOGICAL_WHERE`(서브쿼리 안 `WHERE`는 세지 않음).
   - 락·리라이트: `ADD COLUMN ... NOT NULL`(DEFAULT 없음), volatile DEFAULT(`random()`/`gen_random_uuid()`/`nextval()`/`clock_timestamp()`), `ALTER COLUMN ... TYPE`·MySQL `MODIFY`/`CHANGE`, `SET NOT NULL`, `CREATE INDEX`에 `CONCURRENTLY` 없음(MySQL `ALTER TABLE ... ADD INDEX` 포함), 트랜잭션 안 `CREATE INDEX CONCURRENTLY`, `LOCK TABLE`, `ADD CONSTRAINT` PRIMARY KEY/UNIQUE/FOREIGN KEY/CHECK.
   - 호환성: `RENAME COLUMN`/`RENAME TABLE`.
   - `BEGIN`/`START TRANSACTION`~`COMMIT`/`ROLLBACK`로 명시된 트랜잭션을 추적해 그 안의 `CREATE INDEX CONCURRENTLY`를 `CONCURRENTLY_IN_TRANSACTION`으로 잡는다. 마이그레이션 도구가 파일을 자동으로 트랜잭션 래핑하면 `--assume-transaction`을 켠다.
   - 전체 규칙 코드·판정 기준·안전 패턴은 `references/danger-rules.md`를 펼쳐 확인한다.

3. **결과 해석 후 조치**
   - `critical`(데이터 손실) → 백업/PITR 확인, 참조 코드 제거·이름 변경 보존 등 2단계 배포를 먼저 제안한다.
   - `high`(실패·장시간 락) → nullable 추가 후 백필, `CONCURRENTLY`, `NOT VALID` + `VALIDATE CONSTRAINT` 같은 안전한 순서로 다시 쓴다.
   - `medium`/`low` → 배포 순서·트래픽 시간대·엔진 버전을 확인하고 필요하면 `--ignore`·`--fail-on`으로 기준선을 조정한다.
   - 각 발견 항목의 `fix`(safe alternative) 문장을 리뷰 코멘트에 그대로 붙여도 된다.

4. **CI에 연결**
   ```yaml
   - name: SQL migration guard
     run: python3 scripts/sql_migration_guard.py migrations/ --ci --format markdown >> "$GITHUB_STEP_SUMMARY"
   ```
   - `--ci`는 `--fail-on`(기본 `high`) 이상 발견이 있으면 exit `1`, 없으면 exit `0`이다. `--fail-on critical|high|medium|low|none`으로 기준선을 바꾼다.
   - `--ignore CODE1,CODE2`로 특정 규칙만 끌 수 있다(반복 가능, 대소문자 무시).

## Output / Deliverables

- `--format text`(기본): 헤더(`SQL Migration Guard — N file(s), N statement(s), dialect: ...`), `MIGRATION FINDINGS (n)` 아래 항목별 `[severity] CODE  file:line table=...`, `statement:` / `risk:` / `fix:` 줄, 마지막 요약 `sql-migration-guard: N critical, N high, N medium, N low — result: PASS|FAIL (fail-on: high)`.
- `--format json`: `{"ok", "version", "dialect", "fail_on", "files": [{"path", "statements"}], "counts": {"critical", "high", "medium", "low", "total"}, "findings": [{"severity", "code", "message", "file", "line", "table", "statement", "suggestion"}]}`. `ok`는 `--fail-on` 기준 실패가 없을 때만 `true`.
- `--format markdown`: `# SQL Migration Guard Report` + 결과·다이얼렉트 요약 + `## Findings (n)` 표(`| Severity | Code | Location | Table | Risk | Safe alternative |`). PR 코멘트·`$GITHUB_STEP_SUMMARY`에 바로 붙일 수 있다.
- 종료 코드: `0` 정상(또는 `--ci`에서 기준선 미만), `1` `--ci`에서 기준선 이상 발견, `2` 사용법·파일·디렉터리·읽기/디코딩 오류.
- 참고 문서: `references/danger-rules.md` (규칙 코드·심각도·안전 패턴·CLI·JSON 스키마).

## Constraints & Error Handling

- 파이썬 3.9+ 표준 라이브러리만 사용한다. 서드파티 패키지·네트워크 접근이 없다.
- 토큰 기반 정적 분석이다. 주석·문자열 리터럴·달러 인용 본문 안의 SQL은 무시하고, 다중 파일에 걸친 상호작용·실제 테이블 크기·트랜잭션 자동 래핑은 알지 못한다(필요 시 `--assume-transaction`).
- 지원하지 않는 포맷: YAML/Go/Liquibase/Prisma 마이그레이션, MySQL `DELIMITER` 재정의, SQL Server `GO` 배치. 파일은 UTF-8(BOM 허용)만 읽는다.
- 파일이 없거나, 디렉터리에 `.sql`이 없거나, 읽기/디코딩에 실패하면 exit `2`와 stderr 오류 메시지를 출력한다(`--format json`이면 `{"ok": false, "version": "...", "error": "..."}`도 stdout에 출력). `--ci`여도 오류는 `1`이 아니라 `2`로 구분된다.
- `DELETE`/`UPDATE`의 최상위 `WHERE` 판정은 괄호 깊이 0의 `WHERE`만 센다. `WHERE 1=1`·`WHERE TRUE`·`WHERE '1'='1'`만 항상 참으로 본다(`WHERE 1=1 AND active` 같은 부분 조건은 잡지 않음).
- 결과는 결정적이다. 같은 입력이면 파일 → 줄 → 심각도 → 코드 순으로 같은 출력이 나온다.
- `ALTER TABLE`의 각 액션은 별도 발견 항목으로 보고되고 줄 번호는 그 액션이 시작되는 줄이다. `USING INDEX`(PG)와 `NOT VALID`(PG)는 안전한 2단계 패턴으로 보고 건너뛴다.
