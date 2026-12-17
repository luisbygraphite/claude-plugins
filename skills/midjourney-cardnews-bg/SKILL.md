---
name: midjourney-cardnews-bg
description: "Writes Midjourney prompts for 600x600 card news and Instagram background images from a topic, mood, and style, keeping the center clear for text overlay. Use when the user needs 1:1 social background images, card news backgrounds, or Midjourney prompts for square post visuals (\"카드뉴스 배경\", \"인스타 배경\")."
version: "1.0.0"
license: MIT
---

# Midjourney Card News Background Generator

카드 뉴스·인스타 포스트 배경용 Midjourney 프롬프트를 만든다. 600x600(1:1) 정사각형이고 중앙에 텍스트를 얹을 수 있도록 여백과 대비를 설계한다.

## When to Use

- 카드 뉴스 배경 이미지를 만들 Midjourney 프롬프트가 필요할 때.
- 인스타 포스트 배경, 1:1 소셜미디어 배경 요청 시.
- 주제·무드·스타일을 주고 영어 프롬프트를 받고 싶을 때.
- 텍스트 오버레이를 전제로 한 배경 이미지를 뽑아야 할 때.

## Workflow

1. **주제·무드·스타일 확인** — 한국어 주제를 이해하고 영어 프롬프트를 만든 뒤 한국어 설명을 제공한다. Midjourney 프롬프트는 반드시 영어.
2. **프롬프트 구조 조립**
   ```
   [subject/scene], [style keywords], [color palette], [texture/atmosphere], [technical] --ar 1:1 --v 7
   ```
   | 요소 | 가이드 |
   |------|--------|
   | Subject | 5-10단어, 구체적 시각 요소, 추상 개념 회피 |
   | Style | 3-5 키워드 (minimal, gradient, geometric, organic 등) |
   | Color | 정확한 색상명 + 강도 (pastel blue, vibrant coral), 3-4색 이내 |
   | Texture | 2-3 키워드 (smooth, flowing, textured, light and airy 등) |
   | Specs | `--ar 1:1 --v 7` 필수. 선택: `--s 50-250`, `--chaos 0-100` |
3. **주제별 스타일 가이드 적용**
   | 카테고리 | 색상 | 스타일 |
   |----------|------|--------|
   | Business/Tech | blue, purple, teal | clean gradients, geometric |
   | Health/Wellness | green, peach, soft pink | soft pastels, organic shapes |
   | Finance | navy, gold, green | bold gradients, sharp lines |
   | Education | yellow, orange, light blue | friendly, simple shapes |
   | Food/Lifestyle | earth tones, warm orange | warm, natural textures |
   | Creative/Art | vibrant multi-color | bold abstract patterns |
4. **텍스트 오버레이 최적화**
   - 중앙 60% 균일한 밝기 유지
   - 복잡한 요소는 코너에 배치
   - 중앙 가로선, 고대비 패턴, 세밀한 텍스처 회피
5. **응답 형식대로 3가지 스타일 제안** — 주제당 메인 추천 1개 + 대안 2개.
   ```
   주제: [topic]

   1. 메인 추천:
   [prompt]
   → [한국어 설명]

   2. 대안 1:
   [prompt]
   → [한국어 설명]

   3. 대안 2:
   [prompt]
   → [한국어 설명]
   ```

## Output / Deliverables

- Midjourney 프롬프트 3개(주제당) + 각 프롬프트의 한국어 설명.
- 예시 프롬프트 (참고 형식):
  - **Tech/AI**: `abstract neural network patterns, modern tech aesthetic, gradient blue and cyan tones, smooth digital waves, clean negative space for text --ar 1:1 --v 7`
  - **Finance**: `elegant geometric patterns, premium professional style, navy and gold gradient, subtle texture with depth, sophisticated minimal design --ar 1:1 --v 7`
  - **Mental Health**: `calming abstract clouds, serene peaceful atmosphere, soft lavender and mint gradients, dreamy gentle textures, meditative minimal space --ar 1:1 --v 7`
- 고급 파라미터 안내: `--s 50` realistic | `--s 150` balanced (기본) | `--s 250` artistic, `--chaos 0-100` 변형 제어 (0=일관).

## Constraints & Error Handling

- 프롬프트는 60단어 이내, 구체적 색상명 사용.
- 브랜드/로고를 요청하지 않는다.
- 프롬프트는 반드시 영어, 설명은 한국어.
- `--ar 1:1 --v 7`을 빼지 않는다. 1:1이 아니면 카드 배경으로 쓸 수 없다.
- 주제가 추상적이면 구체적 시각 요소로 번역해 넣는다. 추상 개념 단어만 남기지 않는다.
- 추가 주제별 레퍼런스: `topics_reference.md`.
