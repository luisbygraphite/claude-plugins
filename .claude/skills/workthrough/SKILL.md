---
name: workthrough
description: "Documents completed development work in a structured workthrough Markdown file covering overview, context, changes made, code examples, verification results, and next steps. Use when a development task (feature, bug fix, refactor, config or dependency change) is finished and the user wants a written record of what changed and how it was verified."
version: "1.0.0"
license: MIT
---

# Workthrough

개발 작업(기능, 버그 수정, 리팩토링, 설정 변경, 의존성 업데이트)이 끝난 뒤 구조화된 문서를 자동으로 남긴다. 무엇을 왜 했고, 무엇이 바뀌었고, 어떻게 검증했는지를 한 파일에 담는다.

## When to Use

- 개발 작업이 끝난 직후 작업 기록을 남겨야 할 때.
- 다음 세션/다른 사람이 이어받을 수 있게 변경 내용과 검증 결과를 정리할 때.
- 버그 수정·리팩토링·의존성 업데이트처럼 나중에 근거가 필요한 변경을 기록할 때.

## Workflow

1. **저장 위치 결정** — `workthrough/YYYY-MM-DD-brief-description.md` (디렉토리가 없으면 생성).
2. **문서 골격 작성** (아래 골격을 그대로 쓴다)
   ````markdown
   # [Clear Descriptive Title]

   ## Overview
   2-3 sentence summary of what was accomplished and why.

   ## Context
   - Problem/requirement being addressed
   - Relevant background

   ## Changes Made

   ### 1. [Major Change]
   - Specific modifications
   - File: `path/to/file.tsx`

   ### 2. [Additional Changes]
   - Dependencies: `package@version`
   - Config updates: `config-file.json`

   ## Code Examples
   ```typescript
   // src/path/to/file.tsx
   const example = () => { /* key changes */ }
   ```

   ## Verification Results
   ```bash
   > build output
   Exit code: 0
   ```

   ## Next Steps
   - Follow-up tasks
   - Known limitations
   ````
3. **Capture context** — 문제, 접근, 내린 결정을 적는다.
4. **Document all changes** — 파일 경로, 중요한 변경은 before/after, 의존성.
5. **Include verification** — build 출력, 테스트 결과, exit code.
6. **Next steps** — 후속 작업과 알려진 한계를 남긴다.

## Output / Deliverables

- `workthrough/YYYY-MM-DD-brief-description.md` 문서 1개.
- 포함 항목: Overview, Context, Changes Made, Code Examples, Verification Results, Next Steps.

## Constraints & Error Handling

- 작업이 끝날 때마다(개발 세션 종료 시) 자동으로 실행한다.
- 간결하게 쓴다. 장황한 설명 대신 명확한 포맷과 구체적 예시를 쓴다.
- 검증 결과를 만들어 쓰지 않는다. 실제 build/test 출력과 exit code만 적는다.
- 검증하지 못했으면 "미검증"으로 표시한다.
