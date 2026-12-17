# 테이블과 엑셀
lead: 목록 화면은 Element Plus `ElTable`을 감싼 `fb-table`에 컬럼 정의 배열과 데이터를 전달하고, `createPagination`과 엑셀 다운로드 모달로 페이지 이동과 파일 생성을 처리합니다.

## 구성 요소 {#l8-parts}

`src/components/desktop/elements/table/`의 컴포넌트입니다. 각 컴포넌트의 로직은 `src/composables/elements/table/`의 같은 이름 파일에 있습니다.

| 컴포넌트 | 역할 | Element Plus |
|---|---|---|
| `fb-table` | 테이블 본체. 체크박스 컬럼, 순번 컬럼, 빈 데이터 문구, 페이지네이션 포함 | `ElTable`, `ElTableColumn` |
| `fb-table-column` | 컬럼 재귀 렌더링. 셀 슬롯, 헤더 슬롯, 셀 편집 | `ElTableColumn` |
| `fb-table-top` | 테이블 위 영역. 전체 건수, 정렬, 엑셀 버튼 영역 | 없음 |
| `fb-table-tooltip` | 화면에서 직접 배치하는 팝오버 | `ElPopover` |
| `fb-table-cell-tooltip` | 말줄임 셀의 툴팁. `fb-table` 내부 전용 | `ElTooltip` |

## 컬럼 정의 {#l8-columns}

컬럼은 `TableColumnProps<T>[]` 배열로 정의합니다. 타입 매개변수 `T`는 행 데이터 타입입니다.

```ts src/composables/views/manages/admin-log/logins/index.ts (축약)
const tableOption: TableCommonProps<LoginLogResponse[]> = {
  useIndex: 'asc',
};

const columns: TableColumnProps<LoginLogResponse>[] = [
  {
    label: '접속일시',
    field: 'createDatetime',
    width: tableConfig.width.dateTime,
    align: tableConfig.align.date,
    formatter: (row) => {
      return formatDate(row.createDatetime, 'datetime');
    },
  },
  {
    label: '상태',
    field: 'loginLogEnum',
    width: tableConfig.width.statusEnum,
    align: tableConfig.align.state,
    formatter: (row) => {
      return getEnumName(row.loginLogEnum);
    },
  },
];
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `field` | 필수 | 행 데이터의 키. 셀 슬롯 이름으로도 사용 |
| `label` | 필수 | 헤더 문구 |
| `width` | 선택 | 기본 동작은 최소 너비(`minWidth`). `tableLayout: 'fixed'`일 때만 고정 너비 |
| `align` | 선택 | `'left'`, `'center'`, `'right'`. 기본값 `'center'` |
| `formatter` | 선택 | `(row, column, cellValue, index) => string`. 셀 표시 문자열 반환 |
| `fixed` | 선택 | `'left'`, `'right'`. 가로 스크롤 시 고정 |
| `children` | 선택 | 하위 컬럼 배열. 헤더 그룹 |
| `useEdit` | 선택 | 셀 편집 허용. `fb-table`의 `use-edit`도 `true`여야 동작 |

`fb-table`은 내부에서 `field`를 Element Plus의 `prop`으로 변환합니다.

```ts src/composables/elements/table/fb-table.ts:233-241
return columns.value.map((column) => {
  const hasFixedWidth = column.width !== undefined && column.width !== null;
  const result: TableInnerColumnProps = {
    ...defaultColumnOptions,
    ...column,
    prop: column.field,
    property: column.field,
    minWidth: hasFixedWidth && !isFixedTableLayout.value ? column.width : undefined,
    width: hasFixedWidth && isFixedTableLayout.value ? column.width : undefined,
```

### 너비와 정렬 상수

컬럼 너비와 정렬은 숫자를 직접 쓰지 않고 `src/configs/table.config.ts`의 상수를 사용합니다. `width` 키는 127개, `align` 키는 22개입니다.

| 상수 | 값 | 용도 |
|---|---|---|
| `tableConfig.width.date` | `120` | 날짜 |
| `tableConfig.width.dateTime` | `160` | 날짜와 시각 |
| `tableConfig.width.price` | `112` | 금액 |
| `tableConfig.width.manage` | `160` | 관리 버튼 컬럼. `manageXS`~`manageXXL` 단계 제공 |
| `tableConfig.width.title` | `320` | 제목 |
| `tableConfig.align.price` | `'right'` | 금액 |
| `tableConfig.align.name` | `'left'` | 이름 |
| `tableConfig.align.date` | `'center'` | 날짜 |

## fb-table props {#l8-props}

| 이름 | 타입 | 기본값 | 설명 |
|---|---|---|---|
| `data` | `any[]` | `[]` | 행 데이터 |
| `columns` | `TableColumnProps[]` | `[]` | 컬럼 정의 |
| `common-option` | `TableCommonProps` | `{}` | 테이블 옵션. `useIndex: 'asc' | 'desc'`로 순번 컬럼 표시 |
| `selection` | `boolean` | `false` | 체크박스 컬럼 표시 |
| `pagination` | `Pagination` | `{}` | `createPagination()` 결과 |
| `is-loading` | `boolean` | `false` | 로딩 표시, 페이지 이동 비활성화 |
| `empty-text` | `string` | `'데이터가 존재하지 않습니다.'` | 빈 데이터 문구 |
| `auto-height` | `boolean` | `false` | 최소 높이 336px 해제 |
| `use-table-select` | `boolean` | `true` | 셀 드래그 선택과 복사 |

| emit | 발생 시점 |
|---|---|
| `selected` | 체크박스 선택 변경. 선택 행 배열 전달 |
| `select-all` | 전체 선택 체크박스 클릭 |
| `row-selected` | 현재 행 변경 |
| `move-page` | 페이지 번호 클릭. 이동할 페이지 번호 전달 |
| `edited` | 셀 편집 저장 |

기본 테이블 옵션은 `border: true`, `maxHeight: 500`, `scrollbarAlwaysOn: true`입니다(`fb-table.ts:125-178`).

## 셀 커스텀 렌더링 {#l8-slots}

버튼, 링크처럼 문자열이 아닌 셀은 컬럼의 `field`와 같은 이름의 슬롯으로 렌더링합니다. 슬롯이 없으면 `formatter`를, `formatter`도 없으면 원본 값을 출력합니다.

```html src/components/desktop/elements/table/fb-table-column.vue:34-48
<slot
  v-if="isShowEdit(cellIndex, column, columnData, row)"
  :name="column.prop"
  v-bind="row"
  :row-index="$index"
  :row="row"
  :column="column"
>
  <template v-if="column.formatter">
    {{ column.formatter(row, columnData, row[column['prop']], $index) }}
  </template>
  <template v-else>
    {{ row[column['prop']] }}
  </template>
</slot>
```

```html src/views/desktop/promotions/coupon/list/index.vue:215-251 (축약)
<fb-table
  :columns="columns"
  :data="couponList"
  :common-option="tableOption"
  :pagination="pagination"
  :is-loading="fetches.isIng('list')"
  selection
  @selected="onSelectionChanged"
  @move-page="handleMovePage"
>
  <template #manage="{ row }">
    <fb-button
      type="button"
      case="delete"
      size="xs"
      @click="handleDelete(row)"
    >
      <!-- ... -->
    </fb-button>
  </template>
</fb-table>
```

슬롯에 대응하는 컬럼은 `{ field: 'manage', label: '관리', fixed: 'left', width: tableConfig.width.manageXXL }` 형식으로 정의합니다. 헤더 셀은 `#header[필드명]` 슬롯으로 바꿉니다.

`formatter` 반환 타입은 VNode를 허용하지만, 템플릿이 `{{ }}` 보간으로 출력하므로 VNode는 요소로 렌더링되지 않습니다(추정). 요소가 필요한 셀은 슬롯을 사용합니다.

## 행 선택 {#l8-selection}

`selection` prop을 지정하면 첫 컬럼에 체크박스가 생기고, 선택이 바뀔 때마다 `selected` 이벤트로 선택 행 배열을 전달합니다.

```ts src/composables/views/promotions/coupon/list/index.ts:396-400
const onSelectionChanged = (rows: GetCouponsItem[]) => {
  if (Array.isArray(rows)) {
    selectedDiscountItem.value = rows;
  }
};
```

행 데이터에 `disabled: true`가 있으면 해당 행의 체크박스가 비활성화됩니다(`fb-table.vue:33-37`).

:::note use-table-select
`src/composables/use/use-table-select.ts`는 체크박스 선택이 아니라 셀 영역 드래그 선택과 `Ctrl+C`(macOS는 `Cmd+C`) 복사 기능입니다. `fb-table` 내부에서 기본으로 활성화되며, 화면 composable에서 직접 호출하지 않습니다.
:::

## 페이지네이션 {#l8-pagination}

```ts src/composables/modules/fb-pagination.ts:102-113
const createPagination = (pagination?: Partial<Pagination>) => {
  const newPagination: Pagination = {
    id: pagination?.id || '',
    page: pagination?.page || 1,
    range: pagination?.range || 10,
    totalElements: pagination?.totalElements || 0,
    size: pagination?.size || 50,
    complete: false,
  };

  return newPagination;
};
```

| 필드 | 기본값 | 설명 |
|---|---|---|
| `page` | `1` | 현재 페이지. 1부터 시작 |
| `size` | `50` | 페이지당 행 수 |
| `range` | `10` | 한 번에 표시하는 페이지 번호 수 |
| `totalElements` | `0` | 전체 행 수. API 응답의 `totalElements` 저장 |

화면 페이지 번호는 1부터, BE API의 `page`는 0부터 시작합니다. 변환은 공통 계층이 아니라 각 화면이 요청 직전에 수행합니다(99개 파일).

```ts src/composables/views/promotions/coupon/list/index.ts (축약)
const pagination = reactive(createPagination());
const pageSizeOptions: number[] = [50, 100, 200, 300];

const handleMovePage = async (page: number) => {
  const prevPage = pagination.page;

  pagination.page = page;

  await fetchList();

  if (fetches.isError('list')) pagination.page = prevPage;
};

// fetchList 내부
setParamData<GetCouponsPayload>({
  ...searchParams.value,
  page: (pagination.page || 1) - 1,
  size: pageSize.value,
  sortFilterEnum: sortFilter.value?.code ?? SORT_FILTER_CODES['CREATE'],
});

const data = await pageService.getCoupons(paramData.value);

setList(data);
pagination.totalElements = data.totalElements;
```

1. 페이지 번호를 클릭하면 `fb-pagination`이 `movePage`를 발생시킵니다.
2. `fb-table`이 같은 이벤트를 `move-page`로 다시 발생시킵니다.
3. 화면의 `handleMovePage`가 `pagination.page`를 바꾸고 목록을 다시 조회합니다.
4. 조회에 실패하면 이전 페이지 번호로 되돌립니다.

검색을 실행하면 `pagination.page = 1`로 초기화하고, 페이지 크기를 바꾸면 `handleMovePage(1)`을 호출합니다.

## 테이블 상단 {#l8-top}

`fb-table-top`은 "목록 (총 N개)" 문구와 버튼 영역을 제공합니다.

| 이름 | 종류 | 설명 |
|---|---|---|
| `count` | prop | 전체 건수. `pagination.totalElements` 연결 |
| `use-count` | prop | 건수 표시 여부. 기본값 `true` |
| `#title` | 슬롯 | 제목. 기본값 "목록" |
| `#list-show` | 슬롯 | 첫째 줄 오른쪽. 페이지 크기, 정렬, 엑셀 버튼 |
| `#list-controller-left`, `#list-controller-right` | 슬롯 | 둘째 줄 왼쪽, 오른쪽. 선택 삭제 등 일괄 작업 버튼 |

```html src/views/desktop/manages/admin-log/logins/index.vue (축약)
<fb-table-top :count="pagination.totalElements">
  <template #list-show>
    <div class="sort">
      <fb-selectbox
        v-model="pageSize"
        :options="pageSizeOptions"
        :use-empty-option="false"
        suffix="개"
        placeholder-text="선택"
      ></fb-selectbox>
    </div>

    <div class="excel">
      <fb-button
        type="button"
        icon="excel"
        case="function"
        size="s"
        @click="openExcelDownload"
      >
        엑셀 다운로드
      </fb-button>
    </div>
  </template>
</fb-table-top>
```

## 엑셀 다운로드 {#l8-excel}

엑셀 파일은 BE가 생성합니다. FE는 마지막 조회 조건과 다운로드 유형을 모달에 전달합니다.

```ts src/composables/use/use-excel-download.ts:27-41
function createExcelParams<T = object, U = object>(
  filesDownloadTypeEnum: FileDownloadTypeEnum,
  requestParamJson: T,
  dataListJson: U[],
): ExcelDownloadPayload {
  return {
    filesDownloadTypeEnum,
    requestParamJson: JSON.stringify(requestParamJson),
    dataListJson: JSON.stringify(dataListJson),
  };
}

function setParamData<T = object>(params: T) {
  paramData.value = params;
}
```

| 반환값 | 설명 |
|---|---|
| `paramData` | 마지막 조회 파라미터. 목록 조회 시 `setParamData`로 저장 |
| `createExcelParams(type, params, list)` | 모달에 전달할 payload 생성 |
| `isOpenExcelDownload`, `openExcelDownload`, `closeExcelDownload` | 모달 표시 상태 |

```ts src/composables/views/promotions/coupon/list/index.ts:650-656
const excelDownloadPayload = computed(() => {
  return createExcelParams<GetCouponsPayload, GetCouponsItem>(
    FILES_DOWNLOAD_TYPE['COUPON'],
    paramData.value,
    couponList.value,
  );
});
```

```html src/views/desktop/manages/admin-log/logins/index.vue (축약)
<template v-if="isOpenExcelDownload">
  <fb-excel-download-modal
    :open="isOpenExcelDownload"
    :payload="excelDownloadPayload"
    :has-data-list="logList.length > 0"
    @close="closeExcelDownload"
  ></fb-excel-download-modal>
</template>
```

`fb-excel-download-modal`의 동작은 다음과 같습니다(`src/composables/modules/modals/fb-excel-download-modal.ts`).

1. 마운트 시 `checkMenuAuth`로 `DOWNLOAD` 권한을 확인합니다. 권한이 없으면 `close`를 발생시킵니다.
2. 다운로드 이력 목록을 조회합니다.
3. "파일 생성 요청" 버튼을 누르면 다운로드 사유를 입력받습니다. `has-data-list`가 `false`면 버튼이 비활성화됩니다.
4. 생성 요청 API를 호출합니다. 암호화 대상이면 비밀번호를 함께 전송합니다.
5. 대기, 처리 중 항목이 있으면 10초마다 목록을 다시 조회합니다.
6. 완료된 행의 다운로드 버튼으로 파일을 받습니다.

다운로드 유형 코드는 `src/constants/file-download-type.constants.ts`의 `FILES_DOWNLOAD_TYPE`에 있습니다. 값 형식은 `'FILES.FILES_DOWNLOAD_TYPE.COUPON'`입니다. 코드가 `UNKNOWN`이면 모달이 코드 매핑 요청 알림을 표시합니다.

### 엑셀 업로드

`useExcelUpload()`는 업로드 모달 표시 상태만 반환합니다. 업로드 로직은 `fb-excel-upload-modal`에 있습니다.

| 항목 | 값 |
|---|---|
| 필수 prop | `open`, `files-upload-type-enum` |
| 허용 확장자 | `.xlsx`, `.csv` |
| 처리 순서 | `before-upload` 실행 → `POST` 권한 확인 → 업로드 확인 → `multipart/form-data` 전송 → `upload-complete` 발생 |
| 사용 화면 | 배송 준비 목록, 카테고리 관리 |

## 조회항목 설정 {#l8-grid}

주문, 클레임, 배송 목록과 상품 전체 목록은 관리자가 컬럼 순서와 고정 컬럼 수를 저장할 수 있습니다. 화면 정보 API가 `APIGridInfo`를 반환합니다.

```ts src/types/api.types.ts:64-78
export interface APIGridSort<T = string> extends APICode<T> {
  requiredYn: boolean;
}

export interface APIGridInfo<T = string> {
  /**
   * 그리드 틀고정 값
   */
  gridFixedRowNum: number;

  /**
   * 그리드(테이블) 항목 순서
   */
  gridSort: APIGridSort<T>[];
}
```

화면은 `gridSort`의 `code` 순서대로 `columns`를 재배열하고, 앞에서 `gridFixedRowNum`개 컬럼에 `fixed: 'left'`를 지정합니다(`src/composables/views/goods/list/all/index.ts:198-235`). 설정 변경은 `fb-grid-setting-modal`이 저장하고, 저장 후 화면 정보와 목록을 다시 조회합니다.

## 더 보기 {#l8-more}

- [페이지 탭](#lesson9): 목록 검색 조건의 탭 쿼리 저장과 복원
- [공용 컴포넌트](#lesson10): `fb-search-layout`과 검색폼 슬롯 구조
- [상태 관리](#lesson6): 목록 조회의 `fetches` 상태
