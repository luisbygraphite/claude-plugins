# 모션 장면

문서 페이지에 커서 시연 장면을 넣습니다. `scripts/motion/engine.js`, `engine.css` 를 빌드 시점에 인라인하고 GSAP를 cdnjs에서 불러옵니다. 기준 예제는 `examples/metacommerce-mcp/` 입니다.

## 언제 넣는가

| 페이지 | 장면 |
|---|---|
| 홈 | 여러 역할 커서가 동시에 움직이며 시스템 전체 흐름을 보여 줌 |
| 설치, 설정 | 터미널 타이핑, 버튼 클릭, 로그인 입력 순서 |
| 사용법 | 입력 조각을 끌어다 놓아 요청을 만들고 결과가 나타남 |
| 결과물 | 산출물(표, 파일)이 채워지는 과정 |
| 문제 해결 | 실패 상태 → 조치 클릭 → 성공 상태 |

페이지마다 장면은 1개, 문서 전체에서 페이지 수만큼을 기본으로 합니다. 장면의 숫자와 문구는 원고에 있는 사실만 사용합니다.

## 파일

```text
<폴더>/
├─ pages/*.md         장면 위치에 한 줄 `@motion <이름>`
└─ motion/
   ├─ scenes.html     `<!-- scene:<이름> -->` 로 구분한 figure 마크업
   ├─ scenes.css      장면별 배치 CSS. 디자인 시스템 토큰만 사용
   └─ scenes.js       Object.assign(scenes, { async <이름>(x) {...} })
```

`build.py` 가 `@motion` 문단을 장면으로 바꾸고 엔진과 `scenes.*` 를 넣습니다. `@motion` 이 있는데 `motion/` 파일이나 장면 이름이 없으면 빌드가 실패합니다.

## figure 골격

```html scenes.html
<!-- scene:cli -->
<figure class="mo" data-scene="cli" style="--h:380px">
<div class="mo-stage" role="img" aria-label="장면 전체를 한 문장으로 설명">
  ...장면 요소...
  <div class="mo-cur" data-c="1"><svg viewBox="0 0 16 20"><path d="M1 1v15l4-4 3 7 3-1-3-7h6z"/></svg><span>나</span></div>
</div>
</figure>
```

## 엔진 API

| 이름 | 동작 |
|---|---|
| `x.q(s)`, `x.qa(s)` | 장면 안 요소 선택 |
| `x.cap(t)` | 현재 단계를 `data-step` 에 기록. 화면에는 표시하지 않음 |
| `x.place(c, fx, fy)` | 커서를 장면 비율 좌표에 즉시 배치 |
| `x.move(c, el, ms, ax, ay)` | 커서를 요소의 비율 위치로 이동 |
| `x.click(c, n)` | 클릭 파동. `n=2` 는 더블클릭 |
| `x.type(el, text, ms)` | 글자 단위 입력 |
| `x.drag(c, el, target, ms, ax, ay)` | 요소 복제본을 커서와 함께 대상까지 끌어다 놓음. 대상에 `.hov` |
| `x.show(el, on)` | `.mo-x` 요소 표시 전환 |
| `x.wait(ms)` | 대기. 정지 시 즉시 중단 |
| `add(parent, cls, html)` | div 추가 |

공용 클래스: `.mo-win`, `.mo-wbar`(창), `.mo-chip`, `.mo-pbtn`, `.mo-sbtn`, `.mo-in`(`.f` 포커스), `.mo-tog`(`.on`), `.pill`, `.bub`, `.mo-x`(`.on`). 커서 색은 `data-c` 1~4.

동시 동작은 `Promise.all(cs.map(async (c, i) => { await x.wait(i * 220); await x.move(...) }))` 로 씁니다.

## 동작 규칙

- 장면은 화면에 30% 이상 보일 때만 재생하고, 끝나면 2.6초 뒤 처음부터 반복합니다.
- 장면은 영상처럼 그림만 둡니다. 설명 줄, 재생 버튼, 일시정지 버튼을 두지 않습니다. 단계 설명은 장면 아래 본문 단계 목록이 맡습니다.
- 페이지 전환과 탭 숨김에서 멈춥니다.
- `prefers-reduced-motion` 이면 마지막 상태만 보여 줍니다.
- 움직임은 GSAP(`3.13.0`, cdnjs)로 처리합니다. 불러오지 못하거나 장면에서 오류가 나면 장면 아래쪽에 오류 문구를 표시합니다.

## 확인

Playwright 대신 Aside(`aside repl`)로 `preview.html` 을 열고 장면마다 중간 상태와 끝 상태를 캡처합니다. 1280px 라이트와 390px 다크를 확인합니다. 캡처 파일은 `aside repl --json` 의 이미지 데이터를 디코딩해 저장합니다(`display(await page.screenshot())`).
