---
name: write-worklist
description: "Turns a large multi-step task into one executable worklist markdown that even a weak subagent can follow step by step with zero judgment calls. It measures the target repo first (revision, files, anchors, signatures, commands, hooks, git policy), then writes a v2 worklist: goals with mechanical checks, system context tables (components, call flow, environment, commands, conventions), design constants, cross-Phase interface contracts, and a DAG node table with write paths, locks, and a per-Phase model (haiku/sonnet/opus). Every line reference carries a grep-verified anchor, and the bundled lint script (wl.py) must report 0 errors before delivery. Saves to <cwd>/docs/worklists/ or, when <cwd>/docs is absent, <cwd>/.claude/worklists/. Use when the user says \"작업지시서 만들어줘\", \"이거 단계별로 쪼개줘\", \"체크리스트로 정리해줘\", \"worklist 작성\", \"이 작업 에이전트 시킬 계획서\". Execution, verification, push, and deploy are done by /orchestrate."
model: opus
argument-hint: "[작업 설명 | 기존 계획 문서 경로 | 대상 리포 경로]"
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent, AskUserQuestion
effort: high
user-invocable: true
disable-model-invocation: false
---

# 작업지시서 작성

실행 에이전트가 판단 없이 위에서 아래로 따라 하기만 하면 끝나는 체크리스트 md 1개를 만듭니다. 지시서가 상세할수록 실행 노드를 싼 모델로 돌릴 수 있으므로, 상세함이 곧 비용 절감입니다.

| 경로 | 용도 |
|---|---|
| `~/.claude/skills/write/modes/write-worklist/references/template.md` | v2 골격. 작성 전에 Read 로 읽고 그대로 복사해 채움 |
| `~/.claude/skills/write/modes/write-worklist/scripts/wl.py` | 파서와 린트. `/orchestrate` 도 이 파서를 씀 |
| `~/.claude/skills/orchestrate/references/agent-protocol.md` | 실행 에이전트가 받는 규약. 항목이 이 규약과 어긋나지 않게 씀 |

## 산출물

파일 하나입니다. 위치는 **이 스킬을 실행한 cwd** 기준으로 고정합니다.

| 조건 | 경로 |
|---|---|
| `<cwd>/docs` 디렉터리가 있음 | `<cwd>/docs/worklists/<YYYY-MM-DD>-<슬러그>-worklist.md` |
| 없음 | `<cwd>/.claude/worklists/<YYYY-MM-DD>-<슬러그>-worklist.md` |

```bash
d="$PWD/docs"; [ -d "$d" ] && out="$d/worklists" || out="$PWD/.claude/worklists"; mkdir -p "$out"; echo "$out"
```

- 슬러그는 영문 소문자와 `-` 로 3~5 단어입니다(`image-compress-upload`).
- worklog·HANDOFF·요약·보고서·부록을 함께 만들지 않습니다.
- 사용자가 분할을 요구하면("high 는 따로") 파일을 나누고, 각 파일은 혼자 실행 가능해야 합니다. 서로의 선후는 `## 설계 상수` 의 `선행 지시서` 행에 적습니다.

## 입력

| 인자 | 의미 |
|---|---|
| 없음 | 대화 맥락에서 범위를 추론. 불명확하면 `AskUserQuestion` 1회 |
| 작업 설명 | 자연어. 이것을 Phase 로 쪼갬 |
| 기존 계획 문서 경로 | 읽어서 v2 형식으로 변환. 원본은 수정하지 않음 |
| 대상 리포 경로 | 실측 대상. 생략 시 cwd. 산출물 위치는 인자와 무관하게 cwd 기준 |

## 정본

- 형식 규칙은 이 파일과 `references/template.md` 가 정본입니다.
- 리포의 사실(경로·행·시그니처·명령·기준선)은 실측이 정본입니다. 사용자 진술, 기존 문서, 팬아웃 에이전트의 요약은 참고입니다. 불일치하면 실측을 씁니다.
- 지시서의 모든 리터럴은 `git grep -n`·`git show` 출력에서 **복사**합니다. 기억으로 다시 타이핑하지 않습니다.

## 절차

10단계입니다. 건너뛰지 않습니다.

### 1. 범위 확정

사용자 요청을 `## 목표와 완료 조건` 의 행으로 바꿀 수 있을 때까지 좁힙니다. 한 행은 관측 가능한 상태 하나와 그것을 판정하는 명령 하나입니다. 판정 명령을 쓸 수 없는 목표는 모호한 것이므로 `AskUserQuestion` 으로 1회 묻습니다.

### 2. 규칙 수집

아래를 읽고 `### 규약과 제약` 표와 `## 설계 상수` 의 `작업 브랜치`·`커밋`·`푸시`·`배포` 행을 정합니다.

1. `~/.claude/CLAUDE.md` 의 `## Git` 절
2. 대상 리포의 `CLAUDE.md`, `.claude/CLAUDE.md`, `AGENTS.md`
3. `~/.claude/settings.json` 과 리포 `.claude/settings.json` 의 `hooks`. `PreToolUse` 훅이 막는 명령(`git checkout`, 직접 `git commit` 등)은 항목에 쓰지 않습니다
4. `mechanical.toml`, `package.json` scripts, `Makefile`, cargo 타깃
5. `git log --oneline -20` 으로 커밋 메시지 형식

Git 정책은 이 표로 결정합니다. 리포 규칙이 전역 규칙보다 우선합니다.

| 조건 | 작업 브랜치 | 커밋 | 푸시 | 배포 |
|---|---|---|---|---|
| 리포 규칙이 커밋 경로나 브랜치를 정함(`/commit` 전용, `main` 직접 변경 금지 등) | 리포 규칙 | 리포 규칙. `/commit` 이면 `커밋` 행에 `/commit` 을 적어 `orch.py` 가 직접 커밋하지 않게 함 | 리포 규칙, 없으면 `안 함` | 리포 규칙, 없으면 `없음` |
| 그 밖 | `main` | `git commit` 직접, Phase 당 1커밋, 기존 메시지 형식 | `git push origin main` 최종 게이트 뒤 1회 | `package.json` 에 `app:local` 이 있고 앱 코드(`electron/` `src/` `native/` `scripts/`)를 바꾸면 `npm run app:local`, 문서만 바꾸면 `없음` |

### 3. revision 고정

실측은 작업이 시작될 revision 에서 합니다. 다른 브랜치에서 잰 값은 지시서 전체를 무효로 만듭니다.

```bash
git fetch --prune origin
git branch --show-current; git rev-parse HEAD
git rev-parse origin/<작업 브랜치>
git rev-list --left-right --count origin/<작업 브랜치>...HEAD
```

- `rev-list --left-right --count A...B` 의 왼쪽은 A 에만 있는 커밋 수입니다. 좌우를 뒤집어 읽지 않습니다.
- 분기 기준은 작업 브랜치의 최신 revision 입니다. 로컬이 앞서 있으면(오른쪽 > 0, 왼쪽 0) HEAD, 원격이 앞서 있으면 `origin/<작업 브랜치>` 입니다.
- 현재 체크아웃이 분기 기준과 다르면 사용자의 체크아웃을 바꾸지 않습니다. `git show <rev>:<경로>`, `git grep -n <패턴> <rev> -- <경로>`, `git ls-tree -r --name-only <rev>` 로 재거나, 스크래치패드에 `git worktree add <스크래치패드>/wt <rev>` 를 만들어 잽니다.
- `## 설계 상수` 의 `실측 기준` 과 `분기 기준` 에 브랜치명과 40자 해시를 적습니다. 이 절차를 따르면 둘은 같습니다.

### 4. 시스템 맥락 실측

`## 시스템 맥락` 의 다섯 표를 채웁니다. 실행 에이전트는 이 표만 보고 시스템을 이해해야 합니다.

| 표 | 채우는 법 |
|---|---|
| `### 구성요소` | 최상위 디렉터리마다 언어·런타임·역할·진입점. 진입점은 `경로:행` + 앵커 |
| `### 호출 흐름` | 이번 작업이 지나는 경계(IPC 채널, HTTP 엔드포인트, stdin JSON 줄, import, 이벤트). 채널 이름과 메시지 스키마 리터럴, 근거 `경로:행` + 앵커 |
| `### 실행 환경` | `sw_vers -productVersion`, `node -v`, `pnpm -v` 등 실제 출력. 외부 CLI 는 이름·버전·문법 확인 명령. 필요한 서비스·포트·권한·디스플레이 구성. 환경 파일은 경로만 적고 값은 적지 않음 |
| `### 명령` | typecheck·test 전체·test 한 파일·lint·build 의 정확한 명령, 6단계 사전 실행에서 잰 소요, 성공 판정 리터럴. 캐시를 끄는 변형이 있으면 그 행을 따로 둠 |
| `### 규약과 제약` | 주석 규칙, 커밋 형식, 따라 할 기존 예시 파일, 차단 훅, 사용자 환경 보호 규칙(앱 재시작 금지, 미디어 재생 금지, 장기 서비스 금지) |

범위가 넓으면 구성요소마다 `Agent` 하나로 팬아웃합니다. `subagent_type: Explore`, `model: sonnet`, 단순 목록·개수 조사는 `model: haiku` 입니다. 반환 형식을 표 행으로 지정하고 결론만 받습니다. 팬아웃 결과는 9단계 린트가 앵커·경로·식별자를 다시 대조하므로, 틀린 값은 그때 잡힙니다.

### 5. 대상 실측

| 대상 | 명령 | 지시서에 넣는 형태 |
|---|---|---|
| 파일 목록 | `git ls-tree -r --name-only <rev> -- <디렉터리>` | 실제 경로. "약 20개" 같은 추정 금지 |
| 편집 위치 | `git grep -n -F '<리터럴>' <rev> -- <경로>` | `` `경로:행` 앵커 `리터럴` `` |
| 시그니처·키·스키마 | 같은 grep 출력 | 출력 줄에서 복사한 리터럴 |
| 역참조 | `git grep -l -F '<파일 stem>' <rev>` | 그 파일을 읽는 테스트·레지스트리·동기화 문서·`include_str!`·스냅샷을 쓰기 경로에 넣거나 검증 항목으로 둠 |
| Phase 간 산출물 | 설계에서 도출 | `## 인터페이스 계약` 행 |
| 기존 예시 | `git grep -l` 로 같은 패턴 2개 이상 | `예시 <경로>` |

역참조를 빠뜨리면 이런 일이 생깁니다. 같은 파일을 `include_str!` 로 읽는 테스트가 깨지고, 스크립트 레지스트리(`RUNTIME_ASSETS`) 등록이 누락되고, 훅 정책 문서 동기화 검사가 실패합니다. 모두 과거 지시서에서 실제로 일어난 결함입니다.

### 6. 명령 사전 실행

`### 명령` 표의 명령과 각 Phase 게이트 명령을 작성 시점에 한 번씩 실행합니다. 로그는 스크래치패드에 둡니다.

```bash
<명령> > "<스크래치패드>/pre/<이름>.log" 2>&1; echo "exit=$?"; tail -n 5 "<스크래치패드>/pre/<이름>.log"
```

- 명령이 존재하고 문법이 맞고 판정 리터럴이 실제로 출력되는지 확인합니다. 값은 `기준선 참고값` 으로만 적고 판정에 쓰지 않습니다. 실행 시점 기준선은 Phase 0 이 다시 잽니다.
- 아직 없는 상태가 필요한 게이트(새 파일 테스트)는 같은 형태의 기존 명령으로 문법만 확인합니다.
- 외부 CLI(`cliclick`, `osascript`, `screencapture`, `jq`)는 `--help` 나 `man` 출력으로 서브커맨드 문법을 확인합니다. 기억으로 쓰지 않습니다. 과거 GUI 지시서에서 `kd:esc`·`t:space`·`w:+5` 문법 오류로 Phase 여러 개가 통째로 무효가 됐습니다.
- JSON 을 내는 명령은 실제 출력으로 키 이름·표기·중첩을 확인합니다(`bundleId` 대 `bundleID`, `leftHalf` 대 `left-half`).

### 7. Phase 분할과 DAG

`## Phase 분할 규칙` 을 따라 노드 표를 만듭니다. 노드마다 `모델` 과 `잠금` 을 정합니다.

### 8. 항목 작성

`references/template.md` 를 복사해 채웁니다. `## 항목 작성 규칙` 을 전부 지킵니다.

### 9. 린트

```bash
python3 ~/.claude/skills/write/modes/write-worklist/scripts/wl.py lint <지시서 경로>
```

오류가 0 이 될 때까지 고쳐서 다시 돌립니다. 경고는 하나씩 보고 의도한 것이면 둡니다. 린트가 보는 것은 `## 린트 기준` 입니다.

### 10. 커밋

`## 설계 상수` 의 `커밋` 행이 `git commit` 직접이고 지시서 경로가 `git check-ignore` 로 무시되지 않으면, 지시서 파일 하나만 커밋하고 `푸시` 행 정책대로 푸시합니다. 문서만 바뀐 것이므로 배포하지 않습니다.

```bash
git add -- <지시서 경로> && git commit -m "docs(worklist): <작업명> 작업지시서를 작성한다"
```

무시 경로(`.claude/` 가 `.gitignore` 에 있는 리포)면 커밋하지 않고 `지시서 추적` 행을 `ignored` 로 둡니다. `/commit` 전용 리포면 그 스킬로 커밋합니다.

## 문서 골격

순서와 제목은 고정입니다. `references/template.md` 에 표 머리행까지 들어 있습니다.

| 절 | 역할 | 누가 읽나 |
|---|---|---|
| `## 목표와 완료 조건` | 사용자 요청을 판정 명령으로 바꾼 표. `orch.py` 가 게이트 통과 직후와 종료 때 직접 실행 | 메인·`orch.py` |
| `## 실행 규칙` | 에이전트 공통 제약 | 모든 에이전트 |
| `## 오케스트레이션` | mermaid DAG, 노드 표, 공유 파일 | `orch.py` |
| `## 시스템 맥락` | 구성요소·호출 흐름·실행 환경·명령·규약과 제약 | 모든 에이전트 |
| `## 설계 상수` | 모든 항목이 참조하는 값 | 모든 에이전트 |
| `## 인터페이스 계약` | Phase 간 산출물 | 생산·소비 노드 |
| `## Phase 0. 전제와 기준선` | 전제 재확인과 기준선 | P0 |
| `## Phase N. <영역>` | 구현 | 담당 노드 |
| `## Phase 마지막. 최종 게이트` | 전체 명령 재실행 | 마지막 노드 |
| `## 추가 항목` | 실행 중 생긴 실행 대상. 헤더만 둠 | `orch.py` |
| `## 참고` | `### 지시서 결함` `### 실측 기록` `### 개입 기록` 헤더만 둠 | `orch.py` |

에이전트는 지시서 원본을 읽지 않습니다. `orch.py brief` 가 `## 실행 규칙`·`## 시스템 맥락`·`## 설계 상수`·관련 계약 행·기준선·담당 Phase 절을 잘라 브리프 파일 하나로 줍니다. 그러니 **담당 Phase 절과 위 공통 절만 읽어도 실행이 끝나야** 합니다. 다른 Phase 절을 봐야 알 수 있는 사실은 공통 절이나 계약 표로 올립니다.

## 절별 작성 규칙

### `## 목표와 완료 조건`

| 열 | 규칙 |
|---|---|
| `id` | `` `G1` `` 부터 |
| `완료 조건` | 사용자 요청에서 나온 관측 가능한 상태 한 줄 |
| `판정 명령` | `` `<명령>` → `<마지막 5줄 안에 나올 리터럴>` ``. 명령은 저장소 루트에서 `셸 변수` 를 export 한 bash 로 실행되고, 종료코드 0 과 리터럴 포함이 통과 조건 |
| `담당` | 이 조건을 만족시키는 노드 id |

개수 판정은 `| wc -l` 로 끝내 마지막 줄을 숫자로 만듭니다. `git grep` 은 일치가 없으면 종료코드 1 이므로 단독으로 쓰지 않습니다.

### `## 오케스트레이션` 노드 표

```markdown
| id | Phase | 선행 | 쓰기 경로 | 잠금 | 모델 |
```

| 열 | 규칙 |
|---|---|
| `id` | `P` + Phase 번호(`Phase 1b` 는 `P1b`) |
| `Phase` | `## ` 를 뗀 헤더 원문. 한 글자도 다르면 `orch.py` 가 절을 못 찾음 |
| `선행` | 백틱 id 를 쉼표로, 없으면 `없음`. 이 열이 DAG 의 정본이고 mermaid 는 그림 |
| `쓰기 경로` | 그 노드가 **쓰는** 경로만 백틱 글롭으로. 읽기 전용 경로는 넣지 않음. 없으면 `없음`. 이 열이 커밋 범위가 됨 |
| `잠금` | 파일이 아닌 공유 자원. 선후 없는 두 노드의 잠금이 겹치면 직렬로 실행됨. 없으면 `없음` |
| `모델` | 아래 표 |

잠금 이름:

| 잠금 | 쓰는 때 |
|---|---|
| `` `gui` `` | 화면 캡처·입력 주입·앞 창 전환이 있는 노드 |
| `` `app:<이름>` `` | 실행 중인 앱을 재시작·재설치하는 노드 |
| `` `build:<단위>` `` | 게이트가 빌드 단위 전체 명령(`cargo test`, `pnpm typecheck`)이라 다른 노드의 미완성 편집에 깨지는 노드 |
| `` `db:<이름>` `` `` `port:<번호>` `` | 로컬 DB·포트를 점유하는 노드 |

선후 없는 두 노드가 같은 전체 스위트 게이트를 쓰면 린트 오류입니다. 둘 다 같은 `build:<단위>` 잠금을 주거나, Phase 게이트를 자기 파일 범위 명령(`node --test <파일>`, `cargo test -p <크레이트> --test <이름>`)으로 좁히고 전체 스위트는 최종 게이트로 보냅니다.

모델 선택:

| 모델 | 고르는 조건 |
|---|---|
| `haiku` | 리포 파일을 쓰지 않는 노드(Phase 0, 최종 게이트), 또는 모든 변경이 앵커와 변경 후 리터럴로 주어진 문서·설정 교체 |
| `sonnet` | 기본값. 앵커·시그니처·리터럴이 다 적혀 판단이 남지 않는 구현 |
| `opus` | 원인 미상 디버깅, 동시성·보안·데이터 마이그레이션, 세 개 이상 프로세스·언어 경계를 잇는 배선, 실측으로 못 박지 못한 설계 판단이 남는 노드 |

`opus` 를 고를 때는 그 노드의 어떤 판단이 남는지 `## 참고` 가 아니라 해당 Phase 첫 부모 줄에 적습니다. 판단이 남는다는 것은 지시서가 덜 상세하다는 신호이므로, 먼저 실측으로 판단을 없앨 수 있는지 봅니다.

### `## 설계 상수` 필수 행

| 행 | 값 |
|---|---|
| `실측 기준` | `` `<브랜치>` `<40자 해시>` `` |
| `분기 기준` | `` `<브랜치>` `<40자 해시>` `` |
| `작업 브랜치` | 2단계 정책 표 |
| `커밋` | 방식과 메시지 형식. `/commit` 이면 그 문자열을 포함 |
| `푸시` | 첫 백틱이 실행 명령. 안 하면 `안 함` |
| `배포` | 첫 백틱이 실행 명령. 없으면 `없음` |
| `배포 확인` | 설치본이 새 빌드를 반영했는지 판정하는 명령들. 없으면 `없음` |
| `증거 디렉터리` | `` `~/.cache/worklist/<슬러그>` ``. 로그·보고·브리프가 여기 쌓임 |
| `셸 변수` | `` `export E=<증거 디렉터리 절대경로> <별칭>=<절대경로>` ``. 에이전트가 모든 Bash 호출 앞에 붙임 |
| `지시서 추적` | `tracked` 또는 `ignored` |
| `기준선 참고값` | 6단계 값. 판정에 쓰지 않는다고 명시 |
| `범위 밖` | 이번에 하지 않는 것 |

셸 변수는 에이전트의 Bash 호출마다 새로 export 됩니다. 항목의 명령에 `셸 변수` 에 없는 `$변수` 를 쓰지 않습니다.

### `## 인터페이스 계약`

한 Phase 가 만들고 다른 Phase 가 쓰는 함수 시그니처·설정 키·JSON 스키마·IPC 채널·CLI 서브커맨드를 한 행씩 적습니다. 린트는 `생산` 노드가 모든 `소비` 노드의 조상인지, 생산 Phase 절이 그 식별자를 실제로 만드는지 검사합니다. "Phase 8 이 부르라는 `lastSeenLine` 을 Phase 2 가 만들지 않음" 같은 결함을 막습니다.

### `## Phase 0. 전제와 기준선`

template 의 두 부모를 그대로 씁니다. 브랜치 전환·`git stash`·커밋 수 확인을 넣지 않습니다. 기준선은 **실행 시점에 다시 재서** `실측 | 기준선 | <용도> | exit=<n> | <증거 줄>` 로 보고하게 하고, 뒤 Phase 는 "기준선 대비" 로만 판정합니다. 작성 시점 절대 건수를 Phase 0 게이트에 넣으면 그 사이 커밋 하나로 게이트가 깨집니다.

### 최종 게이트

마지막 Phase 는 쓰기 경로 `없음`, 모델 `haiku` 입니다. `### 명령` 표의 전체 명령을 다시 돌리고 기준선과 비교합니다. `## 목표와 완료 조건` 재판정과 푸시·배포·결과 기록은 `/orchestrate` 의 `finish` 가 하므로 항목으로 넣지 않습니다.

## 항목 작성 규칙

308항목 지시서 실행과 지시서 13건의 `### 지시서 결함` 159건에서 뽑은 규칙입니다.

| 규칙 | 내용 |
|---|---|
| SOP 2단 | 부모 `- [ ] ` 한 줄은 결과 상태, 2칸 들여쓴 하위 `  - [ ] ` 2개 이상은 그것을 만드는 순서. 3단 금지 |
| 부모는 롤업 | 하위가 전부 `[x]` 일 때만 부모가 `[x]`. 진행률 분모는 하위 수. Phase 게이트는 마지막 부모의 마지막 하위 |
| 하위 = 동작 하나 | 라벨 없이 동작 문장. 마지막 하위가 그 부모의 검증 |
| 첫 토큰이 대상 | 부모·하위 모두 첫 토큰이 백틱 경로나 명령 |
| 백틱 전면 | 경로·식별자·명령·정규식·리터럴 전부 |
| 100자 하한 | 상한 없음. 시그니처·리터럴·표 행을 한 줄에 넣고 쪼개지 않음 |
| 앵커 | 기존 코드 위치는 `` `경로:행` 앵커 `grep 출력에서 복사한 리터럴` `` 을 같은 줄에. 린트가 그 리터럴이 그 행 범위에 있는지 대조함 |
| 변경 전·후 | 기존 코드 수정은 "앵커 `A` 를 `B` 로 바꿉니다" 또는 "앵커 `A` 바로 아래에 `B` 를 넣습니다". 에이전트가 `Edit` 의 `old_string`·`new_string` 으로 그대로 옮길 수 있게 |
| 신규 표기 | 새 파일·함수·키는 처음 나올 때 `` 신규 `…` ``(`` 신규 파일 `…` ``, `` 신규 함수 `…` ``). 린트는 신규 표기 없는 경로·식별자가 분기 기준에 없으면 오류로 봄 |
| 예시 | 새 파일은 `` 예시 `<기존 파일>` `` 로 따라 할 구조를 지정하거나 전문을 임베드 |
| 명령 형태 | `` `<명령> > "$E/logs/<id>/<좌표>.log" 2>&1; echo "exit=$?"; tail -n 5 "$E/logs/<id>/<좌표>.log"` ``. `\| tail; echo $?` 는 tail 의 종료코드를 읽으므로 금지 |
| 판정 리터럴 | "`exit=0` 과 `ℹ fail 0` 을 봅니다" 처럼 기대 출력 리터럴을 적음. "통과 확인" 금지 |
| JSON 판정 | `python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["ok"] is True'` 로 파싱. `grep '{"ok":true'` 는 키 순서에 깨짐 |
| grep 게이트 | `git grep --untracked -n -w -e '<패턴>' -- <경로> ':(exclude)<지시서 상대경로>' \| wc -l` 로 `0`. 부분일치(`npm run` 이 `pnpm run` 에 걸림)는 `-w` 나 경계 패턴으로 막고, 같은 지시서가 쓰게 하는 주석·부정문이 그 패턴에 걸리지 않는지 확인 |
| `git status` 판정 | `git status --porcelain -- . ':(exclude)<지시서 상대경로>'`. 지시서 자신과 다른 세션 변경 때문에 전역 0건은 성립하지 않음 |
| 커밋 항목 없음 | `git add`·`git commit`·`/commit` 을 항목에 넣지 않음. 메인이 게이트 직후 쓰기 경로만 커밋함 |
| 금지 git | `git stash`(미추적 지시서까지 치움), `git clean`, `git reset --hard`, `git checkout`, `git rebase`, 강제 푸시 |
| 개수 금지 | `여섯 개 문자열` 뒤에 7개를 나열하는 오기가 반복됨. 열거만 남기고 수를 적지 않음 |
| 판단 위임 금지 | `적절히`, `필요 시`, `필요하면`, `알맞게`, `가능하면`, `상황에 따라`, `추후` 0개 |
| 부정도 항목 | `수정하지 않음`, `변경 없음 확인` |
| 상태 전이 순서 | 앱 종료 → 설정 주입 → 앱 기동처럼 상태를 바꾸는 하위는 앞뒤 상태를 명시. "주입 후 재시작" 순서가 뒤집혀 값이 사라진 사례가 있음 |
| 사용자 환경 | 사용자 세션 앱 재시작, 미디어 재생, 알림 발생은 `### 규약과 제약` 을 따르고 대체 수단을 항목에 적음 |
| 주석 리터럴 | 코드에 넣을 주석은 `~/.claude/hooks/comment-style.mjs` 규칙(한 줄 80자, 명사형 종결, 괄호·마침표·middot·물음표·`->` 금지)을 지킴. 린트가 훅에 직접 넣어 봄 |
| 부모 첫 30자 고유 | 같은 Phase 안 부모의 첫 30자가 같으면 사람이 구분하지 못함. 파일명을 앞에 둠 |

## Phase 분할 규칙

1. 한 Phase 는 쓰기 경로가 겹치지 않는 한 영역입니다. 크기는 영역 경계(디렉터리·언어·소유 파일)로 정합니다.
2. 하위 30개 안팎을 권장합니다. 에이전트 컨텍스트가 길수록 매 도구 호출이 앞 대화를 다시 읽어 비용이 커지므로, 넘으면 같은 영역을 순차 Phase(`1`·`1b`)로 나눕니다.
3. 선후 없는 노드끼리 쓰기 경로 겹침 0, 잠금은 의도한 직렬화에만 씁니다. 겹치는 파일은 별도 Phase 로 빼거나 `공유 파일` 로 선언합니다.
4. 게이트를 공유하지 않습니다. 선후 없는 노드의 게이트 명령이 같으면 잠금을 주거나 범위를 좁힙니다.
5. 의존 역전 금지. 게이트가 뒤 Phase 산출물을 요구하면 통과할 수 없습니다. Phase 간 산출물은 전부 `## 인터페이스 계약` 에 올립니다.
6. 동시에 투입될 노드들은 크기를 맞춥니다.
7. Phase 0 은 전제와 기준선, 마지막 Phase 는 최종 게이트입니다.

## 린트 기준

`wl.py lint` 가 보는 것입니다. 오류 0 이 납품 조건입니다.

| 코드 | 오류 조건 |
|---|---|
| `구조` | v2 절·하위 절 누락 |
| `설계상수` | 필수 행 누락, 분기 기준 해시가 40자가 아니거나 해석되지 않음 |
| `목표` | 표 비어 있음, 판정 명령 없음, 담당이 노드 표에 없음 |
| `노드` | 노드 표 없음, 행 수와 Phase 헤더 수 불일치, 헤더 문자열 불일치, 미정의 선행, 순환, 모델 값 오류 |
| `병렬` | 선후 없는 노드의 쓰기 경로 겹침, 같은 게이트 명령을 잠금 없이 공유 |
| `항목` | 3단 중첩, 하위 1개 부모, 판단 위임 표현, 커밋 항목, 백틱 없는 항목, 첫 글자 백틱 85% 미만, 하위 본문 100자 미만 10% 초과 |
| `쓰기범위` | 첫 토큰 경로를 편집하는 항목이 자기 노드 쓰기 경로 밖 |
| `게이트` | 각 Phase 마지막 항목에 명령과 `exit=0`·`fail 0`·`0 failed`·`0건` 문구 없음 |
| `앵커` | `경로:행` 에 같은 줄 앵커 없음, 앵커가 파일에 없음, 앵커가 그 행 범위 밖 |
| `경로` | 분기 기준에 없는 경로에 `신규` 표기 없음 |
| `식별자` | camelCase·snake_case 식별자가 분기 기준에 없고 `신규` 표기·계약 행도 없음 |
| `명령` | `npm run`·`pnpm --filter` 스크립트 없음, 실행 파일 없음, `node <파일>` 대상 없음, `make` 타깃 없음 |
| `파이프` | 파이프 뒤 `$?` 판정 |
| `git` | 금지 git 명령, 지시서 제외 없는 `git status` 0건 판정 |
| `주석` | comment-style 훅이 거부하는 주석 리터럴 |
| `계약` | 생산 노드가 소비 노드의 조상이 아님, 생산 절이 산출물을 만들지 않음 |

경고는 `개수`(개수 표기), `역참조`(쓰기 경로 밖에서 쓰기 경로 파일을 참조), `grep`(경계 없는 개수 grep, JSON 문자열 매칭), `항목`(부모 첫 30자 중복), `git`(커밋 수 판정)입니다. 역참조 경고는 전부 열어 보고, 깨질 수 있는 파일이면 쓰기 경로나 검증 항목에 넣습니다.

## SOP 항목 예시

좋은 예:

```markdown
- [ ] `src/lib/report-label.ts` 에 실종 신고 요약 한 줄을 만드는 신규 함수 `lastSeenLine(report: LostReport): string` 이 있고 단위 테스트가 통과합니다
  - [ ] `src/lib/report-label.ts:12` 앵커 `export function sinceLabel(` 바로 위에 신규 함수 `lastSeenLine(report: LostReport): string` 를 넣고 본문은 `return \`${areaName(report.area)} · ${sinceLabel(report.lastSeenAt)}\`;` 로 씁니다
  - [ ] `src/lib/report-label.test.ts:1` 앵커 `import { sinceLabel } from "./report-label";` 를 `import { lastSeenLine, sinceLabel } from "./report-label";` 로 바꿉니다
  - [ ] `src/lib/report-label.test.ts` 맨 아래에 `test("lastSeenLine 은 지역과 경과를 잇는다", () => expect(lastSeenLine(fixtureReport)).toBe("마포구 · 3시간 전"));` 를 추가합니다
  - [ ] `pnpm vitest run src/lib/report-label.test.ts > "$E/logs/P2/3.4.log" 2>&1; echo "exit=$?"; tail -n 5 "$E/logs/P2/3.4.log"` 를 실행해 `exit=0` 과 `Tests  1 passed` 를 봅니다
```

나쁜 예와 이유:

```markdown
- [ ] 라벨 함수 추가                                   ← 대상이 첫 토큰이 아님, 결과 상태가 아님
  - [ ] `report-label.ts` 에 적절히 함수를 추가합니다     ← 경로 불완전, 판단 위임, 시그니처 없음
  - [ ] `pnpm test | tail -3; echo $?` 로 통과 확인     ← tail 종료코드, 판정 리터럴 없음
```

## 금지

- 산문 설명·배경 서술·진행 요약·날짜를 항목에 섞지 않습니다. 배경은 `## 시스템 맥락` 표로 올립니다.
- 부수 문서를 만들지 않습니다.
- 실측하지 않은 수치·경로·행·식별자를 쓰지 않습니다. 모르면 그 자리에 실측 명령을 하위로 넣습니다.
- 실행 대상이 아닌 사실을 체크박스로 쓰지 않습니다.
- 사용자의 체크아웃·브랜치를 작성 중에 바꾸지 않습니다.

## Response Contract

응답에 넣는 것은 넷뿐입니다.

1. 작성한 파일 절대경로
2. 린트 요약 한 블록: 오류 0 · 경고 N, 노드 수, 최대 병렬 폭, 모델 배분(`haiku 2 · sonnet 5 · opus 1`)
3. 남긴 경고와 남긴 이유(있을 때만)
4. 실행 명령 한 줄: `/orchestrate <파일 경로> --slots <린트 권장값>`

지시서 내용을 응답에 다시 요약하지 않습니다. 마지막에 사용자 요청 표를 붙입니다.
