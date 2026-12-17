# 전체 구조
lead: 메타커머스 어드민은 운영자용 Vue 3 SSR 앱이며, 화면 하나는 라우트, view, composable, service, types 파일로 구성됩니다.

## 솔루션 구성 {#l1-parts}

메타커머스는 포비즈코리아의 쇼핑몰 솔루션입니다. 하나의 쇼핑몰은 세 부분으로 나뉩니다.

| 구성 요소 | 사용자 | 저장소 | 기술 |
|---|---|---|---|
| **admin**(이 저장소) | 쇼핑몰 운영자. 상품 등록, 주문 처리, 회원 관리 | `metacommerce-fe-admin` | Vue 3 + TypeScript |
| **store** | 쇼핑몰 고객. 상품 구매 | `metacommerce-fe-store` | Vue 3 + TypeScript |
| **BE** | admin과 store 양쪽에 데이터 제공 | 별도 Java Spring 저장소 | Java |

FE 개발자는 BE 코드를 고치지 않습니다. BE가 주는 API 명세는 **Swagger** 문서로 확인합니다. 저장소의 `.swagger-cache/` 폴더가 그 사본입니다([API 통신](#lesson5)).

### 솔루션과 고객사 프로젝트

| 종류 | 저장소 이름 | 역할 |
|---|---|---|
| 솔루션 | `metacommerce-fe-admin` | 모든 고객사가 공유하는 원본 |
| 고객사 프로젝트 | `<client>-metacommerce-fe-admin` | 솔루션을 물려받고 해당 고객사 전용 수정만 추가 |

고객사 A가 "주문 목록에 컬럼 하나 추가"를 요청하면 고객사 프로젝트만 고칩니다. 모든 고객사에 필요한 기능이면 솔루션을 고칩니다.

## 기술 스택 {#l1-stack}

HTML, CSS, JavaScript 외에 이 프로젝트가 사용하는 주요 의존성입니다. 버전은 `package.json`에서 확인할 수 있습니다.

| 도구 | 설명 | 이 프로젝트에서 맡는 일 |
|---|---|---|
| TypeScript | 정적 타입을 지원하는 JavaScript 상위 집합 | 모든 코드. API 응답 모양을 `*.types.ts`로 고정 |
| Vue 3 | UI 프레임워크 | `.vue` 파일 하나가 화면 조각 하나(template, script, style) |
| Composition API | Vue 3의 로직 작성 방식 | `ref`, `computed`, `watch`로 상태를 만들고 함수로 묶음([view와 composable](#lesson4)) |
| Vite | 빌드 도구와 개발 서버 | 코드 변경 즉시 반영, 배포용 번들 생성 |
| Express | Node.js 웹 서버 | `server.ts`. 페이지 요청을 받아 HTML 응답 |
| SSR | 서버 사이드 렌더링 | 서버에서 HTML을 미리 그림([SSR](#lesson2)) |
| Vue Router | URL과 화면 연결 | `src/router/routes/*-routes.ts`([라우터](#lesson3)) |
| Pinia | 전역 상태 저장소 | `src/stores/`의 `common`, `layout`, `pageTab` |
| vee-validate | 폼 검증 | 검색폼, 등록폼의 필수값 검사 |
| Element Plus 2.3.5 | UI 컴포넌트 라이브러리 | `fb-table` 내부에서 사용. 화면에서 직접 쓰는 경우는 적음 |
| vue-i18n | 다국어 | `src/i18n/ko`, `src/i18n/en`의 메시지 |
| dayjs | 날짜 처리 | 날짜 포맷, 기간 검색 |
| lodash-es | 유틸 함수 모음 | `cloneDeep` 등 |

패키지 매니저는 **pnpm**입니다(`package.json`의 `"packageManager": "pnpm@12.3.4"`).

```bash
pnpm run dev     # 개발 서버 시작
pnpm run build   # 배포용 빌드
```

## 요청 처리 순서 {#l1-flow}

자세한 내용은 [SSR](#lesson2)을 참고합니다.

1. 브라우저가 페이지를 요청합니다.
2. `server.ts`(Express)가 요청을 받습니다.
3. `src/entry-server.ts`의 `render()`가 Vue 앱을 서버에서 실행해 HTML 문자열을 만듭니다.
4. 서버는 HTML과 Pinia 상태(`__pinia_state__`)를 `index.html`에 끼워 응답합니다.
5. 브라우저에서 `src/entry-client.ts`가 실행되어 이미 그려진 HTML에 클릭 등 동작을 연결합니다. 이 단계를 **hydration** 이라고 합니다.

API 주소는 실행 위치에 따라 다릅니다(`src/libraries/network.ts:135-153`).

| 실행 위치 | API 주소 | 근거 |
|---|---|---|
| 서버(SSR) | `VITE_INTERNAL_API_DOMAIN`(예: `http://be-admin-api-dev:8282`) | `.env/.env.development` |
| 브라우저 | `/api` | `src/configs/app.config.ts:76` |

:::note `/api` 경로의 BE 연결
브라우저의 `/api/...` 요청이 BE까지 가는 경로는 이 저장소에 없습니다. `server.ts`와 `vite.config.ts` 모두 `/api` 프록시가 없습니다. nginx 같은 외부 리버스 프록시가 처리하는 것으로 추정합니다(미확인). 어드민을 열고 DevTools Network 탭에서 `/api/`로 시작하는 요청으로 확인합니다.
:::

## 폴더 구조 {#l1-folders}

`src/` 아래에서 자주 여는 폴더입니다.

| 폴더 | 내용 |
|---|---|
| `router/routes/` | 도메인별 URL 정의. `goods-routes.ts`, `orders-routes.ts` 등 18개 |
| `views/desktop/` | 화면 `.vue` 파일. 템플릿과 composable 호출만 포함 |
| `composables/views/` | 화면별 로직. `views/`와 같은 폴더 구조 |
| `services/` | API 호출 클래스와 `*.types.ts` 타입 |
| `components/desktop/` | 공용 `fb-*` 컴포넌트. 버튼, 인풋, 테이블 |
| `composables/use/` | 여러 화면이 함께 쓰는 기능. `use-app-alert`, `use-modal` |
| `stores/` | Pinia 전역 상태 |
| `utils/` | 날짜, 가격, 문자열 함수 |
| `configs/`, `constants/` | 설정값, 상수 |

도메인 폴더 이름은 다음과 같습니다. `goods`(상품), `orders`(주문), `customers`(회원), `promotions`(쿠폰, 프로모션), `displays`(전시), `adjustments`(정산), `manages`(관리자 설정) 등입니다. `views/`, `composables/views/`, `services/`가 모두 이 도메인 이름으로 폴더를 나눕니다.

## 접속로그 화면 예제 {#l1-example}

메뉴 관리자 설정 > 관리자 로그 > 접속 로그 화면은 아래 파일로 이루어집니다. 업무 화면은 URL 이동이 아니라 메인 화면 안의 **탭**으로 열립니다. 탭이 화면을 찾는 과정은 [라우터](#lesson3)에서 확인할 수 있습니다.

```text
manages-routes.ts          화면 등록 (이름, 제목, 권한 코드, 화면 파일)
   ↓
탭 레이아웃                 meta.component.index 를 꺼내 탭 안에 그림 ([라우터](#lesson3))
   ↓
logins/index.vue           템플릿만 있음 (검색폼 + 테이블)
   ↓
composables/.../logins     로직 전부 (검색, 조회, 페이지 이동)
   ↓
log-logins.ts              API 호출 (FBService 상속)
   ↓
log-logins.types.ts        요청, 응답 타입
```

### 라우트

```ts
// src/router/routes/manages-routes.ts:93-99
{
  path: 'logins',
  name: MANAGES_PAGE_NAMES['manages-adminLog-logins'],
  component: () => import(`../../views/${deviceType}/middleware.vue`),
  meta: {
    component: {
      index: () => import(`../../views/${deviceType}/manages/admin-log/logins/index.vue`),
    },
```

`component`에는 실제 화면이 아닌 `middleware.vue`가 들어갑니다. 실제 화면은 `meta.component.index`에 있습니다. `middleware.vue`는 URL로 직접 렌더링할 때 `meta.component.index`를 꺼내 그리는 중계 파일입니다(`src/composables/views/middleware.ts`).

`*-routes.ts` 파일은 누가 import 하지 않아도 자동으로 등록됩니다. `src/router/routes/index.ts`가 `import.meta.glob('./**/*-routes.ts')`로 이름이 `-routes.ts`로 끝나는 파일을 모두 모읍니다.

### view

`src/views/desktop/manages/admin-log/logins/index.vue`의 `<script setup>`은 두 가지만 합니다.

1. `fb-*` 컴포넌트를 import 합니다.
2. composable을 호출해 필요한 값을 꺼냅니다.

```ts
const { fetches, columns, logList, handleSubmit, ... } = AdminLoginLogsListComposable();
```

### composable

`src/composables/views/manages/admin-log/logins/index.ts`(약 500줄)에 화면 로직이 있습니다. `#region` 주석으로 구역이 나뉩니다.

| 구역 | 하는 일 |
|---|---|
| `ref, reactive` | 목록 데이터, 페이지네이션 상태 |
| `fetches` | API별 로딩 상태. `wait` → `ing` → `success` 또는 `error` |
| `form` | 검색폼 필드와 검증 규칙 |
| `table` | 컬럼 정의. `label`, `field`, `formatter` |
| `api` | `fetchPages`, `fetchLogList` |
| `init` | `onMounted`에서 실행하는 초기화 순서 |

### service와 types

```ts
// src/services/manages/log-logins.ts
export default class ManagesLogLoginsService extends FBService {
  private readonly baseUrl = '/manages';

  public async getLoginLogs(payload, options) {
    const result = await this.request<GetLoginLogsResponse>({
      method: 'get',
      url: `${this.baseUrl}/log-logins`,
      ...
```

모든 서비스는 `FBService`(`src/services/service.ts`)를 상속합니다. 쿠키 전달, 에러 처리, 세션 만료 처리를 `FBService`가 맡습니다. 서비스 파일과 타입 파일은 항상 한 쌍입니다(`log-logins.ts` + `log-logins.types.ts`). 자세한 내용은 [API 통신](#lesson5)을 참고합니다.

## 주요 패턴 {#l1-patterns}

| 패턴 | 내용 | 문서 |
|---|---|---|
| 선택지를 BE에서 받음 | 검색 조건 드롭다운의 선택지(아이디, 관리자명, IP)를 코드에 적지 않고 `getPages()` API로 받습니다. 응답의 `detailFilterEnumList`가 선택지 목록입니다 | [API 통신](#lesson5) |
| 쿼리를 탭에서 읽음 | 검색 조건 복원 시 `route.query`가 아닌 `tabStore.activePageTab.query`를 읽습니다. 업무 화면이 탭으로 열리기 때문입니다 | [페이지 탭](#lesson9) |

## 더 보기 {#l1-more}

- [SSR](#lesson2): 서버 렌더링과 hydration 순서
- [라우터](#lesson3): 라우트 정의, 내비게이션 가드, 페이지 탭
- [API 통신](#lesson5): service와 types 파일 작성
