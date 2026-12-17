---
name: write
description: "Dispatches one of five writing modes — Markdown documents (README, ADR, plan, guide), a developer docs site artifact, AI-tone removal, a session handoff, or a step-by-step worklist for agents — and executes it end to end. Use when the user asks for a document, README, ADR, docs site, handoff, session wrap-up, worklist, or to break a large task into steps (\"문서 써줘\", \"문서 사이트\", \"핸드오프\", \"작업지시서 만들어줘\")."
version: "1.0.0"
license: MIT
---

# write

글쓰기 요청을 5개 모드 중 하나로 보내고, 그 모드 파일의 지시를 끝까지 따른다. 문서 골격과 HTML 템플릿의 원천은 `~/.claude/design-system`(저장소 `graphite-ds`)이다.

## When to Use

- "문서 써줘", "README", "ADR", "문서 사이트", "AI 티 빼줘", "핸드오프", "세션 정리하고 끝내자", "작업지시서 만들어줘", "단계별로 쪼개줘", "worklist 작성".

## Workflow

1. **모드 고르기** — 요청이나 인자에서 모드가 분명하면 바로 2단계로 간다. 분명하지 않으면 `AskUserQuestion`으로 묻는다.

   | 모드 | 폴더 | 언제 |
   |---|---|---|
   | 문서 작성 | `write-document` | 마크다운 문서, README, ADR, 플랜, 기록, 가이드를 쓰거나 고칠 때 |
   | 문서 사이트 | `write-docs-artifact` | 코드베이스나 주제를 설명하는 개발자 문서 사이트(HTML)를 만들 때 |
   | AI 티 제거 | `unslop` | 이미 있는 글에서 AI 티를 빼고 사람이 쓴 글처럼 다듬을 때 |
   | 핸드오프 | `write-handoff` | `HANDOFF.md`를 쓰고 세션을 끝낼 때 |
   | 작업지시서 | `write-worklist` | 큰 작업을 에이전트가 판단 없이 따라 할 worklist md로 쪼갤 때. 실행은 `/orchestrate` |

   - `AskUserQuestion` 질문 예시:
     - question: "어떤 글쓰기 작업을 할까요?"
     - header: "글쓰기"
     - options: 위 표의 모드 5개 중 4개(질문 옵션 상한). 요청과 가장 먼 모드는 빼고 "Other"로 받음. label은 모드 이름, description은 "언제" 열.

2. **모드 실행**
   1. `~/.claude/skills/write/modes/<폴더>/MODE.md`를 Read 한다.
   2. MODE.md의 지시를 그 스킬을 직접 호출한 것처럼 끝까지 따른다.
   3. MODE.md가 말하는 기준 폴더(base directory)는 `~/.claude/skills/write/modes/<폴더>`이다.

3. **규칙과 템플릿의 원천 적용** — 글 규칙, 문서 골격, HTML 템플릿은 `~/.claude/design-system`(저장소 `graphite-ds`)에 있다. 스킬 없이도 아래 명령과 전역 훅이 같은 규칙을 적용한다.

   | 할 일 | 명령 |
   |---|---|
   | 문서 골격 시작 | `ds new <readme\|adr\|plan\|guide\|…> <경로>` |
   | HTML 산출물 시작 | `ds new artifact\|report\|deck <경로>` |
   | 글과 시각 규칙 검사 | `ds lint <파일…>` |

## Output / Deliverables

- 선택한 모드의 산출물 1개:
  - `write-document` → 마크다운 문서 (README·ADR·플랜·가이드 등).
  - `write-docs-artifact` → `build.py`로 빌드되는 개발자 문서 사이트(HTML).
  - `unslop` → AI 티를 걷어낸 글.
  - `write-handoff` → `HANDOFF.md` (다음 세션이 이어받을 수 있는 상태).
  - `write-worklist` → 에이전트가 판단 없이 따라 할 worklist md (실행은 `/orchestrate`).
- 모드 파일(`MODE.md`)이 정한 파일명·경로·검사 기준을 따른다. `ds lint`로 글·시각 규칙을 검사한다.

## Constraints & Error Handling

- 모드가 분명하지 않은데 추측해서 쓰지 않는다. `AskUserQuestion` 한 번으로 정한다.
- MODE.md를 읽지 않고 모드 내용을 기억으로 재구성하지 않는다. 기준 폴더는 `~/.claude/skills/write/modes/<폴더>`.
- `~/.claude/design-system`이 없거나 `ds`가 없으면, 같은 규칙을 직접 적용하고 그 사실을 알린다.
- worklist를 만든 뒤 실행은 이 스킬이 아니라 `/orchestrate`가 한다.
