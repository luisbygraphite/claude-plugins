# SSR
lead: 어드민은 Express 서버가 HTML을 먼저 만들고 브라우저가 같은 앱을 이어받아 동작을 연결합니다.

## 렌더링, CSR, SSR {#l2-basics}

### 렌더링
**렌더링**은 컴포넌트 템플릿과 상태로 HTML을 생성하는 작업입니다. 렌더링 위치에 따라 CSR과 SSR로 구분합니다.

| 구분 | CSR(Client Side Rendering) | SSR(Server Side Rendering) |
|---|---|---|
| HTML을 만드는 곳 | 브라우저 | 서버 |
| 처음 받는 HTML | 거의 빈 `<div id="app"></div>` | 내용이 채워진 HTML |
| 첫 화면 | JS 다운로드, 실행 후 표시 | 받자마자 표시 |
| 예 | `npm create vite`로 만든 기본 Vue 앱 | 이 프로젝트 |

```html
<!-- CSR 서버 응답 -->
<div id="app"></div>

<!-- SSR 서버 응답 -->
<div id="app" class="fb__app">
  <header>...</header>
  <nav>...</nav>
</div>
```

SSR이어도 버튼 클릭 같은 동작에는 JS가 필요합니다. 브라우저가 JS를 받은 뒤 이미 그려진 HTML에 동작만 연결하는 단계가 따로 있습니다. 이 단계가 **hydration**입니다.

## 처리 흐름 {#l2-flow}

로그인한 관리자가 메인 주소 `/`를 여는 경우입니다.

```text
[브라우저] GET /
    ↓
[1] server.ts           Express가 요청 받음
    ↓
[2] main.ts             createApp(): Vue 앱 새로 생성
    ↓
[3] entry-server.ts     render(): URL로 이동 → HTML 문자열 생성
    ↓
[4] server.ts           index.html 자리표시자에 HTML, 상태 삽입 후 응답
    ↓
[브라우저] HTML 표시 (아직 클릭 안 됨)
    ↓
[5] entry-client.ts     같은 createApp() 다시 실행 → hydration
    ↓
[브라우저] 클릭 가능, onMounted 실행, API 호출
```

## 서버 진입점 {#l2-server}

모든 페이지 요청을 받는 입구입니다.

```ts
// server.ts
app.use('*', async (req: Request, res: Response) => {
  const url = req.originalUrl;

  let template, render;

  if (!isProduction) {
    // 개발: 매번 소스를 새로 읽음 → 코드 수정 즉시 반영
    template = fs.readFileSync(resolve('index.html'), 'utf-8');
    template = await vite.transformIndexHtml(url, template);
    render = (await vite.ssrLoadModule('/src/entry-server.ts')).render;
  } else {
    // 운영: 미리 빌드된 결과물 사용
    template = indexProd;
    render = (await import('./dist/server/entry-server.js')).render;
  }

  const { appHtml, teleports, preloadLinks, state, isRedirected, currentPath } =
    await render({ req, device, isOneTemplate }, url, manifest, chunkManifest);
  // ...
});
```

- `'*'`는 모든 경로입니다. 어떤 URL이 와도 이 함수가 처리합니다.
- 개발(`pnpm run dev`)과 운영(`pnpm run serve`)은 `render`를 가져오는 방식만 다릅니다.
- `/fe-health`, `/metrics` 같은 경로는 이 함수보다 먼저 등록되어 먼저 처리됩니다(`server.ts:70`).

## 앱 생성 {#l2-main}

요청마다 새 앱을 만드는 함수입니다.

```ts
// src/main.ts
export async function createApp(forbizServerContext?: ForbizServerContext) {
  const app = createSSRApp(App);
  const pinia = createPinia();
  const router = createRouter();
  // ...
  return { app, router, pinia };
}
```

`createApp`은 앱 하나가 아니라 **앱을 만드는 함수**를 `export` 합니다. 서버 하나가 여러 사용자의 요청을 동시에 처리하기 때문입니다. 앱을 하나만 만들어 공유하면 A 관리자의 로그인 정보가 B 관리자 화면에 섞입니다. 그래서 요청마다 `createApp()`을 새로 호출합니다.

같은 함수 안에서 서버와 브라우저를 구분하는 코드도 있습니다.

```ts
// src/main.ts
const isSSR = import.meta.env.SSR; // 서버면 true, 브라우저면 false

if (!isSSR) {
  // 브라우저: 서버가 보낸 상태 복원 (5단계)
  const stateEl = document.getElementById('__pinia_state__');
  if (stateEl?.textContent) pinia.state.value = JSON.parse(stateEl.textContent);
}

if (forbizServerContext) {
  // 서버: 디바이스 정보 설정. 어드민은 데스크톱 고정
  commonStore.setDevice(DEVICE.DESKTOP);
}
```

`import.meta.env.SSR`은 Vite가 빌드할 때 채우는 값입니다. 프로젝트에서는 `isSSR()`, `isCSR()` 유틸로 감싸서 씁니다(`src/utils/index.ts:225-227`).

## HTML 생성 {#l2-render}

HTML 문자열을 만듭니다.

```ts
// src/entry-server.ts
export async function render(context, url, manifest, chunkManifest = {}) {
  const { app, router, pinia } = await createApp(context);

  await router.push(url);   // ① 요청 URL로 이동
  await router.isReady();   // ② 라우터 가드, 컴포넌트 로딩 완료 대기

  // ③ 가드가 다른 곳 (로그인 등)으로 보냈는지 확인
  const currentPath = router.currentRoute.value.fullPath;
  const isRedirected = !!router.currentRoute.value.redirectedFrom;

  const ctx = { forbizServerContext: context } as any;
  const html = await renderToString(app, ctx); // ④ Vue 앱 → HTML 문자열

  // ⑤ Pinia 상태를 문자열로 변환
  const state = JSON.stringify(pinia.state.value).replace(/</g, '\\u003c');

  return { appHtml: html, teleports: ctx.teleports, preloadLinks, state, currentPath, isRedirected };
}
```

| 단계 | 설명 |
|---|---|
| ① `router.push(url)` | 서버에는 주소창이 없으므로 코드로 URL을 지정합니다 |
| ② `isReady()` | 라우터 가드(`router/index.ts`의 `beforeEach`)가 여기서 실행됩니다. 가드는 `getAdminInfo()` API로 로그인 여부를 확인합니다 |
| ③ 리다이렉트 확인 | 미로그인이면 가드가 로그인 페이지로 보냅니다. 서버는 HTML 대신 `res.redirect()`로 응답합니다 |
| ④ `renderToString` | Vue가 제공하는 함수입니다. 컴포넌트 트리를 HTML 문자열로 바꿉니다 |
| ⑤ 상태 직렬화 | `<`를 `<`로 바꿔 `</script>`가 중간에 끼어 태그가 깨지는 것을 막습니다 |

②에서 서버가 BE API를 호출합니다. 서버에는 브라우저 쿠키가 자동으로 붙지 않습니다. 그래서 `FBService`의 `setSSROptionConfig()`가 사용자 요청의 `Cookie` 헤더를 복사해 BE에 전달합니다([API 통신](#lesson5)).

## 템플릿 치환 {#l2-template}

`index.html`에는 주석 형태의 자리표시자(placeholder)가 있습니다.

```html
<!-- index.html -->
<body class="fb">
  <div id="app" class="fb__app"><!--app-html--></div>
  <div id="teleported"><!--teleported-html--></div>
  <script type="application/json" id="__pinia_state__"><!--pinia-state--></script>
  <script type="module" src="/src/entry-client.ts"></script>
</body>
```

서버는 `replace`로 자리표시자를 치환합니다.

```ts
// server.ts
if (isRedirected) {
  res.redirect(currentPath); // 로그인 페이지 등으로 이동
} else {
  const html = template
    .replace('</head>', () => `${preloadLinks}</head>`)                        // 필요한 JS, CSS 미리 받기
    .replace('<!--app-html-->', () => appHtml)                                 // 화면 HTML
    .replace('<!--teleported-html-->', () => teleports?.['#teleported'] ?? '') // 팝업 등
    .replace('<!--pinia-state-->', () => state);                               // 상태 JSON

  res.status(200).set({ 'Content-Type': 'text/html' }).end(html);
}
```

## 브라우저 hydration {#l2-client}

브라우저에서 이어받습니다.

```ts
// src/entry-client.ts
const init = async () => {
  const { app, router } = await createApp(); // 서버와 같은 함수, 인자 없음

  router.isReady().then(() => {
    app.mount('#app'); // 이미 있는 HTML에 동작 연결 = hydration
  });
};

init();
```

`createApp()`이 브라우저에서 한 번 더 실행됩니다. 이때 2단계의 `if(!isSSR)` 블록이 `__pinia_state__`를 읽어 서버 상태를 복원합니다. 서버가 받아 둔 로그인 정보를 브라우저가 이어서 씁니다.

## 주의 사항 {#l2-mistakes}

### onMounted 실행 위치

Vue 규칙상 `onMounted`는 브라우저에서만 실행됩니다. 접속로그 화면은 `onMounted(() => init())`에서 목록 API를 부릅니다. 따라서 목록 데이터는 서버 HTML에 없고 브라우저가 받아 채웁니다.

### 브라우저 전용 객체

브라우저 전용 객체를 쓰기 전에 존재를 확인합니다.

```ts
// src/stores/pageTab.ts
const saveTabStorage = () => {
  if (typeof window !== 'object' || !window?.sessionStorage) return null; // 서버면 중단
  window?.sessionStorage.setItem('tabList', JSON.stringify(pageTabList.value));
};
```

이 확인 없이 `window.sessionStorage`를 쓰면 서버에서 `window is not defined` 에러가 납니다.

### hydration 불일치

템플릿에 `new Date()`를 그대로 출력하면 서버 시각과 브라우저 시각이 달라 불일치 경고가 납니다. 팝업을 `<teleport>`로 다른 위치에 그릴 때 생기는 불일치를 막으려고 `index.html`에 `#teleported` 전용 영역을 둡니다(`server.ts` 주석).

## 더 보기 {#l2-more}

- [라우터](#lesson3): 서버 렌더링 중 실행되는 내비게이션 가드
- [상태 관리](#lesson6): 서버에서 브라우저로 전달하는 Pinia 상태
