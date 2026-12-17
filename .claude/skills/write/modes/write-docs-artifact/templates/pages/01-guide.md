# 설치와 구조
lead: 예제 서비스는 `src/` 아래 화면, 로직, API 호출 파일을 같은 도메인 폴더 구조로 나누어 둡니다.

## 폴더 구조 {#guide-folders}

```text src
src/
├─ views/         화면 템플릿
├─ composables/   화면 로직
└─ services/      API 호출 클래스
```

| 폴더 | 내용 |
|---|---|
| `views/` | `.vue` 화면 파일 |
| `composables/` | 화면별 상태와 함수 |
| `services/` | API 호출 클래스와 타입 |

## 설정 파일 {#guide-config}

```ts src/configs/app.config.ts (축약)
export default {
  /** 탭페이지 구현 사용 여부 */
  usePageTab: true,
  // ...
  apiPrefix: '/api',
};
```

`apiPrefix`는 브라우저에서 API를 호출할 때 붙는 경로 접두사입니다(`src/configs/app.config.ts:76`).

:::note 환경 변수 위치
환경 변수 파일은 `.env/` 폴더에 있습니다. 로컬 전용 값은 `*.local` 파일에 두고 Git에 추가하지 않습니다.
:::

## 실행 순서 {#guide-run}

1. `pnpm install` 로 의존성을 설치합니다.
2. `.env/.env.development.local` 파일을 만듭니다.
3. `pnpm run dev` 로 개발 서버를 실행합니다.

:::warn 운영 설정 주의 사항
운영 환경 변수 파일의 값은 원고에 옮기지 않습니다. 변수 이름만 적습니다.
:::

## 더 보기 {#guide-more}

- [개요](#home): 준비 사항과 문서 구성
