---
name: codex-claude-loop
description: "Runs a dual-AI engineering loop where Claude Code plans, implements, and fixes while Codex validates plans and reviews every change until the work passes. Use when the user wants a second model reviewing Claude's plan and code, or a validate-implement-review-fix loop on a coding task."
version: "1.0.0"
license: MIT
---

# Codex-Claude Engineering Loop

Claude Code가 계획·구현·수정을 맡고, Codex가 계획 검증과 코드 리뷰를 맡는 2-AI 루프다. 검증이 통과할 때까지 반복한다.

## When to Use

- Claude의 계획을 Codex로 먼저 검증받고 구현하고 싶을 때.
- 구현 후 매 변경마다 다른 모델의 코드 리뷰를 받고 싶을 때.
- 버그·엣지케이스·보안 검토를 자동 루프로 돌려야 할 때.
- 단일 모델 결과물의 품질 보증 단계가 필요할 때.

## Workflow

1. **Phase 1 — Plan (Claude)**: 단계, 가정, 잠재 이슈를 포함한 상세 구현 계획을 작성한다.

2. **Phase 2 — Validate Plan (Codex)**
   1. `AskUserQuestion`으로 모델(`gpt-5` 또는 `gpt-5-codex`)과 reasoning effort(`low`/`medium`/`high`)을 확인한다.
   2. 계획을 Codex로 보낸다.
      ```bash
      echo "Review this plan for logic errors, edge cases, architecture flaws, security:
      [plan]" | codex exec -m <model> --config model_reasoning_effort="<effort>" --sandbox read-only
      ```

3. **Phase 3 — Feedback Loop**: 이슈가 있으면 요약 → 계획 수정 → 재검증 또는 진행 여부를 사용자에게 묻는다. 필요하면 Phase 2를 반복한다.

4. **Phase 4 — Implement (Claude)**: 검증된 계획을 Edit/Write/Read 도구로 실행한다. 단계를 나누고 오류 처리를 붙인다.

5. **Phase 5 — Cross-Review (Codex)**: 변경이 있을 때마다 Codex에 보내 버그 탐지, 성능, 모범 사례, 보안을 리뷰한다.
   - Critical 이슈: 즉시 수정.
   - 아키텍처 변경: 사용자와 상의.

6. **Phase 6 — Iterate**
   1. 수정을 적용하고, 유의미한 변경은 Codex에 다시 보낸다.
   2. `codex exec resume --last`로 세션을 이어간다 (원래 설정 전부 상속).
      ```bash
      echo "Review updated implementation" | codex exec resume --last
      ```
   ```
   Plan (Claude) -> Validate (Codex) -> Feedback ->
   Implement (Claude) -> Review (Codex) ->
   Fix (Claude) -> Re-validate (Codex) -> Repeat until done
   ```

## Output / Deliverables

- 검증된 구현 계획과 Codex 검증 의견.
- Claude가 적용한 코드 변경분.
- Codex 리뷰 결과와 수정 내역 (통과할 때까지의 반복 기록).
- 명령 참조:

  | Phase | Command | Purpose |
  |-------|---------|---------|
  | Validate | `echo "plan" \| codex exec --sandbox read-only` | Check logic |
  | Implement | Claude Edit/Write/Read tools | Code changes |
  | Review | `echo "review" \| codex exec --sandbox read-only` | Validate implementation |
  | Continue | `echo "next" \| codex exec resume --last` | Continue session |
  | Re-validate | `echo "verify" \| codex exec resume --last` | Re-check fixes |

## Constraints & Error Handling

- **Claude Code**: 아키텍처, 계획, 실행, 수정. **Codex**: 검증, 코드 리뷰, 품질 보증. 역할을 섞지 않는다.
- non-zero exit code에서 멈추고 요약한 뒤 `AskUserQuestion`으로 사용자에게 묻는다.
- 다음 경우에는 진행 전에 사용자 확인을 받는다: 중대한 아키텍처 변경, 다중 파일 변경, 브레이킹 체인지.
- Codex 경고는 심각도별로 평가한 뒤 진행한다. 경고를 전부 무시하거나 전부 차단하지 않는다.
- Codex 호출은 항상 `--sandbox read-only`로 실행한다.
