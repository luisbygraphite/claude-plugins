---
name: landing-page-guide
description: "Guides building a high-converting landing page in Next.js 15 App Router with ShadCN UI, enforcing the 11 essential elements from URL and hero CTA to testimonials and final CTA. Use when the user asks for a landing page, marketing page, or product page that must convert, or mentions the 11 essential elements framework."
version: "1.0.0"
license: MIT
---

# Landing Page Guide

11 essential elements framework(DESIGNNAS)를 기준으로 고전환 랜딩페이지를 만드는 가이드다. 페이지 구조, SEO 메타데이터, 반응형·성능·접근성까지 한 세트로 채운다.

## When to Use

- 랜딩 페이지, 마케팅 페이지, 제품 소개 페이지를 Next.js/React로 만들어 달라고 할 때.
- 전환 최적화(CTA, 사회적 증거, FAQ)가 요구되는 페이지일 때.
- 11 essential elements 프레임워크를 기준으로 빠진 요소를 점검해야 할 때.

## Workflow

1. **11 Essential Elements 확정 (All Required)**
   1. **URL** — SEO keyword 포함
   2. **Logo** — Header top-left 브랜드 아이덴티티
   3. **Title/Subtitle** — 명확한 가치 제안 + SEO 키워드
   4. **Primary CTA** — Hero 섹션 메인 액션 버튼
   5. **Social Proof** — 리뷰, 평점, 사용자 통계
   6. **Media** — 제품/서비스 시각 자료
   7. **Benefits** — 3-6개 핵심 장점 + 아이콘
   8. **Testimonials** — 4-6개 고객 후기 + 사진
   9. **FAQ** — 5-10개 질문 아코디언 UI
   10. **Final CTA** — 하단 2차 전환 버튼
   11. **Footer** — 연락처, 법적 고지, 소셜 링크

2. **Tech Stack 구성**
   - **Next.js 15+** App Router + TypeScript + Tailwind CSS
   - **ShadCN UI**: `button card accordion badge avatar separator input`

3. **SEO Metadata 작성**
   ```typescript
   export const metadata: Metadata = {
     title: 'SEO Title | Brand',
     description: 'Compelling description',
     keywords: ['keyword1', 'keyword2'],
     openGraph: { title: '...', description: '...', images: ['/og.jpg'] },
   }
   ```

4. **Component Structure 구현**
   Header → Hero(Title+CTA+SocialProof) → Media → Benefits(Card) → Testimonials(Avatar+Card) → FAQ(Accordion) → FinalCTA(Button+Card) → Footer(Separator)

5. **Project Structure 배치**
   ```
   app/          layout.tsx, page.tsx, globals.css
   components/   Header, Hero, MediaSection, Benefits, Testimonials, FAQ, FinalCTA, Footer
   public/       images/
   ```

6. **Responsive + Performance + Accessibility**
   - Mobile-first: `sm:` `md:` `lg:` `xl:`, min touch 44px, base font 16px+
   - Next.js Image (`priority` for hero), lazy load below-fold
   - Semantic HTML5, ARIA labels, keyboard nav, WCAG AA contrast, alt text

7. **Validation Checklist 통과 확인**

## Output / Deliverables

- Next.js 15+ App Router + TypeScript + ShadCN UI 랜딩페이지 소스: `app/`, `components/`, `public/` 구조.
- 11개 요소가 모두 들어간 페이지와 SEO metadata.
- Validation Checklist:
  - [ ] 11 elements 전부 포함
  - [ ] Next.js 15+ App Router + TypeScript
  - [ ] ShadCN UI 컴포넌트 사용
  - [ ] SEO metadata 설정
  - [ ] 반응형, 접근성, 성능 최적화

## Constraints & Error Handling

Best Practices (설계 시 지킨다):
- **Content**: 혜택 중심 카피, 액션 지향 CTA, 구체적 수치/통계
- **Design**: 시각적 위계, 일관된 컬러, 충분한 여백, 모바일 우선
- **SEO**: H1→H2→H3 구조, alt text, 빠른 로딩, 키워드 자연 배치
- **Conversion**: CTA는 hero+하단 최소 2곳, 대비색, 신뢰 신호 강조

- 11개 요소 중 하나라도 빠지면 완료가 아니다. 빠진 요소를 먼저 채운다.
- ShadCN 컴포넌트를 직접 다시 만들지 않는다. 설치 후 조합한다.
- 참고 문서: `references/11-essential-elements.md` (11 요소 상세 설명), `references/component-examples.md` (ShadCN 컴포넌트 코드 예제).
