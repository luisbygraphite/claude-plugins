# 라우터
lead: 로그인 후 업무 화면은 URL 이동이 아니라 메인 화면 안의 탭으로 열리고, 라우트 이름이 메뉴 권한 코드 역할을 합니다.

## 기초 개념 {#l3-basics}

### SPA와 라우터
**MPA**(Multi Page Application)는 페이지 이동마다 서버에서 HTML 문서를 새로 받습니다. **SPA**(Single Page Application)는 최초 HTML 문서를 받은 뒤 JS로 화면을 교체합니다. **라우터**는 SPA에서 URL과 컴포넌트의 매핑을 관리합니다.

```ts
const routes = [
  { path: '/', component: Home },
  { path: '/about', component: About },
];
```

### 동적 import
```ts
import Home from './Home.vue';          // 정적 import: 초기 번들에 포함
const Home = () => import('./Home.vue'); // 동적 import: 별도 청크로 분리, 최초 사용 시 로드
```

동적 import는 코드 분할(code splitting)로 초기 번들 크기를 줄입니다. 라우트 파일의 모든 화면 컴포넌트는 `() => import(...)` 형태로 선언합니다.

### path와 name
```ts
router.push('/manages/admins/list');                    // 경로로 이동
router.push({ name: 'MENU.MENU_DEPTH_3.ADMIN_MANAGE' }); // 라우트 이름으로 이동
```

`name`으로 이동하면 URL 구조가 바뀌어도 호출부를 수정하지 않습니다. 이 프로젝트는 라우트 이동에 `name`을 사용합니다.

## 라우트 정의 {#l3-routes}

```ts
// src/router/routes/manages-routes.ts
{
  path: '/manages',                                  // ① 1뎁스
  name: MANAGES_PAGE_NAMES['manages'],
  redirect: '/manages/admins/list',                  // ② 이 주소로 오면 목록으로 보냄
  meta: { pageTitle: '관리자 설정', pageCode: PAGE_CODE_DEPTH1['ADMIN'] },
  children: [
    {
      path: 'admins',                                // ③ 2뎁스 → /manages/admins
      name: MANAGES_PAGE_NAMES['manages-admins'],
      children: [
        {
          path: 'list',                              // ④ 3뎁스 → /manages/admins/list
          name: MANAGES_PAGE_NAMES['manages-admins-list'],
          component: () => import(`../../views/${deviceType}/middleware.vue`),
          meta: {
            component: {
              index: () => import(`../../views/${deviceType}/manages/admins/list/index.vue`),
            },
            pageTitle: '관리자 목록',                  // ⑤ 탭 제목
            pageCode: PAGE_CODE_DEPTH3['ADMIN_MANAGE'], // ⑥ 권한 코드
          },
        },
        {
          path: ':type(write|edit)+/:id?',           // ⑦ 등록, 수정 화면 하나로 처리
          name: MANAGES_PAGE_NAMES['manages-admins-detail'],
          // ...
```

| 번호 | 의미 |
|---|---|
| ①③④ | `children` 안의 `path`는 부모 경로 뒤에 붙습니다. 메뉴 1뎁스 > 2뎁스 > 3뎁스와 같은 구조입니다 |
| ② | `redirect`: 1, 2뎁스는 화면이 없으므로 첫 3뎁스 화면으로 보냅니다 |
| ⑤ | `pageTitle`: 탭에 표시되는 제목입니다 |
| ⑥ | `pageCode`: 권한 검사용 메뉴 코드입니다 |
| ⑦ | `:type`은 변수입니다. `(write|edit)`로 두 값만 허용합니다. `:id?`의 `?`는 선택 파라미터입니다 |

⑦을 풀면 아래와 같습니다.

| 주소 | `type` | `id` | 화면 |
|---|---|---|---|
| `/manages/admins/write` | `write` | 없음 | 관리자 등록 |
| `/manages/admins/edit/abc123` | `edit` | `abc123` | 관리자 수정 |

등록과 수정이 같은 `detail/index.vue`를 쓰고, 화면 안에서 `type` 값으로 분기합니다. `meta`에 넣을 수 있는 값은 `src/router.d.ts`에 타입으로 정해져 있습니다.

```ts
// src/router.d.ts
interface RouteMeta {
  pageTitle: string;
  pageCode: PageCodeEnum | '';
  relative?: PageCodeEnum | '';           // 셀러 계정용 대응 화면 코드
  component?: { index: () => RawRouteComponent };
}
```

## 메뉴 권한 코드 {#l3-pagecode}

라우트 `name`을 따라가면 문자열 하나가 나옵니다.

```ts
// src/constants/path-constants.ts:22
['manages-adminLog-logins']: PAGE_CODE_DEPTH3['LOGIN_LOG'],

// src/constants/page-code-constants.ts:438
LOGIN_LOG: 'MENU.MENU_DEPTH_3.LOGIN_LOG',
```

접속로그 화면의 라우트 이름은 `'MENU.MENU_DEPTH_3.LOGIN_LOG'`입니다. 이 값은 BE의 메뉴 권한 코드와 같은 문자열이고, 세 곳에서 쓰입니다.

| 쓰는 곳 | 용도 |
|---|---|
| 라우터 | 화면 이름 |
| `FBService` | `X-Menu-Code` 헤더. BE가 요청의 출발 메뉴로 권한 검사([API 통신](#lesson5)) |
| 탭 이동 | `checkMenuAuth()`로 해당 관리자의 메뉴 접근 권한 확인 |

새 화면을 만들 때 `path-constants.ts`와 `page-code-constants.ts`에 이름을 먼저 등록합니다.

## 로그인 가드 {#l3-guard}

**내비게이션 가드**(navigation guard)는 라우트 이동 직전에 실행되는 함수입니다. `true`를 반환하면 이동을 허용하고, 경로를 반환하면 해당 경로로 리다이렉트합니다.

```ts
// src/router/index.ts (addOnRouter 축약)
router.beforeEach(async (to, from) => {
  const adminInfo = await layoutInfo.getAdminInfo(); // 로그인 정보 API
  const isLoggedIn = adminInfo?.loginYn;

  // 미로그인
  if (!isLoggedIn) {
    if (NonUserAccessibleNames.includes(routeName)) return true; // 로그인, 비밀번호 찾기는 허용
    return loginPath;                                            // 나머지는 로그인으로
  }

  // 이메일 인증 필요
  if (needEmailAuth) return UserAuthNames.includes(routeName) ? true : emailAuthPath;

  // 로그인 사용자
  if (UserAccessibleNames.includes(routeName)) return true; // 메인, 약관 등만 허용

  return mainPath; // 그 외 업무 화면 URL은 메인으로
});
```

허용 목록은 `src/configs/app.config.ts:9-36`의 `routerAccess`에 있습니다.

| 목록 | 화면 | 접근 대상 |
|---|---|---|
| `NonUserAccessibleNames` | 로그인, 비밀번호 찾기, 비밀번호 재설정 | 미로그인 |
| `UserAuthNames` | 이메일 인증 | 인증이 필요한 로그인 사용자 |
| `UserAccessibleNames` | 메인(`/`), 약관, 주문 클레임 3종 | 로그인 사용자 |

`UserAccessibleNames`에 업무 화면(상품 목록, 주문 목록 등)이 없습니다. 로그인 사용자가 `/manages/adminLog/logins`를 주소창에 입력하면 마지막 줄에 걸려 `/`로 이동합니다. 업무 화면은 다음 절의 탭으로만 열립니다. 로컬 개발 모드(`VITE_DEPLOY_TYPE=LOCAL`)에서는 `guide`, `demo`가 들어간 경로를 가드가 통과시킵니다.

```text
화면 이동 요청
   ↓
로그인 상태 ── 아니오 → 로그인 화면 계열이면 통과, 아니면 /login
   │
   예
   ↓
이메일 인증 필요 ── 예 → 인증 화면이면 통과, 아니면 인증 화면으로
   │
   아니오
   ↓
메인, 약관 등 허용 목록 ── 예 → 통과
   │
   아니오 → / (메인)
```

## 페이지 탭 {#l3-tabs}

어드민은 업무 화면을 메인 화면 안의 페이지 탭으로 엽니다. 여러 화면을 동시에 열고 탭 단위로 전환합니다. `src/configs/app.config.ts:59`의 `usePageTab: true`로 활성화합니다.

### 화면 계층

```text
[Vue Router 층]  URL로 구분하는 큰 화면
   /login        로그인
   /             메인 ← 로그인 후 항상 여기
   /policy/...   약관

[탭 층]          메인 화면 안에서 관리하는 업무 화면
   대시보드 | 관리자 목록 | 접속 로그 | 상품 목록 ...
```

메인 화면이 탭 레이아웃을 그립니다.

```html
<!-- src/views/desktop/main/index.vue -->
<template v-if="appConfig.usePageTab">
  <component :is="fbLayoutTabPage"></component>
</template>
```

```html
<!-- src/components/desktop/layouts/layout/fb-layout-tab-page.vue (축약) -->
<fb-header></fb-header>
<fb-layout-lnb :menu-info="menuList"></fb-layout-lnb>   <!-- 왼쪽 메뉴 -->
<fb-page-tab :page-tab-list="pageTabList"></fb-page-tab> <!-- 탭 줄 -->

<main class="fb__layout__main">
  <template v-for="pageTab in nonOrderedTabList" :key="pageTab.key">
    <keep-alive>
      <fb-page-tab-content v-if="isActive(pageTab)" :tab="pageTab"></fb-page-tab-content>
    </keep-alive>
  </template>
</main>
```

`<keep-alive>`는 비활성 컴포넌트 인스턴스를 언마운트하지 않고 캐시하는 Vue 내장 컴포넌트입니다. 탭을 전환해도 각 화면의 상태(검색 조건, 입력값)가 유지됩니다.

### 탭 렌더링

```ts
// src/composables/layouts/layout/fb-page-tab-content.ts (축약)
const comp = router.getRoutes()
  .find((route) => route.name === newValue?.name) // 탭 이름과 같은 라우트 검색
  ?.meta?.component;                              // meta.component 꺼냄

const resultComp = await tabStore.getComponent(comp);
component.value = markRaw(resultComp.value);      // <component :is> 로 그림
```

라우트 정의는 URL 매핑과 탭 화면 등록을 함께 담당합니다. 탭 모드에서는 `middleware.vue`를 거치지 않고 `meta.component`를 바로 꺼냅니다.

### 탭 열기

```ts
// src/composables/use/use-page-tab-action.ts:160 (축약)
const goToTabPage = async (path, query) => {
  const isPass = await checkMenuAuth(path);           // ① 메뉴 권한 API 확인
  if (!isPass) return false;

  const targetRoute = routeResolve(path);             // ② 라우트 검색
  const hasTab = pageTabList.value.find((v) => v.path === targetRoute.path);

  if (hasTab) { toggleTab(hasTab); return; }          // ③ 이미 열린 탭이면 해당 탭으로

  if (pageTabLength.value >= tabLimitSize) {          // ④ 탭 10개 제한
    await appAlert.open(messages.t('alert.exceedTab'));
    return;
  }

  const newTab = await createTab(path, query);        // ⑤ 새 탭 생성
  pageTabList.value.push(newTab);
  toggleTab(newTab);
};
```

`toggleTab()`은 탭 목록을 `sessionStorage`에 저장합니다(`use-page-tab-action.ts:241`). 새로고침해도 열린 탭이 복원됩니다. 이 함수는 `router.push`를 호출하지 않으므로 코드상 탭을 바꿔도 주소창은 `/`에 머무릅니다(브라우저 동작은 미확인).

### 이동 방식

| 방법 | 쓰는 곳 | 사용 파일 수 |
|---|---|---|
| `usePageTabAction().goToTabPage()` | composable 안에서 이동 | `src/composables/views` 48개 |
| `<fb-link :to>` | 템플릿 안의 링크. 내부에서 `goToTabPage` 호출 | `src/views` 15개 |
| `router.push()` | 로그인 후 이동 등 탭 밖 이동 | `src/composables/views` 2개 |

```ts
// src/composables/views/manages/admins/list/index.ts:161
const handleEdit = (row: AdminsListItem) => {
  pageTabAction.goToTabPage({
    name: MANAGES_PAGE_NAMES['manages-admins-detail'], // path 아님, name
    params: {
      type: 'edit',                                    // :type 자리
      id: encodeURIComponent(row.adminIdEncrypt),      // :id 자리
    },
  });
};
```

```html
<fb-link :to="{ name: MANAGES_PAGE_NAMES['manages-admins-detail'], params: { type: 'write' } }">
  등록
</fb-link>
```

일반 `<router-link>`나 `router.push`로 업무 화면을 열면 가드에 걸려 메인으로 이동하거나, 탭이 아닌 방식으로 열려 탭 목록과 어긋납니다.

## 더 보기 {#l3-more}

- [페이지 탭](#lesson9): 탭 목록 저장과 검색 조건 복원
- [view와 composable](#lesson4): 탭으로 열리는 화면 파일 구조
