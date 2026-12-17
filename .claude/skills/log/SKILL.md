---
name: log
description: "Searches Claude Code prompt, response, and image logs plus session transcripts across every account to recover what was done before and restores it as usable context: file paths, conclusions, fixes, pitfalls, and the session to resume. Use when the user asks \"didn't I do this before\", \"how did we fix that\", \"when and why was this file changed\", or \"what was that command you gave me\"."
version: "1.0.0"
license: MIT
---

# /log — 과거 작업 기록 검색

사용자가 "예전에 했던 그 작업"을 물으면 로그에서 **찾아내서** 지금 하려는 일에 **바로 쓸 수 있게** 정리한다. 단순 검색 결과 나열이 아니라, 그때 무엇을 어떻게 했고 지금 무엇을 하면 되는지의 복원이 목적이다.

- 사용법: `/log [찾을 작업·키워드·파일명·에러메시지 | --recent | --session <id>]`
- 사용자 입력은 `$ARGUMENTS`로 들어온다.

## When to Use

- "분명 언젠가 이 작업 했었는데", "그때 그거 어떻게 해결했더라".
- "이 파일 언제 왜 고쳤지", "저번에 준 그 명령어 뭐였지".
- 과거에 한 작업을 이어받거나, 같은 문제를 다시 만났을 때.
- 최근 작업 타임라인을 확인하려 할 때 (`--recent`), 특정 세션 전체 흐름이 필요할 때 (`--session`).

## Workflow

1. **질의어 뽑기** — `$ARGUMENTS`는 대개 자연어다("아 분명히 언젠가 프롬프트 로깅 훅 작업 했었는데"). 여기서 **변별력 있는 명사·식별자만** 남긴다.
   - 살릴 것: 기능명, 파일명, 함수명, 에러 메시지 조각, 티켓 번호(BBJ-3127), 라이브러리명, 명령어
   - 버릴 것: "분명히", "언젠가", "작업", "했었는데" 같은 추임새 (스크립트도 자동으로 걸러내지만 먼저 정리하는 쪽이 정확하다)
   - 프로젝트·시기를 언급했으면 `--project`, `--since`로 옮긴다
   - 여러 해석이 가능하면 **한 번에 하나씩 여러 번** 검색한다. 되묻지 말고 먼저 찾아본다
   - 인자가 비었으면 `--recent 15`로 최근 작업을 보여주고, 무엇을 찾는지 한 줄로 묻는다

2. **검색 — 좁게 시작해 넓힌다**
   ```bash
   node ~/.claude/skills/log/search.mjs "핵심어1 핵심어2" --limit 8
   ```
   결과가 부실하면 순서대로 완화한다.
   1. 토큰 줄이기 (가장 변별력 높은 하나만)
   2. `--any` (OR 매칭)
   3. 표현 바꾸기 — 한국어/영어 양쪽 (`로깅` ↔ `logging`, `분할` ↔ `split`), 축약형, 파일명만, 에러 문구 일부만
   4. `--files <파일명>` 으로 파일 축에서 접근
   5. `--max-files 200`으로 파싱 범위 확대
   6. `--project` 필터를 풀어본다 (기억하는 프로젝트가 틀렸을 수 있다)
   - **한 번 돌리고 없다고 답하지 마라.** 최소 2~3가지 각도로 시도한 뒤에 판정한다.

3. **유력 후보 파고들기** — 상위 1~3건의 실제 내용을 확인한다. 검색 결과의 한 줄 요약만 믿고 보고하지 않는다.
   - 구조화 로그에 있으면 `--turn <prompt_id>` — 프롬프트 전문, 최종 결론, 변경 파일 ±줄수, 도구 순서까지 나온다
   - 트랜스크립트만 있으면 `--session <id>` (필요하면 `--full`)
   - 그때 바꾼 파일이 **지금도 그 상태인지** 확인이 필요하면 해당 파일을 직접 `Read`한다. 코드가 그 뒤에 또 바뀌었을 수 있다
   - 이미지가 걸려 있으면 `Read`로 실제 이미지를 본다 (`~/.claude/logs/media/...`)

4. **지금 세션에 쓸 수 있게 정리해서 보고** — 이게 이 스킬의 본체다. 아래 순서로 쓴다.
   1. **찾은 것** — 언제 · 어느 프로젝트 · 어느 브랜치에서 한 작업인지 한두 문장
   2. **그때 무엇을 했나** — 문제 → 원인 → 해결. 결론 위주로. 시도만 하고 버린 방법도 중요하면 적는다
   3. **지금 쓸 수 있는 것** — 파일 경로(절대경로), 함수/설정 이름, 명령어, 커밋 메시지, 수치. 그대로 복사해 쓸 수 있는 형태로
   4. **주의할 점** — 그때 겪은 함정, 되돌린 결정, 아직 검증 안 된 것
   5. **더 볼 곳** — 이어서 확인할 명령을 그대로 제시
      - 전체 흐름: `node ~/.claude/skills/log/search.mjs --session <id> --full`
      - 그 세션 이어받기: `cd <그때 cwd> && claude --resume <session-id>`
      - 작업 로그: `~/.claude/logs/worklog/YYYY-MM-DD.md`
   - 찾은 내용이 **현재 작업과 어긋나면 그 차이를 짚는다** — 파일이 옮겨졌거나, 그때 결론이 이후에 뒤집혔을 수 있다.

5. **못 찾았으면 못 찾았다고 한다** — 지어내지 않는다. 대신 이렇게 보고한다.
   - 어떤 키워드로 몇 가지 각도에서 찾았는지
   - 로그가 닿는 범위 (구조화 로그 시작일, 트랜스크립트 최고(最古) 세션 날짜 — `--sessions --limit 1000 | tail`로 확인 가능)
   - 트랜스크립트 7일 보관 정책상 그 시기 기록이 이미 삭제됐을 가능성
   - 사용자가 기억하는 다른 단서(프로젝트·시기·파일명·같이 있던 사람/티켓)를 하나만 물어본다

## Output / Deliverables

- 한국어 보고서. 위 4단계의 5개 항목(찾은 것 / 그때 무엇을 했나 / 지금 쓸 수 있는 것 / 주의할 점 / 더 볼 곳) 순서.
- 파일 경로는 클릭 가능하게 `path:line` 형식으로 쓴다.
- 인용은 실제 로그 원문 그대로. 요약할 때는 요약임을 밝힌다.
- 이모지 금지. 마지막에 요청 테이블을 붙인다.

**데이터 소스** (검색 스크립트가 이 소스들을 한꺼번에 뒤진다):

| 소스 | 경로 | 담긴 것 | 기간 |
|---|---|---|---|
| 구조화 로그 | `~/.claude/logs/prompts.jsonl`, `turns.jsonl` | 프롬프트 원문, 최종 응답, 변경 파일(±줄수), 도구 호출, 토큰, 진단, 첨부 | 훅 도입 이후 |
| 세션 트랜스크립트 | `~/.claude/projects`, `~/.claude-team/projects`, `~/.claude-share/projects` | 대화 전문(어시스턴트 응답·도구 입력 포함), 세션 제목, git 브랜치 | 더 과거까지. 단 `cleanupPeriodDays`(기본 7일)로 삭제됨 |
| 묶은 트랜스크립트 | `~/.claude-backups/transcripts/<YYYY-MM>/<프로젝트>/<세션>.jsonl.zst` | 수정 14일 지난 세션 트랜스크립트. `archive-transcripts.sh`가 주 1회 옮김. 계정 이름 `archive`(`--account archive`) | 2026-11-14 이후 전체 |
| 사람용 작업 로그 | `~/.claude/logs/worklog/YYYY-MM-DD.md` | 위 턴의 읽기용 판본 | 훅 도입 이후 |
| 이미지 | `~/.claude/logs/media/YYYY-MM-DD/` | 프롬프트에 붙였던 원본 이미지 | 훅 도입 이후 |

**검색 도구 옵션**
```bash
node ~/.claude/skills/log/search.mjs <질의어...> [옵션]
```

| 모드 | 용도 |
|---|---|
| `<질의어>` | 로그 + 트랜스크립트 통합 검색 (기본) |
| `--files <패턴>` | "이 파일 언제 왜 건드렸나" |
| `--session <id>` | 그 세션 전체 흐름 (프롬프트 + 결론 + 변경 파일) |
| `--session <id> --full` | 그 세션 전문 덤프 |
| `--turn <prompt_id>` | 한 턴의 전문 + 변경 파일 + 도구 목록 + 토큰 |
| `--recent [n]` | 최근 작업 타임라인 |
| `--sessions` | 세션 목록 (제목·기간·프로젝트) |
| `--images [질의어]` | 이미지 붙였던 턴 |

- 필터: `--project <부분일치>` `--account <default|team|member>` `--since <7d|YYYY-MM-DD>` `--until` `--branch` `--model`
- 동작: `--limit <n>` `--any`(OR 강제) `--max-files <n>`(트랜스크립트 파싱 상한, 기본 120) `--all-turns`(세션당 2건 제한 해제) `--json`
- 전체 트랜스크립트(수백 MB)를 훑어도 1초 안쪽이다. 넉넉하게 여러 번 돌린다.

## Constraints & Error Handling

- **마크다운(worklog)은 절대 파싱하지 않는다** — 응답 텍스트에 임의의 `##`가 섞여 턴 수를 잘못 센다.
- **점수보다 프롬프트 매칭이 신뢰도가 높다.** 사용자가 직접 쓴 말이 남아 있는 턴이 가장 정확한 후보다.
- 같은 세션이 여러 건 잡히면 그 세션 전체를 `--session`으로 한 번에 읽는 편이 낫다.
- 계정(`default`/`team`/`member`)이 달라도 로그는 한곳에 모인다. 계정을 임의로 좁히지 마라.
- 결과가 20건 넘게 쏟아지면 키워드를 더하거나 `--project`/`--since`로 좁힌다. 상위 8건만 보고 판단하지 마라.
- 사용자가 "그 세션 다시 열래"라고 하면 `claude --resume`을 **직접 실행하지 말고** 명령만 제시한다 (현재 세션이 대체된다).
- 이 스킬의 허용 도구는 Bash, Read, Grep, Glob이다. 모델 자동 호출은 가능하고 사용자가 직접 부를 수 있다(`user-invocable: true`, `disable-model-invocation: false`).
