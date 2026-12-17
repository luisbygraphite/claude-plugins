# 상태 관리
lead: 화면의 API 요청 상태는 `createFetches`로 키별로 관리하고, 앱 전역 상태는 Pinia setup store 3개(`common`, `layout`, `pageTab`)에 둡니다.

## 상태 범위 {#l6-scope}

| 범위 | 저장 위치 | 예 |
|---|---|---|
| 화면 지역 상태 | composable 안의 `ref`, `reactive` | 목록 데이터, 검색 조건 |
| 요청 상태 | composable 안의 `createFetches` 객체 | `pages`, `list` 요청의 진행 여부 |
| 전역 상태 | Pinia 스토어 | 로그인 관리자 정보, 메뉴, 열린 탭 목록 |
| 화면 간 이벤트 | mitt 이벤트 버스 | 페이지 로딩 표시 시작, 완료 |

화면 하나에서만 쓰는 값은 composable에 두고, 여러 화면과 레이아웃이 함께 읽는 값만 Pinia 스토어에 둡니다.

## fetches {#l6-fetches}

`fetches`는 요청 키마다 `'wait' | 'ing' | 'success' | 'error'` 중 하나의 상태를 저장하는 객체입니다. `src/composables` 아래 248개 파일이 사용합니다(`createFetches(` 검색 기준).

```ts src/composables/common/network-actions.ts:13-18
// #region fetch & process
type FetchState = 'wait' | 'success' | 'ing' | 'error';
type ProcessState = 'wait' | 'success' | 'ing' | 'error';

type Fetches<T extends string | number> = Record<T, FetchState>;
type Processes<T extends string | number> = Record<T, ProcessState>;
```

화면 composable은 요청 키 목록을 타입으로 선언하고, `reactive`로 감싼 초기 상태를 `createFetches`에 전달합니다.

```ts src/composables/views/manages/admin-log/logins/index.ts (축약)
type FetchKey = 'pages' | 'list';
type Fetches = Record<FetchKey, FetchState>;

const { createFetches } = fbNetworkActionsComposable();

const fetches = createFetches(
  reactive<Fetches>({
    pages: 'wait',
    list: 'wait',
  }),
);
```

`createFetches`는 상태 객체를 반응형으로 만들지 않습니다. 첫 번째 인자를 `reactive`로 감싸야 템플릿이 상태 변경에 반응합니다.

### 주요 메서드

| 메서드 | 동작 |
|---|---|
| `start(key)` | 상태를 `'ing'`으로 변경. 이미 `'ing'`이면 `FetchesError` 발생 |
| `startForce(key)` | 진행 중이어도 `'ing'`으로 변경 |
| `success(key)`, `error(key)`, `wait(key)` | 상태 변경 |
| `isWait(key)`, `isIng(key)`, `isSuccess(key)`, `isError(key)` | 상태 판정 |
| `checkError(error)` | catch한 에러의 처리 대상 여부와 표시 메시지 반환 |
| `setData(key, data)`, `getData(key)` | 키별 부가 데이터 저장 |

같은 API 형태의 `createProcesses`는 저장, 삭제 같은 처리 작업 상태에 사용합니다(5개 파일). 예외 클래스는 `ProcessError`입니다.

### 요청 함수 작성 형식

모든 요청 함수는 같은 형식을 사용합니다.

```ts src/composables/views/manages/admin-log/logins/index.ts:239-258
const fetchPages = async () => {
  try {
    fetches.start('pages');

    pageInfo.value = await pageService.getPages();

    fetches.success('pages');
  } catch (error) {
    const { isError, message } = fetches.checkError(error);

    if (!isError) return;

    console.error('fetchPages has error', error);
    fetches.error('pages');

    if (message) {
      await appAlert.open(message);
    }
  }
};
```

1. `fetches.start(key)`로 진행 상태를 기록합니다.
2. service 메서드를 호출합니다.
3. 성공하면 `fetches.success(key)`를 호출합니다.
4. 실패하면 `fetches.checkError(error)`로 처리 대상인지 판정합니다.
5. 처리 대상이면 `fetches.error(key)`를 호출하고 `message`를 알림으로 표시합니다.

## checkError {#l6-checkerror}

`checkError`는 에러 종류와 코드에 따라 `isError`와 `message`를 결정합니다(`src/composables/common/network-actions.ts:47-163`). `isError: false`인 에러는 화면에서 무시합니다.

| 에러 | 조건 | `isError` | `message` |
|---|---|---|---|
| `FBServiceError` | 요청 중 화면 이동(`CanceledByRouterChanged`) | `false` | 없음 |
| `NetworkError` | 중복 요청 차단(`ING`), 요청 취소(`CANCEL`) | `false` | 없음 |
| `NetworkError` | HTTP 403, 세션 만료 | `false` | 없음. `FBService`가 로그인 화면으로 이동 |
| `NetworkError` | 그 외 | `true` | `alert.networkError` |
| `ServiceError` | 세션 만료, 권한 확인 결과 `TRUE` | `false` | 없음 |
| `ServiceError` | 권한 없음(`AUTHORITY_MENU_RESULT.NONE`, `FALSE`) | `true` | `alert.authorityNone`, `alert.authorityFalse` 등 |
| `ServiceError` | 공통 예외 코드(`EXCEPTION_VALIDATION` 등 7종) | `true` | `alert.systemError` |
| `ServiceError` | 그 외 도메인 코드 | `true` | BE 응답 `message`. `unhandledServiceError`에 원본 에러 포함 |
| 기타 | `FetchesError` 등 | `true` | 없음 |

도메인 에러 코드별로 다른 문구를 표시하려면 `unhandledServiceError.errorCode`를 비교합니다.

```ts src/composables/views/manages/admins/detail/index.ts:662-676 (축약)
const { isError, message, unhandledServiceError } = fetches.checkError<PostAdminErrorCode>(error);

if (!isError) return;

fetches.error('postAdmin');

if (message && !unhandledServiceError) {
  await appAlert.open(message);
}

if (unhandledServiceError?.errorCode === 'ADMIN.ADD_ADMIN.EXIST_LOGIN_ID') {
  await appAlert.open(messages.t('alert.008'));
}
```

## 템플릿 연결 {#l6-template}

`fetches`의 판정 메서드를 레이아웃과 테이블의 로딩 props에 연결합니다.

```html src/views/desktop/manages/admin-log/logins/index.vue:2-7
<component
  :is="fbLayout"
  :is-loading="fetches.isWait('pages') || fetches.isIng('pages')"
  :is-success="fetches.isSuccess('pages')"
  :is-error="fetches.isError('pages')"
>
```

```html src/views/desktop/manages/admin-log/logins/index.vue:121-128
<fb-table
  :columns="columns"
  :data="logList"
  :common-option="tableOption"
  :pagination="pagination"
  :is-loading="fetches.isIng('list')"
  @move-page="handleMovePage"
></fb-table>
```

| 컴포넌트 | prop | 동작 |
|---|---|---|
| `fb-layout` | `is-loading` | 값 변경 시 `pageLoadingStart`, `pageLoadingComplete` 이벤트 발생 |
| `fb-layout` | `is-success` | `true`일 때만 화면 본문 렌더링 |
| `fb-layout` | `is-error` | `<fb-error>` 표시. 재시도 버튼은 `reloadTab()` 호출 |
| `fb-table` | `is-loading` | 테이블 로딩 클래스 적용, 페이지 이동 비활성화 |

`fb-layout` 기본값은 `isLoading: false`, `isSuccess: true`, `isError: false`입니다(`src/composables/layouts/layout/fb-layout.ts:24-39`). 저장 버튼은 `disabled: fetches.isIng('postAdmin') || fetches.isIng('putAdmin')` 형식으로 중복 제출을 막습니다.

## Pinia 스토어 {#l6-stores}

스토어는 3개이며 모두 setup store(`defineStore(id, () => { ... })`) 형식입니다.

| 스토어 | 상태 | 주요 함수 |
|---|---|---|
| `common` | `device`, `isOneTemplate`, `lang` | `setDevice`, `setIsOneTemplate` |
| `layout` | `layoutInfo`(`menuList`, `storeDomain`), `adminInfo`, `appAlert`, `appConfirm`, `bulkStatus` | `getAdminInfo`, `getLayoutInfo`, `checkMenuAuth`, `getMenuAuth` |
| `pageTab` | `pageTabList`, `activePageTab`(computed) | `saveTabStorage`, `applyStorageTabList`, `getComponent`, `saveScrollPositionToCurrentTab` |

```ts src/stores/layout.ts:24-48 (축약)
export const useLayoutStore = (
  store?: Pinia,
  forbizVueContext?: ForbizVueContext,
  forbizServerContext?: ForbizServerContext,
) => {
  return defineStore('layout', () => {
    const layoutService = new SystemsLayoutService(forbizVueContext, forbizServerContext);
    const appAlert = ref<ReturnType<typeof useAppAlert>>();
    const appConfirm = ref<ReturnType<typeof useAppConfirm>>();

    const layoutInfo = ref<LayoutInfo>({
      menuList: [],
      storeDomain: '',
    });
    const adminInfo = ref<AdminInfo>({
      loginYn: false,
      bookmarkList: [],
      admin: null,
      notice: null,
    });
    // ...
  })(store);
};
```

### 스토어 생성 함수

`layout`과 `pageTab`은 `defineStore`를 함수로 한 번 감싸 `(store?, forbizVueContext?)`를 받습니다. `common`은 감싸지 않습니다.

이 형식이 필요한 이유는 스토어를 컴포넌트 밖에서 생성하기 때문입니다.

1. `createApp()`은 요청마다 Pinia와 router 인스턴스를 새로 만듭니다(`src/main.ts:28-35`).
2. 라우터 가드 등록 시점(`src/router/index.ts:40`)은 `app.use(pinia)` 이전이므로 inject를 사용할 수 없습니다.
3. 그래서 생성한 Pinia와 router를 인자로 직접 전달합니다.

Pinia는 인스턴스 하나에서 setup 함수를 처음 호출할 때 한 번만 실행합니다. 첫 호출에 전달한 `forbizVueContext`가 스토어에 고정되고, 이후 컴포넌트에서 인자 없이 호출한 `useLayoutStore()`는 같은 스토어를 반환합니다.

### layout 스토어

`getAdminInfo()`는 로그인 관리자 정보를 조회해 `adminInfo`에 저장합니다. 호출 위치는 다음과 같습니다.

| 위치 | 시점 |
|---|---|
| `src/router/index.ts:45` | 모든 라우트 이동 직전(내비게이션 가드) |
| `src/composables/layouts/layout/fb-layout.ts:166-169` | SSR 렌더링(`onServerPrefetch`) |
| `src/composables/layouts/layout/fb-layout.ts:174` | 브라우저에서 `admin` 정보가 없을 때 |
| `src/composables/use/use-page-tab-action.ts:245-247` | 탭 전환 시 |

`checkMenuAuth({ menuEnum, method })`는 메뉴 코드와 HTTP 메서드로 권한을 판정합니다. 권한이 없으면 `RestrictedPermissions` 코드의 `ServiceError`를 발생시킵니다.

| 메서드 | 확인 필드 |
|---|---|
| `GET` | `readAuthYn` |
| `POST`, `PUT`, `PATCH` | `writeAuthYn` |
| `DELETE` | `deleteAuthYn` |
| `DOWNLOAD` | `downloadAuthYn` |

전역 알림 함수 `appAlert`, `appConfirm`은 화면 composable의 `viewInit()`이 `onMounted`에서 스토어에 주입합니다(`src/composables/common/view-init.ts:12-15`).

### storeToRefs

스토어 상태를 구조 분해하면 반응성이 끊깁니다. 구조 분해가 필요하면 `storeToRefs`를 사용합니다(3개 파일).

```ts src/composables/use/use-device.ts:1-21
import { computed } from 'vue';
import { storeToRefs } from 'pinia';
import { useCommonStore } from '@/stores/common';
import { DEVICE } from '@/constants/device-constants';

export default function useDevice() {
  const commonStore = useCommonStore();
  const { device, isOneTemplate: isOneTemplateType } = storeToRefs(commonStore);

  const isDesktop = computed(() => device.value === DEVICE.DESKTOP);
  const isMobile = computed(() => !isDesktop.value);

  const isOneTemplate = computed(() => isOneTemplateType.value);

  return {
    device,
    isDesktop,
    isMobile,
    isOneTemplate,
  };
}
```

## 이벤트 버스 {#l6-emitter}

`src/plugins/fb-emitter.ts`는 mitt 인스턴스를 앱에 provide합니다. 컴포넌트는 `useEmitter()`로 꺼내 사용합니다.

```ts src/plugins/fb-emitter.ts:4-31 (축약)
type Events = {
  pageLoadingStart: any;
  pageLoadingComplete: any;
  uploadFiles: any;
};

const PROVIDE_KEY = 'emitter';

const createEmitter = () => {
  const emitter: Emitter = mitt<Events>();

  return {
    emitter,
    emitterPlugin: {
      install(app: App) {
        app.provide(PROVIDE_KEY, emitter);
      },
    },
  };
};
```

| 이벤트 | 발생 위치 | 수신 위치 |
|---|---|---|
| `pageLoadingStart` | `src/main.ts:98`(`router.beforeEach`), `fb-layout.vue:37`, `use-page-tab-action.ts:195, 213` | `src/composables/layouts/fb-page-progress.ts:17` |
| `pageLoadingComplete` | `src/main.ts:104`(`beforeResolve`), `fb-layout.vue:39` | `src/composables/layouts/fb-page-progress.ts:18` |
| `uploadFiles` | `src/composables/use/file/use-upload-files.ts:44, 58, 73` | `src/composables/views/goods/write/single/index.ts:906` |

## SSR 상태 전달 {#l6-ssr}

서버에서 채운 스토어 상태는 HTML에 JSON으로 포함되어 브라우저로 전달됩니다. setup store에서 `return` 한 ref만 전달 대상입니다.

| 단계 | 위치 |
|---|---|
| Pinia 생성 | `src/main.ts:33` |
| 서버 직렬화 | `src/entry-server.ts:42` |
| HTML 삽입 | `server.ts:199` |
| 자리표시자 | `index.html:13` |
| 브라우저 복원 | `src/main.ts:41-54` |

자세한 순서는 [SSR](#lesson2)을 참고합니다.

## 더 보기 {#l6-more}

- [폼과 검증](#lesson7): 저장 요청 전 폼 검증과 저장 후 탭 처리
- [페이지 탭](#lesson9): `pageTab` 스토어의 탭 목록 저장 구조
- [API 통신](#lesson5): `checkError`가 판정하는 `NetworkError`, `ServiceError`
