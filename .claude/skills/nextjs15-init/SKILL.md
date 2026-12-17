---
name: nextjs15-init
description: "Scaffolds a Next.js 15 App Router project for a chosen domain (Todo, Blog, Dashboard, E-commerce, or custom) with ShadCN, Zustand, TanStack Query, React Hook Form + Zod, and Drizzle presets, then verifies lint and build. Use when the user wants a new Next.js 15 app, a typed App Router starter, or a domain-specific boilerplate generated and verified."
version: "1.0.0"
license: MIT
---

# NextJS 15 Init

도메인 기반 Next.js 15 프로젝트를 App Router로 자동 생성하고 `npm run lint` + `npm run build` 통과까지 검증한다. 대화형으로 입력을 받은 뒤 생성·검증·안내 순서로 진행한다.

## When to Use

- 새 Next.js 15 프로젝트를 시작할 때 (Todo / Blog / Dashboard / E-commerce / Custom).
- App Router + TypeScript + ShadCN + Zustand 조합의 보일러플레이트가 필요할 때.
- 스택 프리셋(Essential / Minimal / Full Stack / Custom)을 골라 패키지를 정하고 싶을 때.
- 생성한 프로젝트가 lint와 build를 통과하는지까지 확인해야 할 때.

## Workflow

**대화형 스킬** — 아래 순서대로 진행한다.

1. **Step 1: 사용자 입력 수집** — 다음을 질문한다.

   **1) 도메인 선택 (A-E)**
   | 도메인 | 필드 | 핵심 기능 | API |
   |--------|------|-----------|-----|
   | A) Todo | title, description, completed, createdAt, updatedAt | CRUD, 필터, 토글 | /api/todos |
   | B) Blog | title, content, excerpt, slug, published, createdAt | CRUD, 검색, 목록/상세 | /api/posts |
   | C) Dashboard | 통계, 차트, 사용자 관리 | 시각화, 테이블, 페이지네이션 | /api/analytics, /api/users |
   | D) E-commerce | name, price, description, images, stock, category | 상품목록, 장바구니, 주문 | /api/products, /api/cart |
   | E) Custom | 사용자 정의 (엔티티명, 필드명:타입) | 기본 CRUD | /api/[entity] |

   - 지원 타입(Custom): string, number, boolean, Date (createdAt/updatedAt 자동추가)

   **2) 프로젝트 정보**
   - 폴더명 (기본: `[도메인]-app`)
   - 프로젝트명 (기본: 폴더명, package.json name)

   **3) 스택 프리셋 (A-D)**
   | 프리셋 | ShadCN | Zustand | Tanstack Query | RHF+Zod | Drizzle | Better Auth | Framer Motion | Lucide |
   |--------|--------|---------|----------------|---------|---------|-------------|---------------|--------|
   | A) Essential (권장) | O | O | X | O | X | X | X | O |
   | B) Minimal | X | X | X | X | X | X | X | X |
   | C) Full Stack | O | O | O | O | O | O | O | O |
   | D) Custom | 개별 선택 | | | | | | | |

   - 기본 포함: Next.js 15 App Router, TypeScript, Tailwind CSS, ESLint

2. **Step 2: 프로젝트 생성**
   1. `npx create-next-app@latest [폴더명] --typescript --tailwind --app --use-npm`
   2. 패키지 설치
   3. App Router 구조 생성: `app/`, `components/`, `lib/` (stores, api, validations)
   4. 도메인별 보일러플레이트: API Routes(CRUD), Pages, Components, Zustand Store, Zod Schema
   5. ShadCN 설치 (Essential 이상): `npx shadcn@latest init && npx shadcn@latest add button card input form table`

3. **Step 3: 검증 (CRITICAL — 필수)**: lint + build 모두 성공해야 완료.
   1. `npm run lint` → 0 errors
   2. `npm run build` → 빌드 성공
   - 주요 점검: `@/` alias import, TypeScript 타입 명시 / `'use client'` 지시어 (React Hooks 사용 파일) / Server·Client Component 분리 / ESLint 미사용 변수·import 제거
   - 오류 발견 시 수정 후 재검증 반복.

4. **Step 4: 완료 안내**
   - 프로젝트 정보 요약 (폴더명, 도메인, 스택, 생성 파일 수)
   - 실행: `cd [폴더명] && npm run dev` → http://localhost:3000
   - 도메인별 다음 단계 제안, Vercel 배포 안내

## Output / Deliverables

- `[폴더명]/` Next.js 15 프로젝트: App Router, TypeScript, Tailwind CSS, ESLint.
- App Router 구조: `app/`, `components/`, `lib/` (stores, api, validations).
- 도메인별 API Routes(CRUD), Pages, Components, Zustand Store, Zod Schema.
- 선택한 프리셋의 패키지가 반영된 `package.json`과 ShadCN 컴포넌트.
- `npm run lint` 0 errors + `npm run build` 성공 결과 요약, 실행 명령.
- Core Principles: App Router 기반, TypeScript Strict Mode, ShadCN/ui 컴포넌트, Zustand(클라이언트) + Tanstack Query(서버) 상태관리, React Hook Form + Zod 폼 검증.
- 상세 가이드: [references/setup-guide.md](references/setup-guide.md) — 도메인별 CRUD, 선택 옵션 등.

## Constraints & Error Handling

- 검증 단계를 생략하고 완료를 선언하지 않는다. lint error나 build 실패가 남아 있으면 완료가 아니다.
- `'use client'`가 필요한 파일에 빠져 있으면 build에서 실패한다. React Hooks 사용 파일을 먼저 확인한다.
- 미사용 변수/import로 lint가 실패하면 제거하고 다시 돌린다.
- Custom 도메인에서 지원하지 않는 타입이 오면 지원 타입 목록을 보여주고 다시 받는다.
- 사용자가 기존 디렉토리를 지정하면 먼저 알리고 확인을 받는다.
