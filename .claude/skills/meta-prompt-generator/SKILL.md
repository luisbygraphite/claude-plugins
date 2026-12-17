---
name: meta-prompt-generator
description: "Turns a high-level request into a structured custom slash command that plans dependency-ordered, parallelizable steps with subagent strategy and tests. Use when the user wants a reusable prompt or slash command generated, a parallel-capable workflow plan, or a complex project broken into staged instructions (\"메타 프롬프트\", \"슬래시 커맨드 만들어줘\")."
version: "1.0.0"
license: MIT
---

# Meta Prompt Generator

상위 수준 요청을 병렬 처리에 최적화된 구조화 커스텀 슬래시 커맨드로 바꾼다. 단계별 종속성을 정의하고, 독립 작업은 병렬로, 종속 작업은 순차로 배치하며 테스트와 검증 기준까지 프롬프트에 넣는다.

## When to Use

- 복잡한 프로젝트의 구조화된 워크플로우를 요청할 때 (\"메타 프롬프트\").
- 재사용 가능한 커스텀 프롬프트/슬래시 커맨드를 만들어 달라고 할 때.
- 병렬 처리 최적화가 필요한 작업 계획이 필요할 때.
- 큰 요청을 단계·종속성·검증 기준이 있는 프롬프트로 쪼개야 할 때.

## Workflow

1. **컨텍스트 수집 (병렬)** — 모델 지식 차단 이후 주제는 3개 병렬 서브 에이전트로 웹 검색하고, 관련 문서를 수집한다.
2. **요구사항 명확화 (순차)** — 부족한 정보를 질문하고, 충분해질 때까지 반복한다.
3. **구조 설계 (순차)** — 병렬화 분석, 종속성 결정, 서브 에이전트 전략을 정한다.
   - **Task 도구 사용**: 작업 간 종속성 없음, 동시 실행 가능, 각 작업 독립적일 때.
   - **메인 컨텍스트 실행**: 서브 에이전트 결과 통합, 순차 종속성, 상태 공유 필요 시.
4. **콘텐츠 생성 (순차)** — 지정 형식으로 작성하고 수집한 지식을 통합한다.
5. **저장 및 보고** — `.claude/commands/<프롬프트_이름>.md`에 저장하고 사용법을 보고한다.

생성되는 프롬프트의 구조:

    # 생성되는 커맨드 파일의 골격 (4칸 들여쓰기 = 코드 블록)
    ---
    allowed-tools: <도구 목록>
    description: <설명>
    argument-hint: [<인수 힌트>]
    model: sonnet
    ---

    # <프롬프트 이름>

    ## 변수
    - 동적 변수 ($1, $2, ...), 정적 변수

    ## 지침
    - 실행 규칙, 엣지 케이스, 중요 요구사항
    - **프로젝트별 검증**: Flutter→`flutter analyze` 에러 0개 / React→`pnpm build` 성공 / 기타→해당 정적분석+빌드

    ## 코드베이스 구조 (코드 관련 시)
    ASCII 디렉토리 트리 + 목적 설명

    ## 워크플로우
    ### 단계 1-N: <이름>
    **종속성:** <종속 단계> | **실행 모드:** 순차|병렬|혼합 | **서브 에이전트 전략:** <설명>
    - 구체적 작업 내용, 조건부 로직

    ### 최종 단계: 검증 및 품질 보증
    프로젝트별 필수 검증 실행 후 에러 0개까지 반복.

    ## 테스트 스위트
    - 단위/통합/E2E 테스트 + 엣지 케이스
    - 검증 명령: Flutter(`flutter analyze/test`), React(`pnpm build/test/lint`), 기타
    - 완료 기준 체크리스트 (프로젝트별 + 공통)

    ## 최종 결과물 / 보고서

## Output / Deliverables

- `.claude/commands/<프롬프트_이름>.md` — 위 구조를 갖춘 커스텀 슬래시 커맨드 파일 1개.
- 프롬프트 안에 포함되는 것:
  - **지식 수집**: 모델 지식 차단 이후 주제는 3개 병렬 서브 에이전트 웹 검색.
  - **단계 기반 워크플로우**: 종속성 정의, 독립 작업은 병렬/종속 작업은 순차, Task 도구 활용.
  - **테스트 생성**: 단위/통합/E2E 테스트 자동 생성, 병렬 실행 여부 식별.
  - **실행 전략**: 병렬 작업 자동 식별, 서브 에이전트 전략 제공.
- 파일 저장 후 경로와 실행 방법(`/<프롬프트_이름>`)을 보고한다.

## Constraints & Error Handling

- 요구사항이 부족한 채로 프롬프트를 완성하지 않는다. 명확화 단계에서 먼저 묻는다.
- 모범 사례: 구체적 설명 제공, 점진적 개선, 버전 관리, 재사용.
- 철저한 검증 기준을 넣는다: Flutter→`flutter analyze` 에러 0개, React→`pnpm build` 성공.
- 매우 복잡한 프롬프트는 수동 조정이 필요할 수 있음을 알린다.
- 생성 프롬프트는 시작점이다. 프로젝트에 맞게 커스터마이징하도록 안내한다.
- 지식 차단 이후 정보는 웹 검색에 의존한다. 검색 결과를 확인하지 않고 사실로 단정하지 않는다.
