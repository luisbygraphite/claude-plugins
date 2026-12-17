# 공용 컴포넌트
lead: 공용 컴포넌트는 `src/components/desktop` 아래 elements, modules, layouts 3계층 140개이며, 전역 등록 없이 화면에서 직접 import 합니다.

## 계층 구성 {#l10-tiers}

| 계층 | 파일 수 | 역할 | 대표 컴포넌트 |
|---|---|---|---|
| `elements` | 30 | 단일 입력, 표시 요소 | `fb-button`, `fb-input`, `fb-selectbox`, `fb-checkbox`, `fb-radio`, `fb-editor`, `table/fb-table` |
| `modules` | 78 | elements 조합 | `fb-checkbox-group`, `fb-radio-group`, `fb-date-range`, `fb-pagination`, `modals/fb-modal` |
| `layouts` | 32 | 페이지, 검색폼, 상세폼 골격 | `layout/fb-layout`, `search/fb-search-layout`, `form/fb-form-layout`, `header/fb-header` |

계층 정의를 적은 문서는 저장소에 없습니다. 위 역할 구분은 컴포넌트 간 import 관계에서 도출했습니다(추정).

| import 방향 | 건수 | 비고 |
|---|---|---|
| elements → 다른 계층 | 4줄 | `fb-table`이 `fb-pagination` 사용 등 |
| modules → elements | 125줄 | `fb-radio-group` → `fb-radio` 등 |
| modules → layouts | 75줄 | 모달 안에 검색폼, 상세폼 골격 배치 |
| layouts → modules | 2줄 | `fb-header`, `fb-layout-lnb` |

컴포넌트마다 `src/composables/<계층>/<이름>.ts`에 같은 이름의 composable이 있고, props와 emits 정의를 export 합니다. 짝 규칙은 [view와 composable](#lesson4)을 참고합니다.

### 하위 폴더

| 폴더 | 컴포넌트 |
|---|---|
| `elements/table` | `fb-table`, `fb-table-column`, `fb-table-top`, `fb-table-tooltip`, `fb-table-cell-tooltip` |
| `modules/modals` | 공용 모달 38개 |
| `modules/search` | `fb-search-brand`, `fb-search-company`, `fb-search-goods` 등 입력란과 검색 모달 묶음 |
| `modules/category` | `fb-category-list`, `fb-category-search`, `fb-category-selects` |
| `modules/charts` | `fb-chart`, `fb-chart-bar`, `fb-chart-line` |
| `layouts/layout` | `fb-layout`, `fb-layout-tab-page`, `fb-page-tab`, `fb-layout-lnb` 등 |
| `layouts/search` | `fb-search-layout`, `fb-search-form`, `fb-search-row`, `fb-search-item` 등 |
| `layouts/form` | `fb-form-layout`, `fb-form-group`, `fb-form-row`, `fb-form-item` 등 |

`modules/search`와 `layouts/search`는 이름만 같고 역할이 다릅니다. 전자는 검색 입력 컴포넌트, 후자는 목록 화면 검색 영역의 골격입니다.

## 페이지 레이아웃 {#l10-layout}

모든 화면은 최상위에 `fb-layout`을 `<component :is>`로 배치하고 화면 정보 요청의 상태를 전달합니다(156개 화면).

```html src/views/desktop/apps/push-manage/list/index.vue:2-7
<component
  :is="fbLayout"
  :is-loading="fetches.isWait('pages') || fetches.isIng('pages')"
  :is-success="fetches.isSuccess('pages')"
  :is-error="fetches.isError('pages')"
>
```

| prop | 기본값 | 탭 모드 동작 |
|---|---|---|
| `is-loading` | `false` | 상단 진행 표시줄 시작, 완료 이벤트 발생. 로딩 화면은 렌더링하지 않음 |
| `is-success` | `true` | `true`일 때 기본 슬롯 렌더링 |
| `is-error` | `false` | `fb-error` 렌더링. 재시도 버튼은 `reloadTab()` 호출 |

`usePageTab`이 `false`이면 `fb-layout-standard`가 헤더, 왼쪽 메뉴, 로딩 화면, 에러 화면을 직접 렌더링합니다.

## 검색 영역 {#l10-search}

목록 화면의 검색 영역은 `fb-search-layout` > `fb-search-form` > `fb-search-row` > `fb-search-item` 구조입니다.

```html src/views/desktop/apps/push-manage/list/index.vue:8-30
<fb-search-layout class="manages-list">
  <template #search>
    <fb-search-form
      has-depth
      @submit="handleSubmit"
      @reset="resetForm"
    >
      <template #form>
        <!-- 조건 -->
        <fb-search-row>
          <fb-search-item class="manages-list__condition">
            <template #title>조건</template>

            <template #cont>
              <div class="condition__menu">
                <fb-selectbox
                  v-model="detailFilter.value"
                  :options="detailFilterList"
                  track-by="code"
                  label="codeName"
                >
                </fb-selectbox>
              </div>
```

| 컴포넌트 | 슬롯 | 주요 props |
|---|---|---|
| `fb-search-layout` | `search`, `table`, `page-actions`, `page-guide`, `inner-tab`, `footer` | `write-to`(등록 링크), `guide-link`, `is-inner-layout` |
| `fb-search-form` | `form`, `header`, `header-left`, `header-right` | `has-depth`, `form-expand`. emit `submit`, `reset`, `toggle-expanded` |
| `fb-search-row` | 기본 슬롯 | 없음 |
| `fb-search-item` | `title`, `cont` | `title`, `required`, `cont-more`, `cont-multiple` |

`fb-search-form`의 검색 버튼과 초기화 버튼은 `@submit`, `@reset` 리스너가 있을 때만 렌더링합니다(`fb-search-form.vue:37, 47`). 같은 방식이 `fb-modal`의 `@close`, `@submit`과 `fb-form-layout`의 `@cancel`, `@submit`에도 적용됩니다.

## 상세폼 영역 {#l10-form}

등록·수정 화면은 `fb-form-layout` > `fb-form-group` > `fb-form-row` > `fb-form-item` 구조입니다.

```html src/views/desktop/customers/notices/detail/index.vue:19-55 (축약)
<fb-form-group>
  <template #title>
    <h3>공지사항 정보</h3>
  </template>

  <template #contents>
    <!-- 공지사항 제목 -->
    <fb-form-row>
      <fb-form-item required>
        <template #title> 제목 </template>
        <template #contents>
          <!-- ... -->
        </template>
        <template #messages>
          <fb-feedback-message
            v-if="title.isError"
            :is-error="title.isError"
            :is-success="title.isSuccess"
          >
            {{ title.errorMessage }}
          </fb-feedback-message>
        </template>
      </fb-form-item>
    </fb-form-row>
  </template>
</fb-form-group>
```

| 컴포넌트 | 슬롯 | 주요 props |
|---|---|---|
| `fb-form-group` | `title`, `contents`, `guide` | `use-accordion`(기본 `true`), `is-open`, `use-title`, `required` |
| `fb-form-row` | 기본 슬롯 | 없음 |
| `fb-form-item` | `title`, `contents`, `contents-multiline`, `messages`, `guides`, `tooltip` | `title`, `required`, `use-sub-contents` |

`fb-form-group`은 `#title` 슬롯이 있을 때만 아코디언 제목을 렌더링합니다. `title` prop만 지정하고 `use-title`이 기본값 `false`이면 제목이 표시되지 않습니다.

## 입력 컴포넌트 {#l10-inputs}

### fb-selectbox

`fb-selectbox`는 Element Plus `ElSelect`를 감싼 컴포넌트입니다. `v-model` 값은 선택한 옵션 객체 전체입니다.

| prop | 기본값 | 설명 |
|---|---|---|
| `options` | `[]` | 옵션 배열 |
| `track-by` | `'value'` | 옵션 객체 식별 키(`ElSelect`의 `value-key`). 보통 `code` |
| `label` | 없음 | 표시 필드. 보통 `codeName` |
| `use-empty-option` | `true` | "선택" 옵션 추가. 선택 시 값이 `undefined` |
| `placeholder-text` | `'선택'` | 빈 옵션과 placeholder 문구 |
| `is-multiple` | `false` | 다중 선택 |
| `use-teleport` | `true` | 옵션 목록을 `#teleported`에 렌더링 |

옵션 객체 전체가 값이므로 API 파라미터에는 `detailFilter.value?.code`처럼 코드만 꺼내 전달합니다.

### fb-input

| prop | 기본값 | 설명 |
|---|---|---|
| `v-model` | 없음 | 입력값 |
| `name` | `''` | input 요소 `name` 속성 |
| `maxlength` | `20` | 최대 길이 |
| `use-length-count` | `true` | 글자 수 표시 |
| `size` | `'m'` | 크기 |
| `is-error`, `is-success` | `false` | 검증 상태 |
| `allowed-regex` | `null` | 입력 허용 문자 정규식 |
| `unit` | `''` | 단위 문구 |
| `clearable` | `false` | 지우기 버튼 |

`maxlength` 기본값이 `20`이므로 더 긴 입력란은 값을 지정합니다.

### fb-date-range

| prop | 기본값 | 설명 |
|---|---|---|
| `v-model:start-date`, `v-model:end-date` | `null` | 시작, 종료 일시 |
| `fixed-date` | `'endDate'` | 기간 버튼 선택 시 고정할 날짜 |
| `use-direct` | `true` | 오늘, 1주일 등 기간 버튼 표시 |
| `use-all-select` | `false` | 전체 기간 버튼 |
| `enable-time-picker` | `true` | 시간 선택 |
| `direct-button-name` | 없음 | 한 화면에 2개 이상 배치할 때 필수 |

### fb-radio-group, fb-checkbox-group

| prop | 기본값 | 설명 |
|---|---|---|
| `options` | `[]` | 옵션 배열 |
| `name` | 필수 | 그룹 이름 |
| `v-model` | 필수 | radio는 단일 값, checkbox는 배열 |
| `label-key` | `'text'` | 표시 필드 |
| `value-key` | `''` | 값 필드. 빈 값이면 옵션 객체 자체가 값 |
| `direction` | `'horizontal'` | 배치 방향 |

`fb-selectbox`는 `track-by`, `label`을, 그룹 컴포넌트는 `label-key`, `value-key`를 사용합니다. 속성 이름이 다르므로 컴포넌트별로 확인합니다.

## 모달 {#l10-modal}

공용 모달 38개는 `src/components/desktop/modules/modals/`에 있습니다. 모달 골격 컴포넌트는 `fb-modal`입니다.

| 분류 | 모달 |
|---|---|
| 기반 | `fb-modal`, `fb-alert`, `fb-confirm`, `fb-fail-alert` |
| 검색 | `fb-company-search-modal`, `fb-brand-search-modal`, `fb-search-goods-modal`, `fb-search-user-modal` 등 |
| 엑셀 | `fb-excel-download-modal`, `fb-excel-upload-modal` 등 |
| 주문 | `fb-claim-modal`, `fb-invoice-number-modal`, `fb-order-change-log-modal` 등 |

`fb-modal`은 `#teleported` 요소로 teleport 합니다. 주요 props는 `is-open`, `title`, `size`(기본 `'m'`), `hide-footer`, `cancel`, `submit`이고, 슬롯은 `title`, 기본 슬롯, `footer`입니다.

### 모달 열기

모달 composable은 `useModal()`로 상태를 만들고, 마운트 시 열고 언마운트 시 닫습니다. `useModal()`이 body 스크롤 잠금을 함께 관리합니다.

```ts src/composables/views/basic-configs/search/tag/parts/seo-default-modal.ts:26-49
export default function seoDefaultModalComposable(emit: CustomEmit<Emits>, props: Props) {
  // #region Modal
  const {
    modal: seoDefaultModal,
    open: openModal,
    close: closeModal,
  } = useModal({
    title: 'SEO 태그 기본값',
    scrollLock: true,
    size: 'xl',
    isFull: false,
    isOpen: false,
  });
  // #endregion

  onMounted(() => {
    // NOTI: scroll-lock 관리를 위해 modal open 함수 실행
    openModal();
  });

  onUnmounted(() => {
    // NOTI: scroll-lock 관리를 위해 modal close 함수 실행
    closeModal();
  });
```

부모 화면은 모달을 `v-if`로 감싸 마운트 자체를 열기와 닫기로 사용합니다.

```html src/views/desktop/basic-configs/search/tag/index.vue:107-114
<!-- SEO 태그 기본값 모달 -->
<template v-if="isOpenSeoDefaultModal">
  <seo-default-modal
    :data="seoDefaultInfo"
    :open="isOpenSeoDefaultModal"
    @close="isOpenSeoDefaultModal = false"
  ></seo-default-modal>
</template>
```

`.vue` 파일의 모달 태그 136개 중 135개가 `v-if` 안에 있습니다. 모달 composable이 `onMounted`에서 `open()`을 호출하므로, `v-if` 없이 배치하면 화면 마운트와 동시에 모달이 열립니다(추정).

`useModal()`의 `size` 기본값은 `'xl'`이고 `fb-modal` prop 기본값은 `'m'`입니다. 두 값이 다르므로 크기는 명시합니다.

## 전역 알림 {#l10-alert}

알림 창과 확인 창은 앱 전체에서 하나씩 렌더링하고(`src/App.vue`), 화면은 `useAppAlert()`, `useAppConfirm()`으로 호출합니다.

| 함수 | 반환 | 설명 |
|---|---|---|
| `appAlert.open(message)` | `Promise<void>` | 확인 버튼을 누르면 resolve |
| `appConfirm.open(message)` | `Promise<{ isOk: boolean }>` | 확인은 `isOk: true`, 취소와 ESC는 `isOk: false` |

```ts src/composables/views/basic-configs/waits/list/index.ts:228-243
// 삭제
const handleDelete = async (row: WaitingListItem) => {
  const { isOk } = await appConfirm.open(messages.t('confirm.029'));

  if (!isOk) {
    return;
  }

  await deleteWaiting(row.waitingId);

  if (fetches.isSuccess('deleteWaiting')) {
    await appAlert.open(messages.t('alert.deleteSuccess'));

    fetchWaitings();
  }
};
```

`open`의 두 번째 인자 `title`, `isHtml`은 현재 화면에 반영되지 않습니다. 알림 제목은 "알림"으로 고정이고 본문은 텍스트로 렌더링합니다(`fb-alert.vue:11, 14`).

| 항목 | 호출 수 |
|---|---|
| `appAlert.open(` | 1,327 |
| `appConfirm.open(` | 161 |
| `useAppToast()` 호출 | 0 |

토스트 플러그인(`vue-toastification`)은 설치되어 있지만 화면에서 호출하지 않습니다.

### 일괄 처리 진행률

`useBulkStatus().request(promise)`는 일괄 변경 요청의 진행률을 전역 오버레이로 표시합니다. 요청 ID를 받아 250ms 간격으로 처리 상태 API를 조회하고, 완료되면 `{ isSuccess, data: { totalCnt, successCnt, failCnt } }`를 반환합니다(`src/composables/use/use-bulk-status.ts:58-115`). 주문 배송 처리와 상품 일괄 변경 등 20개 파일에서 사용합니다.

## Element Plus 직접 사용 {#l10-element}

Element Plus를 import 하는 파일은 16개이며 대부분 공용 컴포넌트 내부입니다.

| 위치 | 컴포넌트 |
|---|---|
| `elements/fb-selectbox.vue` | `ElSelect`, `ElOption` |
| `elements/table/fb-table.vue`, `fb-table-column.vue` | `ElTable`, `ElTableColumn` |
| `elements/table/fb-table-tooltip.vue`, `fb-table-cell-tooltip.vue` | `ElPopover`, `ElTooltip` |
| `modules/fb-scrollbar.vue` | 스크롤바 |
| `views/desktop/dashboard/parts/fb-dashboard-notice.vue` | `ElCarousel` |

화면에서는 Element Plus 컴포넌트를 직접 쓰지 않고 `fb-*` 컴포넌트를 사용합니다. 버전은 `2.3.5`로 고정되어 있습니다(`package.json`).

## 더 보기 {#l10-more}

- [폼과 검증](#lesson7): `fb-input`과 `createCustomField` 연결
- [테이블과 엑셀](#lesson8): `fb-table` 컬럼과 슬롯
- [스타일과 다국어](#lesson11): 컴포넌트 SCSS 파일 위치와 클래스 이름 규칙
