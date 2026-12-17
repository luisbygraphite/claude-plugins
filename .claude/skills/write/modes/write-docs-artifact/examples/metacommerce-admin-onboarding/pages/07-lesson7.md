# 폼과 검증
lead: 폼 필드는 vee-validate `useField`를 감싼 `createCustomField`로 만들고, `useForm`의 `handleSubmit`으로 검증과 제출을 처리합니다.

## 동작 방식 {#l7-how}

| 구성 요소 | 위치 | 역할 |
|---|---|---|
| `useForm` | vee-validate | 폼 컨텍스트 생성. `handleSubmit`, `resetForm`, `validateField` 제공 |
| `createCustomField` | `src/composables/use/use-custom-field.ts` | `useField`를 감싸 필드 하나 생성. 값, 검증 상태, 에러 메시지 반환 |
| 검증 함수 | 화면 composable | 값을 받아 `true` 또는 에러 메시지 문자열 반환 |
| `defineRule` 규칙 | `src/plugins/fb-validate-rules.ts` | 문자열로 참조하는 공통 규칙(`'required'` 등) |
| `useValidationError` | `src/composables/use/use-validation-error.ts` | 검증 실패 알림과 첫 에러 필드로 포커스 이동 |

같은 composable에서 `useForm`을 먼저 호출하면 이후 `createCustomField`로 만든 필드가 그 폼에 등록됩니다(vee-validate 동작 기준). `createCustomField`는 230개 파일, `useForm`은 224개 파일에서 사용합니다.

## createCustomField {#l7-field}

```ts src/composables/use/use-custom-field.ts:23-38
export default function createCustomField<TValue = unknown>(
  name: string,
  rules?: RuleExpression<TValue>,
  opts?: Partial<FieldOptions<TValue>>,
  additional?: AdditionalOptions,
) {
  const isRequired = additional?.required ?? true;

  const field = useField(name, rules, {
    // NOTI: validateOnValueUpdate 옵션 false로 선언해야 값 입력할 때 바로 검증이 실행되지 않습니다.
    // 실시간 검증을 기본적으로 사용하지 않아서 false로 설정했습니다.
    // 각 필드를 포커스 아웃 시 검증하려면 검증하고 싶은 엘리먼트나 컴포넌트에 blur 이벤트를 추가하고, useForm에서 가져오는 validateField를
    // 실행해줘야합니다. (login-form.vue 참고)
    validateOnValueUpdate: false,
    ...opts,
  });
```

| 파라미터 | 설명 |
|---|---|
| `name` | 필드 이름. `useForm`의 값 객체 키 |
| `rules` | 검증 함수 또는 `'required'` 같은 규칙 문자열 |
| `opts` | vee-validate `FieldOptions`. 보통 `initialValue` 지정 |
| `additional` | `required`, `min`, `max`, `placeholder`, `regex`. 반환 객체에 그대로 포함 |

반환 객체의 주요 필드는 다음과 같습니다.

| 필드 | 설명 |
|---|---|
| `value` | 필드 값. `v-model`에 연결 |
| `name` | 필드 이름 |
| `validate()` | 필드 검증 실행 |
| `isError` | 검증을 실행했고 에러가 있으면 `true` |
| `isSuccess` | 검증 성공 여부 |
| `errorMessage`, `errorMessages` | 첫 에러 문구(문자열), 전체 에러 문구(배열) |
| `isDirty` | 초기값 대비 변경 여부 |

`validateOnValueUpdate: false`이므로 입력 중에는 검증하지 않습니다. 포커스 이탈 시 검증하려면 `@blur="field.validate()"`를 연결합니다.

`createCustomField`의 반환값은 `reactive`로 감싸 사용합니다. `reactive`가 내부 ref를 풀기 때문에 템플릿에서 `v-model="searchText.value"`로 바인딩할 수 있습니다.

## 검증 규칙 {#l7-rules}

검증 함수는 값을 받아 통과하면 `true`, 실패하면 에러 메시지 문자열을 반환합니다. 규칙 정의 방식은 두 가지입니다.

### 필드별 규칙

`createValidationSchema`로 규칙 객체를 만들고 필드 생성 시 전달합니다. 목록 화면의 검색폼이 이 방식을 사용합니다.

```ts src/composables/views/manages/admin-log/logins/index.ts:113-140 (축약)
const { handleSubmit: veeHandleSubmit, resetForm: veeResetForm, values: formValues } = useForm<SearchForm>();

const validationSchema = createValidationSchema<SearchForm>({
  searchText(value: SearchForm['searchText']) {
    if (!detailFilter.value) {
      return true;
    }

    if (isEmpty(value)) {
      return messages.t('validation.required');
    }

    return true;
  },
} as const);

const searchText = reactive(
  createCustomField<SearchForm['searchText']>('searchText', validationSchema.searchText, {
    initialValue: '',
  }),
);
```

`createValidationSchema`는 받은 객체를 그대로 반환하는 타입 헬퍼입니다(`use-custom-field.ts:113-115`). 키 이름과 값 타입을 `SearchForm` 기준으로 검사합니다.

### 폼 단위 규칙

`useForm`의 `validationSchema` 옵션에 모든 규칙을 전달하고, 필드는 `createCustomField(name, undefined, ...)`로 만듭니다. 등록·수정 화면이 이 방식을 사용합니다.

```ts src/composables/views/manages/admins/detail/index.ts:169-188 (축약)
const {
  handleSubmit: veeHandleSubmit,
  validateField,
  resetForm,
} = useForm<AdminForm>({
  validationSchema: {
    loginId: (value: AdminForm['loginId']) => {
      if (isEditPage.value) return true;

      if (isEmpty(value)) {
        return messages.t('validation.required');
      }

      if (!validateId(value)) {
        return '아이디 입력조건을 다시 확인해주세요.';
      }

      return true;
    },
    // ...
    menuAuthTemplate: 'required',
  },
});
```

### 공통 규칙

`src/plugins/fb-validate-rules.ts`는 `defineRule`로 문자열 규칙 5개를 등록합니다. 등록 위치는 `src/composables/app.ts:60-61`입니다.

| 규칙 | 메시지 |
|---|---|
| `required` | `validation.required` |
| `password` | `validation.password` |
| `email` | 영문 고정 문구 `This field must be a valid email` |
| `minMax` | 영문 고정 문구 |
| `confirmed:@필드` | `validation.passwordConfirm`, `validation.newPasswordRequired` |

규칙 문자열 사용은 `'required'` 14개 파일, `'confirmed:@password'` 1개 파일입니다.

## 제출 흐름 {#l7-submit}

`useForm`의 `handleSubmit(onValid, onInvalid)`은 전체 필드를 검증한 뒤 결과에 따라 두 함수 중 하나를 호출합니다.

### 검색폼

```ts src/composables/views/manages/admin-log/logins/index.ts:301-317
const onValidSuccess = (values: SearchForm) => {
  if (fetches.isIng('list')) {
    return;
  }

  setSearchParams(values);

  pagination.page = 1;

  fetchLogList();
};

const onValidFail = () => {
  appAlert.open(messages.t('alert.emptySearchInput'));
};

const handleSubmit = veeHandleSubmit(onValidSuccess, onValidFail);
```

템플릿은 `<fb-search-form @submit="handleSubmit" @reset="resetForm">`로 연결합니다. 초기화는 `veeResetForm({ values: {...} })`로 모든 필드 값을 지정합니다.

### 등록·수정 폼

관리자 등록·수정 화면의 저장 순서는 다음과 같습니다.

1. `<fb-form-layout @submit="submitForm">`이 제출 이벤트를 발생시킵니다.
2. `veeHandleSubmit`이 전체 필드를 검증합니다.
3. 검증에 실패하면 `alertAndFocusField`가 알림을 표시하고 첫 에러 필드로 이동합니다.
4. 검증에 통과하면 등록은 `postAdmin`, 수정은 `putAdmin`을 호출합니다.
5. 등록 성공 시 `alert.119` 알림을 표시합니다.
6. `pageTabAction.saveTab()`이 `confirm.pageSave`(저장 완료, 탭 닫기 확인)를 표시합니다.
7. 확인하면 탭을 닫습니다. 취소하면 등록은 수정 화면으로 탭을 교체하고, 수정은 탭을 새로 고칩니다.

저장 전 확인 창은 이 화면에 없습니다. 확인 창은 저장 성공 뒤 `saveTab()` 안에서 표시합니다.

```ts src/composables/views/manages/admins/detail/index.ts:750-792 (축약)
const onValidSuccess = async (values: AdminForm) => {
  const isIdValid = isEditPage.value ? true : loginIdValidateResult.value.isSuccess;
  const isEmailValid = isEditPage.value && !email.isDirty ? true : emailValidateResult.value.isSuccess;

  const isValid = isIdValid && isEmailValid;

  if (!isValid) {
    // ...
    return;
  }

  const apiParams = createApiParams(values, isEditPage.value);

  if (isEditPage.value) {
    await putAdmin(adminId.value as string, apiParams as PutAdminPayload);

    if (fetches.isSuccess('putAdmin')) {
      pageTabAction.saveTab();
    }

    return;
  }

  await postAdmin(apiParams as PostAdminPayload);

  if (fetches.isSuccess('postAdmin')) {
    await appAlert.open(messages.t('alert.119'));
    await pageTabAction.saveTab(postAdminIdEncrypt.value);
  }
};

const onValidFail = async (values: InvalidSubmissionContext<AdminForm>) => {
  await alertAndFocusField([values]);
};

const submitForm = veeHandleSubmit(onValidSuccess, onValidFail);
```

```ts src/composables/use/use-page-tab-action.ts:280-300
const saveTab = async (id?: APIPk | APIEncrypt, dynamicParam?: object) => {
  const isOk = (await appConfirm.open(messages.t('confirm.pageSave'))).isOk;

  if (isOk) {
    deleteTab(activePageTab.value);
    return;
  }

  // 최초 등록 후 탭 유지
  if (id) {
    replaceTab({
      name: activePageTab.value.name ?? undefined,
      // NOTI: id 이외에 다른 params 값을 받을 경우 함수 호출하는 곳에서 객체로 넘겨받도록 처리
      // ex) adminId, companyId
      params: { id, ...dynamicParam, type: 'edit' },
    });
  } else {
    // 수정 페이지일 경우 화면 새로고침
    reloadTab();
  }
};
```

취소 버튼은 `pageTabAction.closeTab()`을 호출합니다. `closeTab()`은 `confirm.cancelSave` 확인 후 현재 탭을 닫습니다.

## 에러 표시 {#l7-errors}

### fb-input 연결

| prop | 연결 값 | 설명 |
|---|---|---|
| `v-model` | `field.value` | 입력값 |
| `name` | `field.name` | input 요소의 `name` 속성 |
| `is-error`, `is-success` | `field.isError`, `field.isSuccess` | 입력란 테두리 상태와 `.is-error` 클래스 |
| `error-message` | `field.errorMessages` | 문자열 배열. 입력란 아래 메시지 목록 렌더링 |
| `maxlength` | `field.max` | `additional.max` 값 |
| `allowed-regex` | `field.regex` | 입력 허용 문자 정규식 |

```html src/views/desktop/manages/admins/detail/index.vue:94-118 (축약)
<fb-input
  v-model="name.value"
  :name="name.name"
  :maxlength="name.max"
  :is-success="name.isSuccess"
  :is-error="name.isError"
  :allowed-regex="name.regex"
  :id="name.name"
  type="text"
  size="l"
  @blur="name.validate()"
></fb-input>

<template #messages>
  <fb-feedback-message
    v-if="name.isError"
    :is-error="name.isError"
    :is-success="name.isSuccess"
  >
    {{ name.errorMessage }}
  </fb-feedback-message>
</template>
```

대부분의 화면은 `error-message` prop 대신 `fb-form-item`의 `#messages` 슬롯에 `fb-feedback-message`를 둡니다(128개 `.vue` 파일).

### 첫 에러 필드 이동

`alertAndFocusField`는 `alert.validationFailed` 알림을 표시하고, 문서의 첫 `.is-error` 요소로 스크롤하고 포커스합니다.

```ts src/composables/use/use-validation-error.ts:31-58 (축약)
const alertAndFocusField = async (valids: any[], editorRef?: EditorInstance | EditorInstance[]) => {
  await appAlert.open(messages.t('alert.validationFailed'));
  // ...
  const elements = document.querySelectorAll(`.is-error`);

  if (elements.length > 0) {
    const element = elements[0];

    // 포커스 대상요소가 화면에 보이지 않을 경우에 스크롤
    if (element && !isElementInViewport(element as HTMLElement)) {
      (element as HTMLElement).scrollIntoView();
      window.scrollBy(0, -150);
    }

    (element as HTMLElement).focus();
```

`fb-input`과 `fb-feedback-message`는 에러 상태에서 `.is-error` 클래스를 붙입니다. 첫 번째 인자 `valids`는 현재 구현에서 사용하지 않습니다.

## 검증 메시지 {#l7-messages}

검증 메시지는 `src/i18n/ko/messages.ts`의 `validation` 그룹에 있습니다.

```ts src/i18n/ko/messages.ts:12-27 (축약)
validation: {
  required: '필수 항목입니다.',
  requiredItem: '{name}을/를 입력해 주세요.',
  onlyNumber: '숫자만 입력 가능합니다.',
  textLimit: '최대 {n}자까지 입력 가능합니다.',
  password: '비밀번호는 8자 이상, 16자 이하 영문자, 숫자 및 특수문자를 조합해서 입력해 주세요.',
  passwordConfirm: '변경할 비밀번호가 일치하지 않습니다.',
  emailForm: '올바른 이메일 형식이 아닙니다.',
  // ...
},
```

composable에서는 `const messages = useI18n();`로 꺼내 `messages.t('validation.required')`로 사용합니다. 자세한 내용은 [스타일과 다국어](#lesson11)를 참고합니다.

## parts 폼 검증 {#l7-parts}

parts로 나눈 화면은 자식 컴포넌트마다 `useForm`을 따로 호출해 폼 컨텍스트를 분리합니다. 부모는 각 자식의 검증 결과를 모아 함께 판정합니다.

1. 자식 composable이 `groupSubmitForm(handleSubmit)`을 실행하는 함수를 `exportValidateResult()`로 반환합니다.
2. 자식 `.vue`가 `defineExpose(exportValidateResult())`로 공개합니다.
3. 부모가 템플릿 ref로 자식의 `veeSubmitResult()`를 호출합니다.
4. 모든 결과의 `isSuccess`가 `true`이면 `values`를 합쳐 API를 호출합니다.

```ts src/composables/views/basic-configs/alert/detail/parts/mail-config-form.ts:61-125 (축약)
const { handleSubmit: veeHandleSubmit } = useForm<MailConfigForm>();
// ...
const exportValidateResult = () => {
  return {
    veeSubmitResult: async () => await groupSubmitForm<MailConfigForm>(veeHandleSubmit),
  };
};
```

```ts src/composables/views/basic-configs/alert/detail/index.ts:216-239 (축약)
const submitForm = async () => {
  const mailConfigFormValid = await mailConfigFormRef.value?.veeSubmitResult();
  const smsAlimtalkConfigFormValid = await smsAlimtalkConfigFormRef.value?.veeSubmitResult();

  const isAllValid = mailConfigFormValid?.isSuccess && smsAlimtalkConfigFormValid?.isSuccess;

  if (!isAllValid) {
    await alertAndFocusField([mailConfigFormValid, smsAlimtalkConfigFormValid]);

    return;
  }

  const alertForm: AlertForm = {
    mailConfig: mailConfigFormValid.values,
    smsAlimtalkConfig: smsAlimtalkConfigFormValid.values,
  };

  const apiParams = createApiParams(alertForm);

  await putAlertAutoSendConfig(Number(autoSendConfigId.value), apiParams);

  if (fetches.isSuccess('putAlertAutoSendConfig')) {
    pageTabAction.saveTab();
  }
};
```

`groupSubmitForm`은 `handleSubmit`의 성공, 실패 콜백 결과를 `{ isSuccess, values, errors }` 객체로 반환합니다(`use-custom-field.ts:117-139`). 이 패턴은 29개 파일에서 사용합니다(`.veeSubmitResult()` 검색 기준).

## 더 보기 {#l7-more}

- [상태 관리](#lesson6): 저장 요청의 `fetches` 상태와 `checkError`
- [페이지 탭](#lesson9): 저장 후 `saveTab`, `replaceTab`의 탭 처리
- [공용 컴포넌트](#lesson10): `fb-form-layout`, `fb-form-item` 슬롯 구조
