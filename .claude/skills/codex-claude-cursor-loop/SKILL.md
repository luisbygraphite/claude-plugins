---
name: codex-claude-cursor-loop
description: "Runs a three-AI engineering loop where Claude plans and gives the final review, Codex validates the plan and reviews the code, and Cursor implements, iterating until every check passes. Use when the user wants Codex and Cursor driving a Claude plan, a multi-agent implementation loop, or cross-model code review before merge."
version: "1.0.0"
license: MIT
---

# Codex-Claude-Cursor Engineering Loop

Claude(계획/최종검토) → Codex(검증) → Cursor(구현) → 반복의 3-way 순차 검증 루프다. 각 단계의 산출물이 다음 단계의 입력이 되고, 검증에서 이슈가 나오면 같은 세션으로 고친다.

## When to Use

- 구현 전에 계획을 다른 모델(Codex)로 검증받고 싶을 때.
- Cursor Agent에 구현을 맡기고 Claude가 최종 검토까지 하려 할 때.
- 여러 AI를 순차로 붙여 코드 품질을 올리는 워크플로우를 요청할 때.
- 계획 검증 → 구현 → 리뷰 → 수정 루프를 자동으로 돌려야 할 때.

## Workflow

1. **Phase 1 — Planning (Claude)**: 상세 계획을 작성한다. 구현 단계를 분리하고 가정과 잠재 이슈를 문서화한다.

2. **Phase 2 — Plan Validation (Codex)**: 사용자에게 모델(`gpt-5`/`gpt-5-codex`)과 reasoning effort(`low`/`medium`/`high`)을 확인한 뒤 계획을 보낸다.
   ```bash
   echo "Review this implementation plan and identify issues:
   [plan]
   Check for: logic errors, missing edge cases, architecture flaws, security concerns" | codex exec -m <model> --config model_reasoning_effort="<effort>" --sandbox read-only
   ```

3. **Phase 3 — Plan Refinement**: Codex가 이슈를 찾으면 사용자에게 요약 → 계획 수정 → 사용자 확인("재검증 or 구현 진행?") → 필요 시 Phase 2 반복.

4. **Phase 4 — Implementation (Cursor Agent)**: 사용자에게 새 세션/기존 세션 재개(`cursor-agent ls`)와 모델 선택을 확인한다.
   ```bash
   # 새 세션
   cursor-agent --model "<model>" -p --force "Implement this plan: [validated plan]"
   # 세션 재개
   cursor-agent --resume="<session-id>" -p --force "Continue: [plan]"
   ```
   - 세션 ID를 반드시 저장한다. 이후 모든 Cursor 호출에 재사용한다.

5. **Phase 5 — Code Review (Codex)**
   ```bash
   echo "Review implementation for: bugs, performance, security, best practices, code quality
   Files: [list] Summary: [what Cursor did]" | codex exec --sandbox read-only
   ```

6. **Phase 6 — Final Review (Claude)**: Read 도구로 구현 코드를 확인하고, Codex 리뷰와 실제 구현을 분석한다. 원래 계획 대비 검증하고 추가 우려사항을 식별한다.

7. **Phase 7 — Iterative Fix Loop**: 이슈 발견 시
   1. Claude가 Codex + 자체 리뷰 기반 수정 계획을 작성
   2. Cursor에 **동일 세션**으로 수정 전달: `cursor-agent --resume="<id>" -p --force "Fix: [plan]"`
   3. Phase 5부터 반복 (모든 검증 통과까지)
   - 동일 Codex 모델, 동일 Cursor 세션을 유지한다.
   ```
   Plan(Claude) → Validate(Codex) → [이슈→수정→반복]
     → Implement(Cursor) → Review(Codex) → Final(Claude)
       → [이슈→Fix Plan(Claude)→Cursor→Phase 5 반복]
         → All passed → Done
   ```

## Output / Deliverables

- 검증된 구현 계획 (Codex 검증 의견 반영).
- Cursor가 구현한 코드 변경분 + 사용한 세션 ID.
- Codex 코드 리뷰 결과와 Claude 최종 검토 요약.
- 단계별 명령 참조:

  | Phase | Who | Command |
  |-------|-----|---------|
  | Plan | Claude | 분석 도구 활용 |
  | Validate | Codex | `echo "plan" \| codex exec -m <model> --config ... --sandbox read-only` |
  | Implement | Cursor | `cursor-agent [--resume="<id>"] --model "<m>" -p --force "prompt"` |
  | Review | Codex | `echo "review" \| codex exec --sandbox read-only` |
  | Final | Claude | Read 도구로 코드 확인 |

## Constraints & Error Handling

- Codex는 항상 `--sandbox read-only`로 호출한다. 검증 단계에서 저장소를 변경하면 안 된다.
- Cursor 출력 오류를 모니터링한다. 실패한 호출은 같은 세션으로 재시도한다.
- 중대 아키텍처 변경, 다수 파일 영향, 브레이킹 체인지 전에는 `AskUserQuestion`으로 사용자 확인을 받는다.
- Claude가 수정 계획을 작성한 뒤 Cursor에 전달한다. Cursor에 직접 판단을 맡기지 않는다.
