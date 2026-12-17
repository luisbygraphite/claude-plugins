---
name: workthrough-v2
description: "Writes a concise Korean work summary document after development work, covering overview, key changes, key code, results, and next steps, with optional VitePress setup. Use when the user wants a short Korean record of what was implemented or fixed and what comes next."
version: "1.0.0"
license: MIT
---

# Workthrough v2

개발 완료 시 간결한 한국어 작업 요약 문서를 자동으로 만든다. 긴 설명 대신 핵심 변경과 결과, 다음 단계만 남긴다.

## When to Use

- 개발 작업이 끝났고 한국어 요약 문서를 남겨야 할 때.
- 기능 추가·버그 수정·성능 개선을 짧게 정리해 공유할 때.
- 작업 기록을 VitePress 문서로 모아 보고 싶을 때.

## Workflow

1. **규칙 확인**
   - 개발 완료 시 자동 실행, 한국어 작성.
   - 위치: `<project-root>/workthrough/YYYY-MM-DD_HH_MM_description.md`.
   - 핵심만 간결하게, 긴 설명 금지.
2. **문서 템플릿 작성**
   ````markdown
   # [작업 제목]

   ## 개요
   2-3문장 요약

   ## 주요 변경사항
   - 개발: XXX 기능 추가
   - 수정: YYY 버그 수정
   - 개선: ZZZ 성능 향상

   ## 핵심 코드 (필요시만)
   ```typescript
   const key = value
   ```

   ## 결과
   - 빌드/테스트 성공 여부

   ## 다음 단계
   - 다음 구현/수정 사항
   ````
3. **VitePress 처리**
   - **첫 실행** (workthrough 폴더 없음): 초기 설정 + `pnpm install && pnpm dev`.
   - **이후**: 새 문서만 생성 + `pnpm build` 확인.

## Output / Deliverables

- `workthrough/YYYY-MM-DD_HH_MM_description.md` 문서 1개.
- 포함 항목: 개요, 주요 변경사항(개발/수정/개선), 핵심 코드(필요시), 결과, 다음 단계.
- VitePress를 쓰는 프로젝트면 문서 추가 후 `pnpm build` 확인 결과.

## Constraints & Error Handling

- 파일명의 날짜·시간은 실제 작업 시각을 쓴다. 임의의 값을 넣지 않는다.
- 빌드/테스트 결과는 실행한 것만 적는다. 실행하지 않았으면 그 사실을 적는다.
- 분량을 늘리지 않는다. 각 항목은 한두 줄을 넘기지 않는다.
- VitePress 첫 설정에서 `pnpm dev`가 이미 실행 중이면 중복 실행하지 않는다.
