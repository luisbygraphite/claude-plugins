# 스타일과 다국어
lead: 스타일은 Vite가 모든 SCSS에 주입하는 변수와 mixin을 기반으로 컴포넌트별 파일에 작성하고, 문구는 `src/i18n/ko/messages.ts`, 환경별 값은 `.env/` 파일로 관리합니다.

## 스타일 구조 {#l11-styles}

```text src/styles
src/styles/
├─ global.scss            모든 SCSS 파일 상단에 주입
├─ base/
│  ├─ variables.scss      SCSS 변수
│  ├─ mixins.scss         mixin
│  ├─ css_variables.css   CSS 사용자 정의 속성
│  ├─ fonts.css
│  └─ reset.scss
└─ desktop/
   ├─ app.scss            전역 스타일 진입점
   ├─ common/             공통 레이아웃, 아이콘
   ├─ components/         공용 컴포넌트 스타일(96개)
   └─ goods/, orders/ …   화면별 스타일
```

`src/styles` 아래 `.scss` 파일은 200개입니다.

### 전역 주입

```scss src/styles/global.scss:1-12
/**
 * Created by Forbiz on 2023.03
 *
 * [global.scss]
 * - vite.config.ts에 설정
 * - 모든 scss파일 상단에 주입되는 scss
 *
 * - *주의* 
 * - 변수가 아닌 실제 스타일을 넣으면 안됩니다.
 */
@import '@/styles/base/variables.scss';
@import '@/styles/base/mixins.scss';
```

```ts vite.config.ts:6-11
css: {
  preprocessorOptions: {
    scss: {
      additionalData: '@import "/src/styles/global.scss";',
    },
  },
```

`additionalData`는 모든 SCSS 파일 앞에 `global.scss`를 붙여 컴파일합니다. 컴포넌트 SCSS는 import 없이 `$grey100` 같은 변수와 `@include fontcss(...)` 같은 mixin을 사용할 수 있습니다. `global.scss`에 실제 CSS 규칙을 넣으면 모든 파일에 중복 출력되므로 변수와 mixin만 둡니다.

### CSS 변수와 SCSS 변수

색상과 레이아웃 값은 `css_variables.css`에 CSS 사용자 정의 속성으로 정의하고, `variables.scss`의 SCSS 변수가 이를 참조합니다(예: `$pcolor: var(--p-dark);`). `css_variables.css`는 `src/entry-client.ts`에서 한 번만 불러옵니다.

| CSS 변수 | 값 | SCSS 변수 |
|---|---|---|
| `--p-dark` | `#1e4994` | `$pcolor` |
| `--black` | `#1e1e1f` | `$black` |
| `--grey50` | `#f4f5f7` | `$grey50` |
| `--red` | `#f52516` | `$red` |

### 타이포그래피

글꼴 크기, 굵기, 줄 높이는 `fontcss` mixin으로 지정합니다(186회 사용). 인자는 `<글꼴>_<크기>_<굵기>` 형식입니다.

| 인자 | 의미 | 사용 수 |
|---|---|---|
| `n_13_r` | 본문 글꼴 13px regular | 54 |
| `n_13_m` | 본문 글꼴 13px medium | 21 |
| `en_13_r` | 영문 글꼴 13px regular | 16 |

```scss src/styles/desktop/components/layouts/search/fb-search-item.scss:3-25
.fb {
  &__search-item {
    position: relative;
    display: flex;
    flex: 1 1;

    &__title {
      display: flex;
      flex: 0 0 202px;
      align-items: center;
      padding: 8px 16px;
      border-right: 1px solid $grey100;
      background: $grey50;

      .title {
        &__text {
          display: flex;
          align-items: center;
          min-height: 28px;
          word-break: break-all;
          color: $black;
          @include fontcss('n_13_r');
        }
```

`sass-rem` 패키지는 `mixins.scss`에서 import 하지만 mixin 파일 밖에서 `rem()` 사용은 0건입니다.

## 컴포넌트 스타일 {#l11-component}

컴포넌트 스타일은 `src/styles/desktop/components/` 아래 컴포넌트와 같은 경로의 SCSS 파일에 작성하고, `.vue`의 scoped 스타일에서 import 합니다.

```html src/components/desktop/layouts/search/fb-search-layout.vue:117-119
<style lang="scss" scoped>
  @import '@/styles/desktop/components/layouts/search/fb-search-layout.scss';
</style>
```

| 항목 | 규칙 |
|---|---|
| 스타일 태그 | `<style lang="scss" scoped>` (456개 `.vue` 중 433개) |
| 루트 선택자 | `.fb { }` 아래 중첩(컴포넌트 SCSS 96개 중 85개) |
| 클래스 이름 | `.fb__블록__요소`, 상태는 `--수식어`. 예: `fb__search-item__cont--more` |
| 화면 스타일 | `src/styles/desktop/<도메인>/` 아래 화면별 파일 |
| 전역 스타일 | `src/views/desktop/middleware.vue`가 `app.scss`를 import |

화면 `.vue` 301개 중 108개만 화면 SCSS를 import 하고, 나머지는 빈 스타일 태그입니다. 화면 전용 스타일이 필요할 때만 파일을 만듭니다.

## 다국어 {#l11-i18n}

문구는 `src/i18n/ko/messages.ts`의 함수가 반환하는 객체에 그룹별로 정의합니다.

| 그룹 | 키 수 | 용도 |
|---|---|---|
| `validation` | 23 | 폼 검증 메시지 |
| `alert` | 188 | 알림 창 문구 |
| `confirm` | 42 | 확인 창 문구 |
| `feedback` | 8 | 입력란 하단 안내 |
| `file` | 6 | 파일 업로드 안내 |

키 이름은 의미형(`saveSuccess`)과 번호형(`'001'`)이 함께 쓰입니다. 번호형 그룹에 문구를 추가할 때는 마지막 번호 다음 번호를 사용합니다.

```ts src/plugins/fb-i18n.ts:4-21
async function importMessages(lang: Lang = LANG.KO) {
  return (await import(`../i18n/${lang}/messages.ts`)).default();
}

export default async function createFbI18n({ lang = LANG.KO }: { lang: Lang }) {
  const messages = await importMessages(lang);

  return createI18n<false>({
    // you must set `false`, to use Composition API
    legacy: false,
    locale: lang,
    globalInjection: true,
    fallbackLocale: LANG.KO,
    messages: {
      [lang]: messages,
    },
  });
}
```

언어는 `common` 스토어의 `lang`이며 `'ko'`로 고정되어 있습니다(`src/stores/common.ts:27`). `src/i18n/en/messages.ts`는 키 구조가 한국어 파일과 다르고 사용되지 않습니다(추정).

### 문구 사용

| 위치 | 방법 |
|---|---|
| composable | `const messages = useI18n();` 후 `messages.t('alert.saveSuccess')` |
| 변수 포함 문구 | `messages.t('validation.textLimit', { n: 100 })` |
| service 클래스 | `koMessages().alert.sessionExpired`. setup 밖에서 `useI18n()`을 호출할 수 없어 함수를 직접 호출 |
| 템플릿 | 사용하지 않음. 문구는 composable에서 만들어 전달 |

`messages.t(` 호출은 1,387줄이고 템플릿의 `$t(` 호출은 0건입니다.

## 날짜 형식 {#l11-date}

날짜는 dayjs를 사용하며 `src/main.ts`가 언어별 로케일을 적용합니다. 화면에서 dayjs를 직접 포맷하지 않고 `src/utils/date.ts`의 `formatDate`를 사용합니다.

| `formatDate(d, type)`의 `type` | 포맷 | 용도 |
|---|---|---|
| `'apiTime'`(기본값) | `YYYY-MM-DD[T]HH:mm:ss` | API 요청 값 |
| `'apiDate'` | `YYYY-MM-DD` | API 요청 값 |
| `'datetime'` | `L HH:mm:ss` | 화면 표시 |
| `'date'` | `L` | 화면 표시 |
| `'time'` | `HH:mm:ss` | 화면 표시 |

`L`은 로케일별 날짜 형식입니다. 값이 `null`, `undefined`, 빈 문자열이면 빈 문자열을 반환합니다. `getToday('start')`, `getToday('end')`는 오늘 `00:00:00`, `23:59:59`를 `apiTime` 형식으로 반환하며 기간 검색 기본값에 사용합니다.

## 환경 변수 {#l11-env}

환경 변수 파일은 `.env/` 폴더에 있습니다. `vite.config.*.ts`의 `envDir: '.env'`가 이 폴더를 지정합니다.

| 파일 | Git 추적 | `VITE_DEPLOY_TYPE` |
|---|---|---|
| `.env.development` | 추적 | `DEV` |
| `.env.staging` | 추적 | `STAGE` |
| `.env.production` | 추적 | `PROD` |
| `.env.development.local` | 제외(`*.local`) | `LOCAL` |
| `.env.production.local` | 제외(`*.local`) | `LOCAL` |

| 변수 | 설명 |
|---|---|
| `VITE_DEPLOY_TYPE` | 배포 환경. `LOCAL`, `DEV`, `STAGE`, `PROD` |
| `VITE_INTERNAL_API_DOMAIN` | SSR에서 BE를 호출하는 내부 주소 |

Vite는 `.local` 파일 값을 같은 모드의 기본 파일보다 우선 적용합니다. 두 `.local` 파일이 있는 개발 환경에서는 `pnpm run dev`(development 모드)와 `pnpm run build`(production 모드) 모두 `LOCAL`로 동작합니다. `STAGE` 빌드에서 `staging` 모드를 선택하는 위치는 저장소에 없습니다(미확인).

### 환경 판별 함수

```ts src/utils/index.ts:224-245
// #region ssr, csr, 개발 환경 관련 유틸
export const isSSR = () => import.meta.env.SSR;

export const isCSR = () => !isSSR();

export const isProd = () => import.meta.env.PROD;

export const isDev = () => import.meta.env.DEV;

export const viteMode = () => import.meta.env.MODE;

export const viteDeployMode = () => import.meta.env.VITE_DEPLOY_TYPE;

// 배포 타입 기준 이메일 인증 스킵 환경 판별
export const isEmailAuthSkipEnv = () => {
  return ['LOCAL', 'DEV'].includes(viteDeployMode());
};

export const isLocal = () => ['LOCAL'].includes(viteDeployMode());

// export const getDeployType = () =>
// #endregion
```

| 사용 위치 | 동작 |
|---|---|
| `src/router/index.ts:53` | `LOCAL`에서만 guide, demo 경로 허용 |
| `src/router/index.ts:62` | `LOCAL`, `DEV`에서 이메일 인증 생략 |
| `src/services/service.ts:160` | `STAGE`, `PROD`에서 XSRF 토큰 확보 |
| `src/main.ts:114` | `LOCAL`, `DEV`에서 `window.router`, `window.tabStore` 노출 |
| `src/composables/app.ts:71` | `LOCAL`에서 페이지 이탈 경고 생략 |

`src/env.d.ts`에는 `VITE_INTERNAL_API_DOMAIN` 타입 선언이 없습니다. 새 환경 변수를 추가하면 `ImportMetaEnv` 인터페이스에 함께 선언합니다.

## 앱 설정 {#l11-config}

`src/configs/app.config.ts`는 코드로 관리하는 앱 설정입니다.

| 키 | 값 | 설명 |
|---|---|---|
| `usePageTab` | `true` | 페이지 탭 방식 사용 |
| `routerAccess` | 객체 | 로그인 상태별 접근 허용 라우트 목록([라우터](#lesson3)) |
| `useAuthsCheckExpire` | `false` | 메뉴 권한 확인 결과 캐시 사용 |
| `authsCheckExpire` | `1` | 권한 캐시 유지 시간(분) |
| `internalApiDomain` | `VITE_INTERNAL_API_DOMAIN` | SSR 요청 기본 주소 |
| `apiPrefix` | `'/api'` | 브라우저 요청 기본 주소 |
| `TELEPORT_TARGET` | `'#teleported'` | 모달, 셀렉트 목록의 teleport 대상(named export) |

## 더 보기 {#l11-more}

- [공용 컴포넌트](#lesson10): 컴포넌트와 스타일 파일의 경로 대응
- [저장소와 배포](#lesson12): 배포 환경별 빌드와 실행
- [SSR](#lesson2): `VITE_INTERNAL_API_DOMAIN`을 사용하는 서버 요청
