# 페이지 탭
lead: 페이지 탭은 `pageTab` 스토어의 탭 배열과 sessionStorage로 유지되고, 화면 간 검색 조건은 탭의 query에 짧은 키로 전달합니다.

## 탭 데이터 {#l9-data}

탭 하나는 `PageTabList` 객체입니다.

```ts src/types/pageTab.types.ts:11-26
export interface PageTabList {
  key: string;
  active: boolean;
  title: string;
  name: RouteRecordName | null | undefined;
  path: RouteRecordRaw['path'];
  query: _RouteLocationBase['query'] | LocationQueryRaw;
  params: RouteParams;
  pageCode: RouteMeta['pageCode'];
  isComponentsLoaded?: boolean;
  savedPosition: {
    behavior?: ScrollOptions['behavior'];
    top: number;
    left: number;
  } | null;
}
```

| 필드 | 설명 |
|---|---|
| `key` | 탭 식별자. 생성 시 uuid. 값이 바뀌면 화면 컴포넌트가 다시 마운트 |
| `title` | 탭 제목. 라우트 `meta.pageTitle` |
| `name`, `path`, `params`, `query` | 라우트 정보. 화면이 읽는 파라미터와 검색 조건 |
| `pageCode` | 메뉴 권한 코드. 라우트 `meta.pageCode` |
| `savedPosition` | 탭을 떠날 때 저장한 스크롤 위치 |

## 탭 저장 {#l9-storage}

`pageTabList`의 0번은 항상 대시보드 탭입니다. 탭 목록은 sessionStorage `tabList` 키에 JSON으로 저장합니다.

```ts src/stores/pageTab.ts:20-54 (축약)
const saveTabStorage = () => {
  if (typeof window !== 'object' || !window?.sessionStorage) return null;

  window?.sessionStorage.setItem('tabList', JSON.stringify(pageTabList.value));
};

const getTabStorage = () => {
  // ...
  const tabList = window?.sessionStorage.getItem('tabList');

  if (tabList) {
    return JSON.parse(tabList) as PageTabList[];
  } else {
    pageTabDashboard.active = true;
    return [pageTabDashboard];
  }
};

const applyStorageTabList = () => {
  const tabList = getTabStorage();

  // 레이아웃이 붙든 배열 참조 유지용 in-place 교체
  if (tabList) {
    pageTabList.value.splice(0, pageTabList.value.length, ...tabList);
  }
};
```

| 시점 | 함수 | 위치 |
|---|---|---|
| 탭 전환, 탭 삭제 | `saveTabStorage` | `use-page-tab-action.ts:241, 261` |
| 탭 순서 변경(드래그) | `saveTabStorage` | `fb-layout.ts:136` |
| 라우트 이동 확정 | `applyStorageTabList` | `src/main.ts:108`(`router.beforeResolve`) |
| 앱 마운트 | `applyStorageTabList` | `src/composables/app.ts:117` |
| 로그인 화면 진입 | `clearTabStorage` | `src/composables/views/sp/login/index.ts:26` |

sessionStorage는 브라우저 탭 단위 저장소입니다. 같은 브라우저의 다른 창에서 어드민을 열면 탭 목록을 공유하지 않습니다.

## 탭 이동 API {#l9-actions}

탭 조작 함수는 `usePageTabAction()`이 반환합니다(`src/composables/use/use-page-tab-action.ts`).

| 함수 | 동작 |
|---|---|
| `goToTabPage(route, query?)` | 권한 확인 후 새 탭을 열거나 기존 탭으로 전환 |
| `replaceTab(route, query?)` | 현재 탭 자리를 다른 화면 또는 다른 query로 교체 |
| `toggleTab(tab)` | 활성 탭 변경. 스크롤 위치 저장, sessionStorage 저장, 관리자 정보 재조회 |
| `reloadTab()` | 활성 탭의 `key`를 새로 발급해 화면 재마운트 |
| `saveTab(id?, params?)` | 저장 완료 확인 창. 확인 시 탭 닫기, 취소 시 수정 화면 전환 또는 재마운트 |
| `closeTab()` | 취소 확인 창 후 활성 탭 닫기 |
| `deleteActiveTab()` | 확인 창 없이 활성 탭 닫기 |
| `deleteTab(tab)` | 지정 탭 닫기. 활성 탭이면 왼쪽 탭으로 전환 |
| `deleteAllTab()` | 확인 창 후 대시보드를 제외한 탭 전체 닫기 |
| `getPath(route)` | 라우트 이름과 params로 경로 문자열 생성 |

### goToTabPage 분기

```ts src/composables/use/use-page-tab-action.ts:193-222 (축약)
// [STEP - 0] 동일 탭이 존재하고 query를 요청한 경우
if (hasTab && Object.keys(targetRoute.query).length) {
  emitter.emit('pageLoadingStart');
  replaceTab(hasTab, targetRoute.query);
  return;
}
// [STEP - 1] 동일 탭이 이미 존재하는 경우
if (hasTab) {
  toggleTab(hasTab);
  return;
}

// [STEP - 2] 신규 탭인 경우
if (pageTabLength.value >= tabLimitSize) {
  await appAlert.open(messages.t('alert.exceedTab'));
  return;
}
const newTab = await createTab(path, query);
// ...
// [STEP - 3] 없는 경로
await appAlert.open(messages.t('alert.noDirectory'));
```

| 조건 | 동작 |
|---|---|
| 같은 경로의 탭이 있고 route 객체에 `query`가 있음 | 기존 탭을 새 query로 교체 |
| 같은 경로의 탭이 있음 | 기존 탭으로 전환 |
| 대시보드를 제외한 탭이 10개 | `alert.exceedTab` 알림 후 중단 |
| 새 경로 | 새 탭 생성 후 전환 |

STEP 0은 첫 번째 인자 route 객체 안의 `query`만 확인합니다. 기존 탭의 검색 조건을 바꾸려면 `goToTabPage({ name, query })` 형식으로 호출합니다.

### replaceTab

```ts src/composables/use/use-page-tab-action.ts:353-378 (축약)
const replaceTab = async (routeInfo: RouteLocationRaw, query?: LocationQueryRaw) => {
  const isPass = await checkMenuAuth(routeInfo);
  if (!isPass) return false;

  const noticeInfo = hasNotice();
  const getRoute = routeResolve(routeInfo);
  const isTargetNotice = getRoute.name && noticeInfo.noticeName.includes(getRoute.name);
  const targetPageIndex = findReplaceTargetIndex(routeInfo, getRoute.name);

  if (isTargetNotice || targetPageIndex > 0) {
    const getReplaceTab = await createTab(routeInfo, query);
    if (getReplaceTab) {
      const tabIndex = isTargetNotice ? noticeInfo.noticeIndex : targetPageIndex;
      pageTabList.value[tabIndex] = {
        ...getReplaceTab,
        isComponentsLoaded: true,
      };

      toggleTab(pageTabList.value[tabIndex]);
    } else {
      goToTabPage(routeInfo, query);
    }
  } else {
    goToTabPage(routeInfo, query);
  }
};
```

`createTab`은 매번 새 uuid로 `key`를 만듭니다. 탭 콘텐츠는 `key`별 `<keep-alive>`로 감싸져 있으므로, `key`가 바뀐 탭은 기존 인스턴스를 버리고 다시 마운트됩니다. 다시 마운트된 화면은 `onMounted`에서 새 query를 읽습니다.

## 쿼리 키 {#l9-query}

목록 화면 67개가 `exposeQuery*` 함수로 자기 화면의 query 규격을 공개합니다. query 키는 2~3자 약어(`dfe`, `sd` 등)입니다.

```ts src/composables/views/promotions/coupon/list/index.ts:1028-1064 (축약)
/** 검색쿼리 키 */
const QUERY_KEYS = {
  detailFilterEnum: 'dfe',
  detailFilterValue: 'dfv',
  dateFilterEnum: 'dtf',
  startDatetimeFilter: 'sd',
  endDatetimeFilter: 'ed',
  sortFilterEnum: 'sfe',
  deviceType: 'dt',
  discountType: 'dct',
  issueType: 'it',
  useType: 'ut',
} as const;

const QUERY_VALUES = {
  detailFilterEnum: {
    ...DETAIL_FILTER_CODES,
  },
  // ...
  useTypeEnumList: {
    ...COUPON_USE_TYPE_CODES,
  },
} as const;
```

| 반환값 | 설명 |
|---|---|
| `QUERY_KEYS` | 폼 필드 이름과 query 약어 키의 매핑 |
| `QUERY_VALUES` | 각 필드에 넣을 수 있는 코드 상수 |
| `createQuery(values)` | 필드 이름 기준 객체를 약어 키 query 객체로 변환 |
| `parseQuery(query)` | 약어 키 query 객체를 필드 이름 기준 객체로 변환 |

### 다른 화면에서 조건 전달

`createQuery`는 다른 화면이 목록 화면을 특정 조건으로 열 때 사용합니다. 호출 위치는 대시보드, 헤더 통합검색, 상품 등록 화면입니다.

```ts src/composables/layouts/header/fb-header-search.ts:148-168 (축약)
} else if (searchType.value.code === 'goodsCode') {
  const pageName = isAdminUser.value
    ? GOODS_PAGE_NAMES['goods-list-all']
    : SELLER_ONLY_NAMES['seller-goods-manage-list'];
  const value = goodsQuery.QUERY_VALUES;

  const queries = goodsQuery.createQuery({
    detailFilterEnum: value.detailFilterEnum.CODE,
    detailFilterValue: itemSearchKeyword.value,
  });
  // ...
  pageTabAction.replaceTab({
    name: pageName,
    query: queries,
  });
```

```ts src/composables/views/dashboard/index.ts:171-183
const getOrderLink = (type: OrderLinkType) => {
  const orderRouteName = ORDER_PAGE_NAMES['orders-manages-list'];
  switch (type) {
    case 'depositComplete': {
      return {
        name: orderRouteName,
        query: orderQuery.createQuery({
          normalStatus: [orderQuery.QUERY_VALUES.normalStatusEnum.DEPOSIT_COMPLETE],
          startDatetimeFilter: null,
          endDatetimeFilter: null,
        }),
      };
    }
```

대시보드는 이 객체를 `<fb-link :to>`에 전달하고, `fb-link`가 `goToTabPage`를 호출합니다. 조건을 전달할 때는 대상 화면의 `exposeQuery*`를 사용해야 키 이름이 일치합니다.

### 목록 화면에서 조건 복원

목록 화면은 마운트 시 활성 탭의 query를 `parseQuery`로 변환해 검색폼에 채웁니다.

1. `fetchPages()`로 선택지를 조회합니다.
2. `initSearchForm()`으로 검색폼을 기본값으로 초기화합니다.
3. `initSearchQuery()`가 `parseQuery(tabStore.activePageTab.query)` 결과를 검색폼에 덮어씁니다.
4. `initSearchParams()`로 조회 파라미터를 만듭니다.
5. 목록을 조회합니다.

검색 버튼으로 실행한 조건은 탭 query에 저장하지 않습니다. 목록 화면의 `onValidSuccess`는 조회 파라미터만 갱신합니다. 새로고침하면 탭을 처음 열 때의 query가 다시 적용됩니다(추정).

## 상세 화면 파라미터 {#l9-params}

상세 화면은 `useRouteParams()`로 활성 탭의 params를 읽습니다. 탭 모드에서는 `useRoute().params`가 메인 화면(`/`)의 값이므로 사용하지 않습니다.

```ts src/composables/use/use-route-params.ts:11-18
const params = ref<RouteParams>();
if (appConfig.usePageTab && route.name === MAIN_PAGE_NAMES['main']) {
  params.value = tabStore.activePageTab?.params;
} else {
  params.value = route.params;
}

return params;
```

```ts src/composables/views/promotions/coupon/detail/index.ts:132-147
const routeParams = useRouteParams();
const couponId = computed(() => {
  const id = routeParams.value?.id?.toString() ?? null;

  return id !== null ? Number(id) : null;
});

const pageType = computed(() => {
  const type = routeParams.value?.type ?? ['write'];

  return Array.isArray(type) ? type[0] : type;
});

const isEditPage = computed(() => !!couponId.value && pageType.value === 'edit');

const isCopyPage = computed(() => !!couponId.value && pageType.value === 'write');
```

라우트 경로 `':type(write|edit)+/:id?'`의 `+`는 반복 가능 파라미터이므로 `type`이 배열로 전달됩니다. `Array.isArray` 분기는 이 형식을 처리합니다. 같은 파일에 `useRouteQuery()`, `usePageCode()`도 있으며 활성 탭의 query와 메뉴 코드를 반환합니다.

## 스크롤 복원 {#l9-scroll}

`toggleTab`은 탭을 떠나기 전에 `window.scrollY`를 `savedPosition`에 저장합니다. `usePageTabScroll()`을 호출한 화면은 탭으로 돌아올 때 저장된 위치로 이동합니다.

```ts src/composables/use/use-page-tab-scroll.ts:4-17
export default function usePageTabScroll() {
  const tabStore = usePageTabStore();
  const activeTab = computed(() => tabStore.activePageTab);

  onActivated(() => {
    if (activeTab.value?.savedPosition) {
      const { savedPosition } = activeTab.value;

      nextTick(() => {
        window.scrollTo(savedPosition);
      });
    }
  });
}
```

현재 `usePageTabScroll()`은 상품 관리 화면 16곳에서만 호출합니다.

## 제한 사항 {#l9-limits}

| 항목 | 값 | 근거 |
|---|---|---|
| 최대 탭 수 | 대시보드 제외 10개 | `use-page-tab-action.ts:55` `tabLimitSize` |
| 초과 시 메시지 | `alert.exceedTab` | `src/i18n/ko/messages.ts:69` |
| 저장소 키 | `tabList` | `src/stores/pageTab.ts:23` |
| 탭 제목 | 라우트 `meta.pageTitle` | `use-page-tab-action.ts:113` |

## 더 보기 {#l9-more}

- [라우터](#lesson3): 라우트 정의와 탭 렌더링 구조
- [테이블과 엑셀](#lesson8): 검색 조건으로 조회하는 목록과 페이지네이션
- [폼과 검증](#lesson7): 저장 후 `saveTab` 처리
