---
name: card-news-generator-v2
description: "Builds a 600x600 Instagram-style card news series with solid or image backgrounds, draft content, and per-card PNG output. Use when the user wants an Instagram card series, card news from a topic, or single card images generated automatically."
version: "1.0.0"
license: MIT
---

# Card News Generator v2

600x600 카드 뉴스 시리즈를 자동 생성한다. 주제만 주면 5-7장의 카드 콘텐츠를 만들고, 단색 배경 또는 배경 이미지 위에 렌더링해 PNG로 저장한다.

## When to Use

- "카드 뉴스 만들어줘", "인스타용 카드 생성" 등 시각 카드 콘텐츠를 요청할 때.
- 주제만 주어지고 카드 문구는 스킬이 직접 만들어야 할 때.
- 배경 이미지 세트 위에 흰색 텍스트를 얹은 카드가 필요할 때.

## Workflow

1. **사용자 입력 확인**
   - **주제**: 카드 시리즈 내용
   - **배경색** (RGB, 기본 `245,243,238` 베이지) 또는 **배경 이미지 폴더 경로**
   - 이미지 사용 시: **오버레이 불투명도** (0.0-1.0, 기본 0.5)
   - 추천 색상: 베이지 `245,243,238` / 핑크 `255,229,229` / 민트 `224,244,241` / 라벤더 `232,224,245` / 피치 `255,232,214` / 스카이블루 `227,242,253`
   - RGB→Hex: `'#{:02x}{:02x}{:02x}'.format(r, g, b)`

2. **콘텐츠 생성 (5-7장)** — 아래 형식으로 카드별 제목과 2-3줄 설명을 만든다.
   ```
   1. [제목]
   [설명 2-3줄]
   ```
   - CRITICAL 글자 제한: 제목 max 20자, 내용 max 60자 (600x600 캔버스 적합).

3. **카드 생성 — Option A: 단색 배경**
   ```bash
   python auto_generator.py \
     --topic "[주제]" --bg-color "#hex" --text-color "#1a1a1a" \
     --output-dir /mnt/user-data/outputs --base-filename "[name]" << 'EOF'
   1. 제목
   내용 첫째 줄
   내용 둘째 줄
   EOF
   ```

4. **카드 생성 — Option B: 배경 이미지**
   ```bash
   python auto_generator.py \
     --topic "[주제]" --output-dir /mnt/user-data/outputs --base-filename "[name]" \
     --image-folder /path/to/images --overlay-opacity 0.6 << 'EOF'
   1. 제목
   내용
   EOF
   ```
   - 이미지 규칙: 알파벳/숫자순 정렬(`01.jpg`, `02.jpg`), 카드 수와 일치 권장 (부족 시 단색 대체).
   - 지원 포맷: jpg, jpeg, png, webp, bmp. 이미지 사용 시 텍스트 자동 흰색.

5. **단일 카드 모드**
   ```bash
   python generate_card.py \
     --title "제목" --content "내용" --bg-color "#hex" --text-color "#1a1a1a" \
     --number 1 --output /path/single.png
   # 배경 이미지: --bg-image /path/image.jpg --overlay-opacity 0.6
   ```

6. **결과 제공** — `[View card 1](computer:///path/name_01.png)` 형식으로 카드별 링크를 낸다.

## Output / Deliverables

- 카드 PNG 시리즈: `{base}_{number:02d}.png`, `--output-dir` 아래 저장.
- 단일 카드: `--output` 경로에 PNG 1장.
- 기술 사양:
  - Canvas 600x600px, padding 40px, max text 520px
  - Font: Number 60px, Title 48px bold, Content 28px regular
  - Image processing: 600x600 center crop, LANCZOS resampling, dark overlay
  - Text: 자동 줄바꿈, 수동 줄바꿈 유지, 수평 중앙 정렬

## Constraints & Error Handling

- 제목 20자 / 내용 60자를 지킨다. 초과분은 렌더링 후 잘리거나 넘친다.
- 텍스트 오버플로우 시: 제목/내용 축소, 줄바꿈 활용 후 재생성한다.
- 이미지 폴더의 장수가 카드 수보다 적으면 남은 카드는 단색 배경이 되므로, 결과 이미지를 확인하고 필요하면 이미지를 추가한다.
- 세트마다 `--base-filename`을 다르게 주어 이전 결과를 덮어쓰지 않는다.
