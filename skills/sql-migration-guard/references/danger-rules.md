# SQL Migration Guard — Danger Rules Reference

이 문서는 `scripts/sql_migration_guard.py`가 탐지하는 규칙 코드, 심각도, 판정 기준,
안전한 대안, CLI·출력 스키마, 지원 범위를 정리한다.

## 심각도 단계

| Severity | 의미 | 기본 `--ci` 실패 여부 |
|---|---|---|
| `critical` | 되돌릴 수 없는 데이터 손실 (테이블·컬럼 삭제, 전체 삭제) | 실패 (기본 `--fail-on high`) |
| `high` | 대형 테이블에서 실패하거나 쓰기를 오래 막는 변경 | 실패 |
| `medium` | 락/리라이트/배포 호환성 위험이 있는 변경 | 통과 (`--fail-on medium`부터 실패) |
| `low` | 구버전 엔진·거대 테이블에서만 문제가 되는 변경 | 통과 (`--fail-on low`부터 실패) |

`--fail-on {critical,high,medium,low,none}`으로 실패 기준선을 바꾼다. `--ci`가 없으면
발견이 있어도 종료 코드는 항상 `0`(리포트만 출력)이다.

## 규칙 코드

### 파괴적 DDL

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `DROP_TABLE` | critical | `DROP TABLE ...` | 모든 행이 영구 삭제됨 | 백업/PITR 확인, 앱에서 참조 제거 후 `*_deprecated`로 이름만 바꿔 보존하고 유예 기간 뒤 삭제 |
| `DROP_COLUMN` | critical | `ALTER TABLE ... DROP [COLUMN] ...` | 컬럼 데이터 영구 손실 | 앱 배포로 읽기 제거 → 백업 → 다음 마이그레이션에서 삭제. 급하면 rename으로 보류 |
| `TRUNCATE_TABLE` | critical | `TRUNCATE [TABLE] ...` | WHERE 불가, 전체 행 삭제(일부 엔진은 롤백 불가) | 배치 `DELETE ... WHERE`, 새 빈 테이블/파티션 교체 |
| `DROP_SCHEMA` | critical | `DROP SCHEMA ...` | 스키마 내 모든 객체 삭제 | 대상 재확인·백업, 객체별 삭제 |
| `DROP_DATABASE` | critical | `DROP DATABASE ...` | DB 전체 삭제 | 대상 재확인·백업 |
| `DROP_INDEX_NON_CONCURRENTLY` | medium | `DROP INDEX ...` (PG에서 `CONCURRENTLY` 없음 / MySQL·SQLite) | 인덱스 삭제 중 쓰기 락 | PG: `DROP INDEX CONCURRENTLY` (트랜잭션 밖). MySQL: `ALTER TABLE ... DROP INDEX ... ALGORITHM=INPLACE, LOCK=NONE` (테이블 내 `DROP INDEX`는 `DROP_INDEX_NON_CONCURRENTLY`로도 잡힘) |
| `DROP_CONSTRAINT` | medium | `ALTER TABLE ... DROP CONSTRAINT ...` / `DROP PRIMARY KEY` 등 | 무결성 제약이 조용히 사라짐 | 앱·데이터가 여전히 제약을 만족하는지 확인, 스키마 백업 |

### 파괴적 DML

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `DELETE_WITHOUT_WHERE` | critical | 최상위 `WHERE` 없는 `DELETE` | 테이블 전체 행 삭제 | `WHERE` 추가, 의도된 것이면 백업 후 `TRUNCATE` |
| `UPDATE_WITHOUT_WHERE` | critical | 최상위 `WHERE` 없는 `UPDATE` | 전체 행 재작성·장시간 락 | `WHERE` 추가 또는 배치 업데이트로 분할. 서브쿼리 안의 `WHERE`는 최상위로 세지 않음 |
| `TAUTOLOGICAL_WHERE` | high | `WHERE 1=1` / `WHERE TRUE` / `WHERE '1'='1'` | 조건이 항상 참 → `WHERE` 없는 것과 동일 | 실제 조건으로 교체 |

### 락·리라이트 유발 DDL

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `ADD_COLUMN_NOT_NULL_NO_DEFAULT` | high | `ADD [COLUMN] ... NOT NULL` (DEFAULT 없음) | 행이 있는 테이블에서 실패 | nullable로 추가 → 배치 백필 → DEFAULT 설정 → `SET NOT NULL` |
| `ADD_COLUMN_NOT_NULL_WITH_DEFAULT` | low | `ADD [COLUMN] ... NOT NULL DEFAULT <상수>` | 최신 엔진은 빠르지만 구버전 PG(<11)/대형 MySQL은 리라이트 | 거대 테이블은 nullable + 백필 고려 |
| `ADD_COLUMN_VOLATILE_DEFAULT` | medium | `ADD [COLUMN] ... DEFAULT random()/gen_random_uuid()/nextval()/clock_timestamp()` | PG에서 volatile 기본값은 테이블 전체 리라이트 | nullable 추가 → 배치 백필 → 기본값 설정 |
| `ALTER_COLUMN_TYPE` | high | `ALTER [COLUMN] ... TYPE ...`, MySQL `MODIFY`/`CHANGE` | 테이블 리라이트 + ACCESS EXCLUSIVE 락, 데이터 잘림 가능 | 새 컬럼 + 백필 + 스왑, `USING` 캐스트 검증 후 저트래픽 시간대 실행 |
| `SET_NOT_NULL` | medium | `ALTER [COLUMN] ... SET NOT NULL` | 전체 스캔 + ACCESS EXCLUSIVE 락 | NULL 정리 → `CHECK (col IS NOT NULL) NOT VALID` → `VALIDATE CONSTRAINT` → `SET NOT NULL` |
| `CREATE_INDEX_NON_CONCURRENTLY` | high(MySQL/PG), medium(SQLite) | `CREATE [UNIQUE] INDEX`에 `CONCURRENTLY` 없음 / MySQL `ALTER TABLE ... ADD INDEX` | 인덱스 빌드 동안 쓰기 차단 | PG: `CREATE INDEX CONCURRENTLY`(트랜잭션 밖). MySQL: `ALGORITHM=INPLACE, LOCK=NONE` 또는 gh-ost/pt-osc. SQLite: 저트래픽 시간대 |
| `CONCURRENTLY_IN_TRANSACTION` | high | `BEGIN ... COMMIT` 안의 `CREATE INDEX CONCURRENTLY` (또는 `--assume-transaction`) | PG에서 실행 자체가 실패 | 별도 마이그레이션·트랜잭션 밖에서 실행. 마이그레이션 도구의 파일 단위 트랜잭션 래핑을 끄기 |
| `LOCK_TABLE` | high | `LOCK [TABLE|TABLES] ...` | 다른 세션 차단 | 명시적 락 제거, 불가피하면 최약 모드(`ROW EXCLUSIVE`)와 짧은 `lock_timeout` |
| `ADD_PRIMARY_KEY` / `ADD_UNIQUE_CONSTRAINT` | medium | `ADD [CONSTRAINT ...] PRIMARY KEY` / `UNIQUE`, 컬럼 정의의 인라인 `PRIMARY KEY`/`UNIQUE` | 유니크 인덱스 빌드 동안 락 | PG: `CREATE UNIQUE INDEX CONCURRENTLY` 후 `ADD CONSTRAINT ... UNIQUE USING INDEX ...` (`USING INDEX`가 있으면 안전 패턴으로 보고 건너뜀). MySQL: 온라인 DDL·gh-ost |
| `ADD_FOREIGN_KEY` | medium | `ADD [CONSTRAINT ...] FOREIGN KEY` / `REFERENCES` | 기존 모든 행 검증 중 락 | PG: `NOT VALID`로 추가 후 `VALIDATE CONSTRAINT` 분리 (`NOT VALID`가 있으면 건너뜀). MySQL: 온라인 DDL 도구 |
| `ADD_CHECK_CONSTRAINT` | low | `ADD [CONSTRAINT ...] CHECK` | 기존 행 전체 스캔 | PG: `NOT VALID` 추가 후 `VALIDATE CONSTRAINT` (`NOT VALID`면 건너뜀) |

### 호환성 깨짐

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `RENAME_COLUMN` | medium | `ALTER TABLE ... RENAME [COLUMN] a TO b` | 배포 중인 앱 코드/쿼리 깨짐 | add-new → dual-write → 백필 → remove-old, 또는 호환 뷰와 함께 동시 배포 |
| `RENAME_TABLE` | medium | `ALTER TABLE ... RENAME TO ...` | 위와 동일 | 위와 동일 |

## 절대 잡지 않는(안전으로 통과시키는) 패턴

- 주석(`--`, `/* ... */`, MySQL 또는 줄 시작의 `#`)과 문자열 리터럴, PostgreSQL 달러 인용(`$$ ... $$`) 안의 SQL은 분석하지 않는다.
- `CREATE INDEX CONCURRENTLY`(트랜잭션 밖), `DROP INDEX CONCURRENTLY`(PG), `ADD CONSTRAINT ... NOT VALID`, `ADD CONSTRAINT ... UNIQUE USING INDEX`, `VALIDATE CONSTRAINT`.
- nullable 컬럼 추가(`DEFAULT` 유무 무관, volatile 제외), `ALTER COLUMN ... SET DEFAULT` / `DROP DEFAULT` / `DROP NOT NULL`, `CREATE TABLE`, `INSERT`, `SELECT`, `WHERE`가 있는 `UPDATE`/`DELETE`.
- `DELETE`/`UPDATE`의 서브쿼리 괄호 안에만 있는 `WHERE`는 최상위 `WHERE`로 세지 않는다.

## CLI

```bash
python3 scripts/sql_migration_guard.py migrations/
python3 scripts/sql_migration_guard.py migrations/ add.sql --dialect mysql --format json
python3 scripts/sql_migration_guard.py migrations/ --format markdown > report.md
python3 scripts/sql_migration_guard.py migrations/ --ci
python3 scripts/sql_migration_guard.py migrations/ --ci --fail-on critical
python3 scripts/sql_migration_guard.py migrations/ --ignore ADD_COLUMN_NOT_NULL_WITH_DEFAULT,LOCK_TABLE
python3 scripts/sql_migration_guard.py migrations/ --assume-transaction --ci
```

| Flag | 기본값 | 설명 |
|---|---|---|
| `paths...` | (필수) | `.sql` 파일 또는 디렉터리(하위 `*.sql` 재귀, 정렬) |
| `--dialect` | `postgres` | `postgres` \| `mysql` \| `sqlite` — 제안 문구와 일부 규칙(`CONCURRENTLY`, `NOT VALID`, MySQL `MODIFY`/`ADD INDEX`, SQLite 인덱스 심각도)에 영향 |
| `--format` | `text` | `text` \| `json` \| `markdown` |
| `--ci` | off | `--fail-on` 이상 발견 시 exit `1` |
| `--fail-on` | `high` | `critical` \| `high` \| `medium` \| `low` \| `none` |
| `--ignore` | 없음 | 쉼표 구분 규칙 코드 무시(반복 가능, 대소문자 무시) |
| `--assume-transaction` | off | 모든 문장이 트랜잭션 안이라고 가정 → `CONCURRENTLY`를 `CONCURRENTLY_IN_TRANSACTION`으로 플래그 |

## 종료 코드

| Code | 의미 |
|---|---|
| `0` | `--fail-on` 이상 발견 없음 (또는 `--ci` 미사용) |
| `1` | `--ci` 사용 중 `--fail-on` 이상 발견 |
| `2` | 사용법 오류, 파일 없음, 디렉터리에 `.sql` 없음, 읽기/디코딩 실패 |

## 출력 스키마 (`--format json`)

```json
{
  "ok": false,
  "version": "1.0.0",
  "dialect": "postgres",
  "fail_on": "high",
  "files": [{"path": "migrations/001.sql", "statements": 3}],
  "counts": {"critical": 1, "high": 1, "medium": 0, "low": 0, "total": 2},
  "findings": [
    {
      "severity": "critical",
      "code": "DROP_COLUMN",
      "message": "Drops column legacy_email — the data is permanently lost.",
      "file": "migrations/001.sql",
      "line": 5,
      "table": "customers",
      "statement": "DROP COLUMN legacy_email",
      "suggestion": "Deploy app code that no longer reads the column first; ..."
    }
  ]
}
```

- `ok`는 `--fail-on` 기준으로 실패가 없을 때만 `true`.
- `line`은 구문(ALTER TABLE 액션)이 시작되는 줄 번호(1부터)다. `table`은 해당 없으면 `null`.
- 입력 오류(exit `2`) 시 `{"ok": false, "version": "...", "error": "..."}`를 stdout에, 메시지를 stderr에 출력한다.

## 지원 범위와 한계

- 단일 Python 3.9+ 표준 라이브러리만 사용한다. 네트워크·서드파티 의존성 없음.
- 파일 인코딩은 UTF-8(BOM 허용)만 지원한다. YAML/Go/Liquibase/Prisma 등 다른 마이그레이션 포맷이나 MySQL `DELIMITER` 재정의, SQL Server `GO` 배치 구분자는 지원하지 않는다.
- 토큰 기반 정적 분석이므로 다중 파일에 걸친 상호작용(예: 001에서 컬럼 추가 → 002에서 삭제), 실제 테이블 크기, 트랜잭션 래핑 설정은 알지 못한다. 로우 데이터로 꽉 찬 테이블 여부는 사람이 판단한다.
- `BEGIN`/`START TRANSACTION`~`COMMIT`/`ROLLBACK`/`END`로 명시된 트랜잭션만 추적한다. 마이그레이션 도구가 파일 단위로 자동 래핑한다면 `--assume-transaction`을 켠다.
- 결과는 결정적이다: 입력이 같으면 같은 순서(파일 → 줄 → 심각도 → 코드)로 출력된다.
