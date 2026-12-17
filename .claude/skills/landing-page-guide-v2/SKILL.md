---
name: landing-page-guide-v2
description: "Creates distinctive, high-converting landing pages in Next.js 15 with ShadCN UI by combining the proven 11-element conversion framework with an explicitly chosen aesthetic direction, avoiding generic AI design. Use when the user wants a landing page, marketing page, or product page that must convert and also look memorable and non-templated."
version: "1.0.0"
license: MIT
---

# Landing Page Guide V2

전환 요소(11 essential elements)와 뚜렷한 디자인 방향을 함께 갖춘 랜딩페이지를 만든다. 코드를 쓰기 전에 미학 방향과 디자인 시스템을 먼저 정하고, 그 위에 일반적인 AI 디자인(Inter 폰트, 보라 그라디언트, 대칭 3열 그리드)을 피해 구현한다.

## When to Use

- 랜딩 페이지, 마케팅 페이지, 프로모션 사이트를 요청하면서 "AI 티 나지 않게", "차별화된 디자인"이 필요할 때.
- 전환 최적화와 기억에 남는 비주얼을 동시에 요구할 때.
- 기존 랜딩페이지가 템플릿처럼 보여 다시 설계해야 할 때.

## Workflow

1. **Design Thinking (코딩 전)**
   1. **Understand Context** — Purpose, target audience, brand personality, industry norms. Differentiation: 방문자가 기억할 단 **한 가지**는 무엇인가?
   2. **Choose Aesthetic Direction (commit fully to ONE)**

      | Direction | Characteristics | Best For |
      |-----------|----------------|----------|
      | Minimalist & Refined | Clean, whitespace, monochromatic, subtle interactions | Luxury, premium SaaS |
      | Bold & Maximalist | Rich layers, animations, gradients, vibrant colors | Creative, entertainment |
      | Retro-Futuristic | Geometric, neon, glitch effects, monospace fonts | Gaming, tech startups |
      | Organic & Natural | Soft shapes, earth tones, smooth motion, rounded | Wellness, food |
      | Editorial & Magazine | Strong typography, asymmetric, large imagery | Content, media |
      | Brutalist & Raw | Unconventional, system fonts, high contrast, minimal animation | Art, fashion |

   3. **Define Design System**
      - **Typography**: Distinctive display font (NEVER Inter/Roboto/Arial) + refined body font. Scale: H1 4rem+ with dramatic hierarchy. Line height: Display 1.1-1.2, Body 1.6-1.8.
      - **Color**: Dominant (60%) + Accent for CTAs (10%) + Neutral (30%). Define as CSS variables. Background: gradient/texture/pattern (not plain white).
      - **Motion**: Staggered hero reveals (`animation-delay`), scroll-triggered section fades, hover states that surprise. Prefer CSS `transform`/`opacity` (GPU-accelerated). Always support `prefers-reduced-motion`.
      - **Layout**: Break grids. Asymmetry, overlapping, diagonal flow, Z-axis depth with shadows/blur.

2. **11 Essential Elements (All Required)** 를 디자인 수준까지 채운다.

   | # | Element | Functional | Design Excellence |
   |---|---------|-----------|-------------------|
   | 1 | URL | SEO keywords | N/A |
   | 2 | Logo/Header | Brand identity top-left | Animated load, sticky with backdrop blur transition |
   | 3 | Hero Title | Value proposition + keywords | MASSIVE (4-6rem+), display font, gradient/outlined text, staggered fade-in |
   | 4 | Primary CTA | Hero call-to-action | Impossible to miss: pill/geometric shape, micro-interactions, entrance animation |
   | 5 | Social Proof | Reviews, stats | Animated count-up, overlapping avatars, custom star styling |
   | 6 | Media | Product visuals | Device mockups, parallax, 3D tilt, reveal animations (NO placeholders) |
   | 7 | Benefits | 3-6 features + icons | Custom icons, glassmorphism/gradient cards, staggered scroll animation, asymmetric layout |
   | 8 | Testimonials | 4-6 reviews + photos | Gradient-border avatars, masonry/carousel, hover lift, branded quote marks |
   | 9 | FAQ | 5-10 questions accordion | Smooth expand/collapse, custom chevrons, generous padding |
   | 10 | Final CTA | Bottom conversion | Full-width dramatic section, bigger than hero CTA, urgency elements |
   | 11 | Footer | Contact + legal | Multi-column, social hover effects, newsletter input, distinct background |

3. **Tech Stack 구성**
   - **Next.js 15+** App Router + TypeScript + Tailwind CSS
   - **ShadCN UI**: Install `button card accordion badge avatar separator input`. Customize heavily (modify styles, add variants, create wrapper components).
   - **Framer Motion** (optional) for advanced animations

4. **Implementation Flow**
   1. **Design first**: Define fonts, colors, motion, layout in comments before coding
   2. **CSS variables**: Set up design system in `globals.css` + `tailwind.config.ts`
   3. **SEO metadata**: `layout.tsx` with title, description, keywords, OpenGraph
   4. **Build sections**: Header → Hero → Media → Benefits → Testimonials → FAQ → FinalCTA → Footer
   5. **Animations**: Staggered entrance + scroll reveals + hover states
   6. **Responsive**: Mobile-first, all breakpoints (sm/md/lg/xl), 44px min touch target
   7. **Performance**: Next.js Image with `priority` for hero, lazy load below-fold, `font-display: swap`
   8. **Accessibility**: Semantic HTML5, ARIA labels, keyboard nav, WCAG AA contrast, alt text

5. **AVOID Generic AI Aesthetics 점검**
   - **DON'T**: Inter/Roboto fonts, purple gradients on white, perfectly symmetric layouts, generic line icons, default yellow stars, plain white backgrounds, cookie-cutter 3-column grids.
   - **DO**: Distinctive fonts per project, unique color palettes, asymmetric layouts, characterful icons, textured/gradient backgrounds, varied section layouts.

6. **Validation Checklist 통과 확인**

## Output / Deliverables

- 미학 방향 1개가 일관되게 적용된 Next.js 15+ 랜딩페이지 소스.
- `globals.css` + `tailwind.config.ts`의 CSS variable 디자인 시스템.
- 11개 요소 + 디자인 디테일(모션, hover, 배경 처리)이 반영된 섹션 컴포넌트.
- Validation Checklist:
  - [ ] Aesthetic direction chosen and consistent throughout
  - [ ] Distinctive typography (NOT generic fonts), dramatic scale hierarchy
  - [ ] CSS variable color system, non-plain backgrounds
  - [ ] All 11 elements present with design excellence
  - [ ] ShadCN components heavily customized
  - [ ] Responsive, accessible (WCAG AA), performant
  - [ ] Staggered animations + reduced motion support
  - [ ] No placeholder content, no generic AI look

## Constraints & Error Handling

- 미학 방향을 두 개 섞지 않는다. 하나를 고르고 끝까지 밀어붙인다.
- Inter/Roboto/Arial, 보라 그라디언트, 기본 3열 그리드, placeholder 이미지가 결과에 남아 있으면 완료가 아니다.
- `prefers-reduced-motion` 지원을 빼지 않는다.
- 참고 문서: `references/11-essential-elements.md` (Detailed element explanations), `references/component-examples.md` (Production-ready ShadCN component code).
- 업로드용 패키징은 `landing-page-guide-v2-slim.zip`(PNG 제외)을 사용한다. 원본 PNG(`landing-page-v2.png`)를 포함한 zip은 Agensi 업로드 용량 제한에 걸린다.
