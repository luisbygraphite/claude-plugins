---
name: gemini-logo-remover
description: "Removes Gemini logos, watermarks, and AI-generated image markers with OpenCV inpainting, either from a given rectangle or from a corner logo with a size ratio. Use when the user wants a watermark or corner logo erased from an AI-generated image (\"로고 지워줘\", \"워터마크 제거\")."
version: "1.0.0"
license: MIT
---

# Gemini Logo Remover

OpenCV inpainting으로 AI 생성 이미지의 로고/워터마크를 제거한다. 좌표를 직접 지정하거나, 코너 위치와 크기 비율로 영역을 잡아 마스크를 만들고 주변 픽셀로 채운다.

## When to Use

- 이미지 우하단 등에 찍힌 Gemini 로고를 지우려 할 때.
- AI 생성 이미지의 워터마크/마커 영역을 지우려 할 때.
- 좌표를 알고 있는 작은 영역을 지우고 주변 배경으로 채우려 할 때.

## Workflow

1. **환경 준비**
   ```bash
   pip install opencv-python numpy pillow --break-system-packages
   ```

2. **좌표 지정 제거** — 지울 사각형을 직접 안다면 이 방식을 쓴다.
   ```python
   import cv2, numpy as np

   def remove_region(input_path, output_path, x1, y1, x2, y2, radius=5):
       img = cv2.imread(input_path)
       h, w = img.shape[:2]
       mask = np.zeros((h, w), dtype=np.uint8)
       cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)
       result = cv2.inpaint(img, mask, radius, cv2.INPAINT_TELEA)
       cv2.imwrite(output_path, result)
   ```

3. **코너 로고 제거** — 코너와 비율만 알면 된다.
   ```python
   def remove_corner_logo(input_path, output_path, corner='bottom_right',
                          w_ratio=0.1, h_ratio=0.1, padding=10):
       img = cv2.imread(input_path)
       h, w = img.shape[:2]
       lw, lh = int(w * w_ratio), int(h * h_ratio)
       coords = {
           'bottom_right': (w-lw-padding, h-lh-padding, w-padding, h-padding),
           'bottom_left': (padding, h-lh-padding, lw+padding, h-padding),
           'top_right': (w-lw-padding, padding, w-padding, lh+padding),
           'top_left': (padding, padding, lw+padding, lh+padding)
       }
       x1, y1, x2, y2 = coords[corner]
       mask = np.zeros((h, w), dtype=np.uint8)
       cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)
       result = cv2.inpaint(img, mask, 5, cv2.INPAINT_TELEA)
       cv2.imwrite(output_path, result)
   ```

4. **좌표 확인** — 결과가 어긋나면 이미지 크기를 먼저 확인하고 좌표를 조정한다.
   ```python
   img = cv2.imread(input_path)
   h, w = img.shape[:2]
   print(f"Size: {w}x{h}")
   # Gemini 별 로고: 보통 우하단. 일반적 좌표: x1=w-150, y1=h-100, x2=w-130, y2=h-55
   ```

5. **결과 확인** — 제거 영역이 주변과 이어지는지 눈으로 확인한다. 번지면 마스크를 좁히고 `radius`를 낮춰 다시 실행한다.

6. **결과 전달** — `/mnt/user-data/outputs/`에 저장 후 `present_files` 도구를 쓴다.

## Output / Deliverables

- 제거된 이미지 파일 1개 (`output_path`, 보통 `/mnt/user-data/outputs/` 아래 PNG/JPG).
- 필요 시 사용한 좌표·코너·비율 값.

## Constraints & Error Handling

- 균일한 배경의 작은 영역에서 가장 효과적이다. 복잡한 텍스처 위에서는 번진다.
- Gemini 로고는 보통 우하단에 있다. 실제 로고 위치/크기에 따라 좌표·비율을 조정해야 한다.
- 원본 파일은 덮어쓰지 않는다. 항상 다른 `output_path`를 지정한다.
- 마스크가 크면 주변 색이 끌려온다. 영역을 최소한으로 잡고 `radius`(기본 5)를 낮춰 재시도한다.
