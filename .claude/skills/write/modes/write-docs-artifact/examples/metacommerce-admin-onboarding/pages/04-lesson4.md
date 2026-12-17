# view와 composable
lead: `.vue` 파일은 템플릿과 composable 호출만 담고, 상태와 로직은 같은 경로의 `.ts` composable에 둡니다.


## Vue 기본 문법 {#l4-basics}

### SFC 구조
```html
<template>
  <!-- ① 화면 모양 (HTML + Vue 문법) -->
  <button @click="count++">{{ count }}번 클릭</button>
</template>

<script setup lang="ts">
  // ② 로직 (TypeScript)
  import { ref } from 'vue';
  const count = ref(0);
</script>

<style lang="scss" scoped>
  /* ③ 스타일. scoped = 이 파일 안에만 적용 */
  button { color: blue; }
</style>
```

`<script setup>` 안에서 만든 변수는 `<template>`에서 바로 씁니다.

### 반응성
일반 변수의 변경은 렌더링에 반영되지 않습니다. `ref`, `reactive`로 선언한 반응형 상태(reactive state)가 변경되면 해당 상태를 참조하는 컴포넌트가 다시 렌더링됩니다.

| 도구 | 용도 | 예시 |
|---|---|---|
| `ref` | 단일 값 반응형 상태 | `const count = ref(0)` → 읽고 쓸 때 `count.value` |
| `reactive` | 객체 반응형 상태 | `const page = reactive({ page: 1, size: 50 })` → `page.page` |
| `computed` | 반응형 상태에서 파생된 캐시 값 | `const double = computed(() => count.value * 2)` |
| `watch` | 반응형 상태 변경 시 실행할 콜백 등록 | `watch(count, (newValue) => console.log(newValue))` |

```ts
import { ref, reactive, computed, watch } from 'vue';

const count = ref(0);
count.value++;                       // script 안에서는 .value 필요
// template 안에서는 {{ count }} 로 .value 없이 사용

const pagination = reactive({ page: 1, totalElements: 0 });
pagination.page = 2;                 // reactive 는 .value 없음

const isEmpty = computed(() => pagination.totalElements === 0); // 자동 재계산

watch(() => pagination.page, (newPage) => {
  console.log(`${newPage} 페이지로 이동`);
});
```

접속로그 composable에 대입하면 아래와 같습니다.

```ts
// src/composables/views/manages/admin-log/logins/index.ts
const logList = ref<LoginLogResponse[]>([]);           // 목록 데이터
const pagination = reactive(createPagination());       // 페이지 정보 객체
const detailFilterList = computed(                     // API 응답에서 꺼낸 선택지
  () => pageInfo.value?.detailFilterEnumList ?? []
);

watch(pageSize, (newValue) => {                        // 50개 → 100개 보기 변경 시
  pagination.size = newValue;
  handleMovePage(1);                                   // 1페이지부터 다시 조회
});
```

### 생명주기
생명주기 훅(lifecycle hook)은 컴포넌트 인스턴스의 마운트, 갱신, 해제 시점에 실행할 콜백을 등록합니다.

| 함수 | 실행 시점 | 이 프로젝트에서 |
|---|---|---|
| `onMounted` | 컴포넌트가 DOM에 마운트된 직후 | 첫 API 호출. `composables/views` 234개 파일 |
| `onActivated` | `keep-alive` 캐시의 컴포넌트가 다시 활성화될 때 | 탭으로 돌아왔을 때 목록 새로고침. `composables` 82개 파일 |
| `onUnmounted` | 컴포넌트가 언마운트된 직후 | 타이머, 이벤트 정리 |

`onMounted`는 서버(SSR)에서 실행되지 않습니다([SSR](#lesson2)).

### composable
composable은 Composition API로 상태 로직을 캡슐화해 재사용하는 함수입니다(Vue 공식 용어). 반응형 상태와 함수를 객체로 반환합니다.

```ts
// useCounter.ts
import { ref } from 'vue';

export default function useCounter() {
  const count = ref(0);
  const increase = () => count.value++;

  return { count, increase };   // 밖에서 쓸 것만 반환
}
```

```html
<!-- Counter.vue -->
<script setup lang="ts">
  import useCounter from './useCounter';
  const { count, increase } = useCounter();
</script>

<template>
  <button @click="increase">{{ count }}</button>
</template>
```

이 프로젝트는 이 방식을 모든 화면과 모든 컴포넌트에 적용합니다.

## 파일 쌍 {#l4-pairs}

| 종류 | `.vue` 위치 | 짝 `.ts` 위치 | 예 |
|---|---|---|---|
| 화면 | `src/views/desktop/<도메인>/.../index.vue` | `src/composables/views/<도메인>/.../index.ts` | 접속로그 |
| 화면 조각(parts) | `src/views/desktop/.../parts/*.vue` | `src/composables/views/.../parts/*.ts` | 알림 설정의 메일 폼 |
| 공용 컴포넌트 | `src/components/desktop/elements/fb-*.vue` | `src/composables/elements/fb-*.ts` | `fb-button` |

`src/views/desktop`을 `src/composables/views`로, 확장자를 `.ts`로 바꾸면 짝 파일 경로입니다. 컴포넌트도 `components/desktop`을 `composables`로 바꾸면 됩니다.

```text
src/views/desktop/manages/admin-log/logins/index.vue
src/composables/views/manages/admin-log/logins/index.ts
```

## view 작성 규칙 {#l4-view}

```html
<!-- src/views/desktop/manages/admin-log/logins/index.vue -->
<script setup lang="ts">
  // ① composable import
  import AdminLoginLogsListComposable from '@/composables/views/manages/admin-log/logins';
  // ② 사용할 컴포넌트 import
  import fbButton from '@/components/desktop/elements/fb-button.vue';
  import fbTable from '@/components/desktop/elements/table/fb-table.vue';

  // ③ composable 호출 후 필요한 값 꺼내기
  const { fetches, columns, logList, handleSubmit, resetForm } = AdminLoginLogsListComposable();
</script>
```

`src/views` 아래에서 `ref(`를 직접 쓰는 파일은 6개입니다. 나머지는 위 세 가지만 합니다. 새 화면의 view에는 `ref`, `watch`, API 호출을 넣지 않습니다.

| 이유 | 설명 |
|---|---|
| 관심사 분리 | 템플릿은 `.vue`, 상태와 로직은 `.ts`에 위치 |
| 길이 분리 | 접속로그는 view 약 190줄, composable 약 500줄입니다 |
| 재사용 | composable 안의 `exposeQueryAdminLoginLogsList`처럼 다른 화면이 쓸 함수를 함께 `export` 합니다 |

## composable 구역 {#l4-regions}

화면 composable은 `// #region` 주석으로 구역을 나누고 거의 같은 순서로 씁니다. 에디터에서 구역을 접고 펼 수 있습니다.

```ts
export default function AdminLoginLogsListComposable() {
  viewInit();                         // 공통 초기화

  // #region use             → 다른 composable, 스토어 가져오기 (useAppAlert, usePageTabStore)
  // #region ref, reactive   → 상태 변수
  // #region computed        → 계산 값
  // #region fetches         → API 로딩 상태
  // #region method          → 내부 함수
  // #region handler         → 화면 이벤트 (페이지 이동, 버튼 클릭)
  // #region form            → 검색폼, 입력폼
  // #region table           → 컬럼 정의
  // #region api             → fetchXxx 함수
  // #region submit          → 검색 실행, 초기화
  // #region query           → 쿼리 키
  // #region init            → onMounted 에서 실행할 순서

  return { /* view 에서 쓸 값만 */ };
}
```

`init` 구역은 화면 진입 시 실행하는 초기화 순서를 정의합니다. composable 분석은 `init` 구역부터 시작합니다.

```ts
// 접속로그 composable 의 init
const init = async () => {
  initWatches();         // 1. 감시 등록
  await fetchPages();    // 2. 선택지 API
  initSearchForm();      // 3. 검색폼 기본값
  initSearchQuery();     // 4. 탭에 저장된 조건 복원
  initSearchParams();    // 5. 조회 파라미터 생성
  await fetchLogList();  // 6. 목록 API
  isInitialized.value = true;
};

onMounted(() => { init(); });
```

## 공용 컴포넌트 {#l4-component}

컴포넌트도 같은 방식입니다. 차이는 props 정의를 composable 파일에 둔다는 점입니다.

### props
props는 부모 컴포넌트가 자식 컴포넌트에 전달하는 입력 값입니다. 템플릿에서 속성 형태로 전달합니다.

```html
<fb-button case="function" size="s" icon="excel">엑셀 다운로드</fb-button>
<!--       props: case, size, icon -->
```

```ts
// src/composables/elements/fb-button.ts (축약)
interface Props {
  case: 'main' | 'sub' | 'normal' | 'function' | ...; // 허용 값을 타입으로 제한
  size: '' | 'xs' | 's' | 'm' | 'l';
  icon?: Icons;
  disabled?: boolean;
}

const props = {                               // ① props 정의
  case: { type: String as PropType<Props['case']>, default: 'normal' },
  size: { type: String as PropType<Props['size']>, default: 'm' },
  // ...
};

export default function fbButtonComposable(props: Props) {
  const { case: caseProp, size } = toRefs(props);

  const buttonClasses = computed(() => {      // ② props → CSS 클래스 계산
    // case="function" → 'case--function' 클래스
  });

  return { buttonClasses };
}

export { props as buttonProps };              // ③ props 정의 내보내기
```

```html
<!-- src/components/desktop/elements/fb-button.vue -->
<template>
  <component :is="tag" :class="buttonClasses" class="fb__button">
    <slot>{{ text }}</slot>
  </component>
</template>

<script setup lang="ts">
  import fbButtonComposable, { buttonProps } from '@/composables/elements/fb-button';

  const props = defineProps(buttonProps);              // ③ 받은 정의로 props 선언
  const { buttonClasses } = fbButtonComposable(props); // ② 계산 결과 사용
</script>
```

`size="xxl"`처럼 정의에 없는 값을 넘기면 `vue-tsc` 타입 검사에서 오류가 납니다. `Props`의 `size` 타입이 `'' | 'xs' | 's' | 'm' | 'l'`로 제한되어 있기 때문입니다.

## parts 분할 {#l4-parts}

화면이 커지면 구역별로 `parts/` 폴더에 나눕니다. `src/views/desktop` 아래 `parts` 폴더는 41개입니다. 알림 설정 상세 화면을 예로 봅니다.

```text
src/views/desktop/basic-configs/alert/detail/
├── index.vue                        (136줄) 전체 레이아웃, 저장 버튼
└── parts/
    ├── mail-config-form.vue         (103줄) 메일 설정 구역
    └── sms-alimtalk-config-form.vue (208줄) SMS, 알림톡 설정 구역
```

부모는 props로 데이터를 전달하고, 템플릿 ref로 자식이 `defineExpose`로 공개한 함수를 호출합니다.

```html
<!-- 부모: index.vue -->
<mail-config-form
  :data="mailConfigFormData"   ← 부모 → 자식: 초기 데이터 전달 (props)
  ref="mailConfigFormRef"      ← 자식 → 부모: 자식 함수를 호출할 참조
></mail-config-form>
```

```ts
// 자식: parts/mail-config-form.vue 의 script
const props = defineProps(mailConfigProps);
const { mailTitle, mailContentHtml, exportValidateResult } = mailConfigFormComposable(props);

defineExpose(exportValidateResult()); // 부모가 ref 로 호출할 수 있도록 검증 함수 공개
```

저장 버튼을 누르면 부모가 `mailConfigFormRef.value`로 자식의 검증 함수를 호출해 메일 제목 입력 여부를 확인합니다. 자세한 내용은 [폼과 검증](#lesson7)을 참고합니다.

## viewInit {#l4-viewinit}

```ts
// src/composables/common/view-init.ts
export default function viewInit() {
  const layoutStore = useLayoutStore();
  const appAlert = useAppAlert();
  const appConfirm = useAppConfirm();

  onMounted(() => {
    layoutStore.appAlert = appAlert;     // 전역 알림창을 레이아웃 스토어에 연결
    layoutStore.appConfirm = appConfirm; // 전역 확인창 연결
  });
}
```

`src/composables/views`의 `.ts` 288개 중 163개가 첫 줄에서 호출합니다. parts composable은 부모가 이미 호출하므로 보통 생략합니다. 새 화면 composable은 첫 줄에 `viewInit();`을 넣습니다.

## onActivated {#l4-activated}

탭 화면은 `<keep-alive>`로 보관됩니다. 다른 탭에 갔다가 돌아오면 `onMounted`는 다시 실행되지 않고 `onActivated`가 실행됩니다.

```ts
// src/composables/views/manages/admins/list/index.ts:650
onActivated(async () => {
  await fetchAdmins();   // 탭에 돌아올 때마다 목록 최신화
});

onMounted(async () => {
  await init();          // 처음 열 때 한 번
});
```

관리자 목록 탭에서 수정 탭을 열어 저장한 뒤 목록 탭으로 돌아오면 `onActivated`가 목록을 다시 불러옵니다.

:::note 첫 진입 시 두 훅 동시 실행
Vue 규칙상 `keep-alive` 안의 화면은 처음 열 때 `onMounted`와 `onActivated`가 모두 실행됩니다. 위 코드는 처음 열 때 목록 조회가 두 경로로 시작될 수 있습니다. 실제 중복 요청 여부는 미확인입니다. 관리자 목록 탭을 처음 열 때 DevTools Network에서 목록 API 호출 횟수로 확인합니다.
:::

## 더 보기 {#l4-more}

- [API 통신](#lesson5): composable에서 호출하는 service 클래스
- [상태 관리](#lesson6): `fetches` 로딩 상태와 전역 스토어
- [폼과 검증](#lesson7): `createCustomField` 기반 폼 필드
