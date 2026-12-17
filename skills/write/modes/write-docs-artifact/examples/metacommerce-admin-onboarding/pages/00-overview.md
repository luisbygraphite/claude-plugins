# 개요
lead: 메타커머스 어드민은 쇼핑몰 운영자가 상품, 주문, 회원을 관리하는 Vue 3 기반 SSR 웹 애플리케이션입니다.

이 문서 모음은 `metacommerce-fe-admin` 솔루션 저장소의 구조와 개발 방식을 설명합니다. 예제 화면은 관리자 설정 > 관리자 로그 > 접속 로그 화면 하나로 통일합니다.

## 시작하기 전에 {#ov-prereq}

| 이름 | 값 | 확인 위치 |
|---|---|---|
| Node.js | `22.17.0` | `package.json` 의 `engines.node` |
| pnpm | `12.3.4` | `package.json` 의 `packageManager` |
| 개발 서버 포트 | `20000` | `server.ts` 의 `PORT` |
| 로컬 도메인 | `admin.meta-commerce.local.kr` | `server.ts` 의 `devUrl`, `allowedHosts` |

로컬 실행에는 `.env/.env.development.local` 파일이 필요합니다. 이 파일은 `*.local` 규칙으로 Git 추적에서 제외되므로 팀에서 값을 전달받아 생성합니다.

```text .env/.env.development.local
VITE_DEPLOY_TYPE=LOCAL
VITE_INTERNAL_API_DOMAIN=<로컬 BE API 주소>
```

```bash 의존성 설치와 개발 서버 실행
pnpm install
pnpm run dev
```

로컬 도메인을 `127.0.0.1` 로 해석하는 hosts 설정은 저장소에 포함되어 있지 않습니다(미확인). 개발 서버 실행 후 터미널에 출력되는 주소로 접속을 확인합니다.

## 문서 구성 {#ov-docs}

| 영역 | 문서 | 내용 |
|---|---|---|
| 시작하기 | [전체 구조](#lesson1) | 솔루션 구성, 기술 스택, 폴더 구조, 화면 하나의 파일 구성 |
| 시작하기 | [SSR](#lesson2) | 서버 렌더링, Pinia 상태 전달, hydration |
| 핵심 개념 | [라우터](#lesson3) | 라우트 정의, 메뉴 권한 코드, 내비게이션 가드, 페이지 탭 |
| 핵심 개념 | [view와 composable](#lesson4) | 반응형 상태, 생명주기, 파일 쌍 규칙, parts 분할 |
| 핵심 개념 | [API 통신](#lesson5) | service 클래스, 공통 응답 구조, 에러, 공통 타입, Swagger |
| 핵심 개념 | [상태 관리](#lesson6) | `fetches` 로딩 상태, Pinia 스토어, 이벤트 버스 |
| 핵심 개념 | [폼과 검증](#lesson7) | vee-validate, `createCustomField`, 저장 흐름 |
| 화면 구성 | [테이블과 엑셀](#lesson8) | `fb-table` 컬럼 정의, 페이지네이션, 엑셀 다운로드 |
| 화면 구성 | [페이지 탭](#lesson9) | 탭 저장 구조, 쿼리 키, 탭 이동 API |
| 화면 구성 | [공용 컴포넌트](#lesson10) | `fb-*` 컴포넌트 계층, 검색 레이아웃, 모달, 전역 알림 |
| 화면 구성 | [스타일과 다국어](#lesson11) | SCSS 구조, i18n 메시지, 환경 변수, 앱 설정 |
| 운영 | [저장소와 배포](#lesson12) | 솔루션과 고객사 저장소, 브랜치, 커밋 규칙, 빌드, 배포 |

## 읽는 순서 {#ov-order}

1. 시작하기 영역에서 전체 구조와 요청 처리 순서를 확인합니다.
2. 핵심 개념 영역에서 화면 하나를 구성하는 라우트, composable, service, 상태, 폼을 순서대로 확인합니다.
3. 화면 구성 영역에서 목록 화면의 테이블, 탭, 공용 컴포넌트, 스타일을 확인합니다.
4. 운영 영역에서 커밋, 브랜치, 배포 흐름을 확인합니다.

## 표기 {#ov-notation}

| 표기 | 의미 |
|---|---|
| `경로:줄` | 저장소 루트 기준 파일 경로와 줄 번호 |
| (축약) | 원본 코드에서 설명과 무관한 줄을 생략한 발췌 |
| 추정 | 코드에서 직접 확인하지 못한 동작에 대한 판단 |
| 미확인 | 실행 환경에서 확인하지 않은 동작 |

## 더 보기 {#ov-more}

- [전체 구조](#lesson1): 솔루션 구성과 화면 하나의 파일 구성
- [SSR](#lesson2): 서버 렌더링과 hydration 순서
