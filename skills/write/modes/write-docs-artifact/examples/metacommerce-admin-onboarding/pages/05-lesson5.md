# API 통신
lead: 화면은 `FBService`를 상속한 service 클래스로 BE API를 호출하고, 요청과 응답 모양은 `*.types.ts`로 고정합니다.


## 기초 개념 {#l5-basics}

### REST와 HTTP 메서드
REST API는 리소스 URL과 HTTP 메서드의 조합으로 엔드포인트를 구분합니다. 같은 `/manages/admins/abc123`이라도 메서드가 다르면 다른 엔드포인트입니다.

| 메서드 | 용도 | 데이터 전달 위치 | 예 | `src/services` 사용 횟수 |
|---|---|---|---|---|
| `get` | 조회 | URL 쿼리스트링(`?page=0&size=50`) | 접속로그 목록 조회 | 402 |
| `post` | 생성 | 요청 본문(body) | 등록 | 85 |
| `patch` | 일부 수정 | 요청 본문 | 상태값 하나 변경 | 83 |
| `put` | 전체 수정 | 요청 본문 | 관리자 정보 수정(`putAdmin`) | 65 |
| `delete` | 삭제 | URL 또는 본문 | 삭제 | 39 |

`src/services`의 메서드 지정 674건 중 402건(약 60%)이 조회(`get`)입니다.

### 클래스 상속
`class`는 같은 구조의 객체를 생성하는 생성자와 메서드를 정의합니다. `extends`로 상위 클래스를 상속하면 하위 클래스에서 상위 클래스의 `public`, `protected` 메서드를 호출할 수 있습니다. `new`는 클래스의 인스턴스를 생성합니다.

```ts
// src/services/service.ts (축약)
export default class FBService {
  protected async request<ReturnType = unknown, C = BaseExceptionCode>(payload: APIPayload, options: NetworkOptions = {}) {
    // 헤더 추가, 요청 전송, 실패 응답 판정, 세션 만료 처리
  }
}
```

```ts
// src/services/manages/log-logins.ts (축약)
export default class ManagesLogLoginsService extends FBService {
  public async getLoginLogs(payload: FBServicePayload<GetLoginLogsPayload>, options?: NetworkOptions) {
    const result = await this.request<GetLoginLogsResponse>({ method: 'get', url: '/manages/log-logins', scopes: [], data: payload }, options);
    return result.data;
  }
}
```

```ts
// src/composables/views/manages/admin-log/logins/index.ts
const pageService = new ManagesLogLoginsService();
const response = await pageService.getLoginLogs(paramData.value);
```

| 클래스 | 역할 |
|---|---|
| `FBService` | 모든 API 호출의 공통 처리. `request()`를 `protected` 메서드로 제공 |
| `ManagesLogLoginsService` | 접속로그 도메인 API의 URL과 HTTP 메서드 정의 |

### 제네릭
제네릭은 타입을 매개변수로 받는 타입 선언입니다. 선언 시점에는 `T` 같은 타입 매개변수로 두고, 사용 시점에 실제 타입을 지정합니다.

```ts
interface Wrapper<T> {
  item: T;
}

const a: Wrapper<string> = { item: 'admin01' };  // T = string
const b: Wrapper<number> = { item: 42 };         // T = number
```

목록 응답 타입 `APIList<T>`는 항목 타입만 바꿔 모든 목록 API에서 재사용합니다.

```ts
// src/types/api.types.ts
interface APIList<T> {
  content: T[];           // T 가 무엇이든 그 배열
  totalElements: number;
  totalPages: number;
  // ...
}

type GetLoginLogsResponse = APIList<LoginLogResponse>; // 접속로그 목록
type GetAdminsResponse    = APIList<AdminsListItem>;   // 관리자 목록 (예시)
```

## 요청 계층 {#l5-layers}

```text
[composable]   const response = await pageService.getLoginLogs(params)
     ↓
[service]      ManagesLogLoginsService.getLoginLogs()     URL, 메서드 지정
     ↓
[FBService]    request()                                  헤더, 에러, 세션 만료 처리
     ↓
[Network]      request()                                  중복 요청 제어, 캐시, axios 호출
     ↓
[axios]        GET /api/manages/log-logins?page=0&size=50...
     ↓
[BE]           Java Spring API
```

화면 구현 시 작성하는 계층은 composable과 service입니다. `FBService`와 `Network`는 모든 API가 공유합니다.

## service 작성 {#l5-service}

```ts
// src/services/manages/log-logins.ts
export default class ManagesLogLoginsService extends FBService {
  private readonly baseUrl = '/manages';                 // 도메인 공통 주소

  public async getLoginLogs(payload: FBServicePayload<GetLoginLogsPayload>, options?: NetworkOptions) {
    const result = await this.request<GetLoginLogsResponse>(  // ① 응답 타입 지정
      {
        method: 'get',                                    // ② HTTP 메서드
        url: `${this.baseUrl}/log-logins`,                // ③ 주소
        scopes: [],                                       // ④ 권한 범위. 현재 모든 서비스가 빈 배열
        data: payload,                                    // ⑤ 보낼 데이터
      },
      options,                                            // ⑥ 중복 요청, 캐시 옵션
    );

    return result.data;                                   // ⑦ 응답 객체의 data 필드 반환
  }
}
```

수정 API는 URL 경로에 ID를 포함하고 HTTP 메서드만 다릅니다.

```ts
// src/services/manages/admins.ts:224
public async putAdmin(adminId: string, payload: FBServicePayload<PutAdminPayload>, options?: NetworkOptions) {
  const result = await this.request<null, PutAdminErrorCode>(  // 두 번째 칸 = 이 API의 에러 코드 타입
    {
      method: 'put',
      url: `${this.baseUrl}/admins/${adminId}`,
      scopes: [],
      data: payload,
    },
    options,
  );
  return result.data;
}
```

`FBServicePayload<T>`는 `T`를 그대로 돌려주는 별칭입니다(`service.ts`의 `type Payload<D> = D`). `FBServicePayload<GetLoginLogsPayload>`는 `GetLoginLogsPayload`와 같은 타입입니다.

### 파라미터 전달

```ts
// src/libraries/network.ts:572-590 (축약)
const config: AxiosRequestConfig = {
  method,
  url: `${this.baseURL}${url}`,                    // '/api' + '/manages/log-logins'
  data,                                            // 본문
  params: 'get' === method && data ? data : null,  // get 이면 같은 data 를 쿼리스트링으로
  withCredentials: true,                           // 쿠키 함께 전송
  paramsSerializer: {
    serialize: (params) => {
      const filteredResult = filterNullUndefined(params);          // null, undefined 값 제거
      return stringify(filteredResult, { arrayFormat: 'repeat' }); // 배열은 ids=1&ids=2 형태
    },
  },
};
```

service에서는 메서드와 상관없이 `data: payload`로 적습니다. `Network`가 `get`이면 쿼리스트링으로 바꿔 보냅니다. 값이 `null`이나 `undefined` 인 항목은 쿼리스트링에서 빠집니다.

## 응답 구조 {#l5-envelope}

BE 응답은 모든 API가 같은 공통 구조를 사용합니다.

```ts
// src/libraries/network.ts:39-43
interface NetworkResponse<D = any, C = any> {
  data: D;                       // 응답 데이터
  success: boolean;              // 성공 여부
  error: ErrorData<C> | null;    // 실패 시 { errorCode, message }
}
```

```json
{
  "success": true,
  "error": null,
  "data": {
    "content": [{ "loginId": "admin01", "ip": "10.0.0.1", "...": "..." }],
    "totalElements": 128,
    "totalPages": 3
  }
}
```

위 JSON은 구조 설명용 예시입니다. 실제 값은 DevTools Network의 응답으로 확인합니다.

`FBService.request()`는 `success`와 `error`로 실패 여부를 판정해 실패면 `ServiceError`를 던지고, 성공이면 응답 객체 전체를 반환합니다. service는 `return result.data`로 `data` 필드만 반환하므로 composable은 `success`, `error` 필드를 다루지 않습니다.

## FBService 공통 처리 {#l5-fbservice}

`request()` 한 번 호출로 아래 작업이 일어납니다. 모두 `src/services/service.ts`에 있습니다.

| 순서 | 작업 | 위치 | 이유 |
|---|---|---|---|
| 1 | 서버 실행 중이면 사용자 쿠키 복사 전달 | `setSSROptionConfig()` | 서버에서 BE 호출 시에도 로그인 상태 유지([SSR](#lesson2)) |
| 2 | `X-Menu-Code` 헤더 추가 | `service.ts:155-158` | BE가 요청의 출발 메뉴로 권한 검사([라우터](#lesson3)) |
| 3 | 운영 환경이면 XSRF 토큰 확보 | `service.ts:160-165` | 보안 토큰 |
| 4 | 실제 요청 전송 | `service.ts:167` | `Network` 클래스가 axios로 전송 |
| 5 | 요청 사이에 화면이 바뀌었으면 응답 폐기 | `service.ts:170-172` | 이전 화면 데이터가 새 화면에 섞이는 것 방지 |
| 6 | 실패 응답이면 `ServiceError` 던짐 | `service.ts:174-198` | composable의 `catch`에서 일괄 처리 |
| 7 | 세션 만료면 알림 후 로그인 화면 이동 | `service.ts:180-195` | 모든 화면 공통 동작 |
| 8 | HTTP 403이면 로그인 화면 이동 | `service.ts:228-234` | 비로그인 접근 차단 |

새 API를 붙일 때 이 8가지를 직접 작성하지 않습니다. URL과 메서드만 적습니다. `FBService`를 두는 이유입니다.

## Network 옵션 {#l5-options}

service 메서드의 두 번째 인자 `options`로 요청 방식을 바꿉니다(`src/libraries/network.ts:48-63`).

| 옵션 | 기본값 | 동작 |
|---|---|---|
| `willPrevBlock` | `true` | 같은 API가 진행 중이면 새 요청을 막습니다. 버튼 연타로 같은 저장 요청이 두 번 나가는 것을 막습니다 |
| `willPrevCancel` | `false` | 같은 API가 진행 중이면 이전 요청을 취소하고 마지막 요청만 받습니다 |
| `willSameIDCancel` | `false` | 같은 `id`의 요청을 모두 취소합니다 |
| `cache` | 없음 | `{ storage: 'session', expires: 10 }`처럼 지정하면 응답을 브라우저 저장소에 보관합니다 |
| `headers` | 없음 | 헤더 추가. 파일 업로드는 `'Content-Type': 'multipart/form-data'` |

```ts
// src/stores/layout.ts:242 - 로그인 정보 조회
const result = await layoutService.getAdminInfo(undefined, {
  willPrevBlock: false,  // 탭 전환마다 호출되므로 막지 않음
  willPrevCancel: true,  // 이전 요청은 취소하고 최신 결과만 사용
});
```

:::note 같은 API 연속 호출
기본값 `willPrevBlock: true` 때문에 같은 API를 응답 전에 다시 부르면 두 번째 호출은 "진행중인 요청입니다." 에러로 끝납니다(`network.ts:597-598`). 검색 조건을 빠르게 바꾸며 다시 조회하는 화면은 `willPrevCancel: true`를 고려합니다.
:::

## 에러 종류 {#l5-errors}

| 에러 | 발생 시점 | 정의 위치 | 예 |
|---|---|---|---|
| `NetworkError` | 통신 자체가 실패 | `src/services/errors.ts` | 요청 취소, 중복 요청 차단, HTTP 4xx·5xx, 네트워크 끊김 |
| `ServiceError` | 통신은 성공했지만 BE가 `success: false` 응답 | `src/services/errors.ts` | 필수값 누락, 중복 아이디, 권한 없음 |

`ServiceError`에는 BE가 보낸 `errorCode`와 `message`가 들어 있습니다. 공통 에러 코드는 `src/configs/api.config.ts`의 `BASE_EXCEPTION_CODES`에 있습니다.

| 코드 | 의미 |
|---|---|
| `BASE.EXCEPTION.EXCEPTION_VALIDATION` | 요청 값 검증 실패 |
| `BASE.EXCEPTION.EXCEPTION_AUTH` | 권한 없음 |
| `BASE.EXCEPTION.ENTITY_NOT_FOUND` | 조회 대상 없음 |
| `ADMIN.AUTH.SESSION_EXPIRED` | 세션 만료(`ADMIN_AUTH_CODES`) |

composable은 두 에러를 같은 모양으로 받습니다.

```ts
// src/composables/views/manages/admin-log/logins/index.ts (fetchLogList 축약)
try {
  fetches.start('list');
  const response = await pageService.getLoginLogs(paramData.value);
  setLogList(response);
  fetches.success('list');
} catch (error) {
  const { isError, message } = fetches.checkError(error); // 에러 종류 판별, 메시지 추출
  if (!isError) return;                                   // 처리 대상 에러가 아니면 종료

  fetches.error('list');
  if (message) await appAlert.open(message);              // BE 메시지를 알림창으로 표시
}
```

`fetches.checkError()`의 판별 기준은 [상태 관리](#lesson6)에서 확인할 수 있습니다.

## 공통 타입 {#l5-types}

`src/types/api.types.ts`에 모든 API가 함께 쓰는 타입이 있습니다.

| 타입 | 모양 | 용도 |
|---|---|---|
| `APICode<T>` | `{ code: T; codeName: string }` | BE 코드값과 화면 표시명. 선택지, 상태값 |
| `APIPage` | `{ page: number; size: number }` | 목록 요청의 페이지 번호, 개수. `page`는 0부터 |
| `APIList<T>` | `{ content: T[]; totalElements; totalPages; ... }` | 목록 응답 |
| `APIDate` | `string`(`YYYY-MM-DD`) | 날짜 |
| `APIDateTime` | `string`(`YYYY-MM-DDTHH:MM:SS`) | 날짜와 시각 |
| `APIEncrypt` | `string` | 암호화된 ID |
| `APIPk` | `number` | 숫자 ID |

`APIDate`, `APIDateTime`은 `string`의 타입 별칭(type alias)으로 값의 형식을 명시합니다. `createDatetime: APIDateTime`은 `'2026-10-13T09:30:00'` 형식의 문자열입니다.

## types 작성 {#l5-typesfile}

서비스 파일과 짝을 이루는 `*.types.ts`는 대체로 아래 순서로 작성합니다.

```ts
// src/services/manages/log-logins.types.ts (축약)

// ① BE 코드값을 상수로 고정
const DETAIL_FILTER_CODES = {
  ID: 'ADMIN_LOGIN_LOG.DETAIL_FILTER.ID',     // 관리자 아이디
  NAME: 'ADMIN_LOGIN_LOG.DETAIL_FILTER.NAME', // 관리자명
  IP: 'ADMIN_LOGIN_LOG.DETAIL_FILTER.IP',     // 접속 IP
} as const;

// ② 상수에서 유니온 타입 생성
type DetailFilterCode = (typeof DETAIL_FILTER_CODES)[keyof typeof DETAIL_FILTER_CODES];
// = 'ADMIN_LOGIN_LOG.DETAIL_FILTER.ID' | '...NAME' | '...IP'

// ③ 화면 정보 응답
interface LoginLogsPageInfo {
  detailFilterEnumList: APICode<DetailFilterCode>[];
  dateFilterEnumList: APICode<DateFilterCode>[];
}

// ④ 요청
interface GetLoginLogsPayload extends APIPage {
  detailFilterEnum?: DetailFilterCode;   // ? = 생략 가능
  detailFilterValue?: string;
  dateFilterEnum: DateFilterCode;
  startDatetimeFilter: APIDateTime;
  endDatetimeFilter: APIDateTime;
}

// ⑤ 응답
interface LoginLogResponse {
  createDatetime: APIDateTime;
  loginId: string;
  ip: string;
  loginLogEnum: APICode;
  adminCreateDatetime: APIDateTime;
}

type GetLoginLogsResponse = APIList<LoginLogResponse>;
```

### as const와 유니온 타입
`as const`를 붙이면 TypeScript가 값을 `string`이 아니라 그 문자열 자체로 기억합니다. ②의 한 줄은 상수 객체의 값들을 모아 "이 세 문자열 중 하나"라는 타입을 만듭니다. `detailFilterEnum: 'ADMIN_LOGIN_LOG.DETAIL_FILTER.EMAIL'`처럼 없는 값을 넣으면 타입 검사에서 오류가 납니다.

:::note 신규 types 파일 규칙
신규 `*.types.ts`는 모든 선언과 멤버 바로 위에 `/** 설명 */` 한 줄을 붙이고, `...EnumList` 필드는 `APICode<XxxCode>[]`처럼 코드 유니온을 명시합니다. 팀 하네스가 작성 시점에 검사하는 규칙입니다. 기존 파일 일부는 이 규칙 이전에 작성되었습니다.
:::

## 화면 정보 API {#l5-pages}

목록 화면은 보통 목록 API 전에 **화면 정보 API**(`getPages`)를 먼저 부릅니다.

```ts
// src/services/manages/log-logins.ts
public async getPages(payload?: FBServicePayload, options?: NetworkOptions) {
  const result = await this.request<LoginLogsPageInfo>({
    method: 'get',
    url: `${this.baseUrl}/pages/log-login-list`,   // 화면 이름이 들어간 주소
    scopes: [],
  }, options);
  return result.data;
}
```

응답의 `detailFilterEnumList`가 드롭다운 선택지가 됩니다.

```html
<!-- view: code 를 값으로, codeName 을 표시명으로 -->
<fb-selectbox
  v-model="detailFilter.value"
  :options="detailFilterList"
  track-by="code"
  label="codeName"
></fb-selectbox>
```

테이블에서 `APICode`를 표시할 때는 `getEnumName()` 유틸을 씁니다.

```ts
// src/utils/api.ts:41
export const getEnumName = (codeEnum: APICode<string | null> | null | undefined, emptyText = '') => {
  if (codeEnum && 'codeName' in codeEnum) return codeEnum.codeName;
  else return emptyText;
};

// 컬럼 정의에서
formatter: (row) => getEnumName(row.loginLogEnum),   // '성공', '실패' 등 표시
```

선택지를 BE가 관리하므로 BE에 선택지가 추가되어도 FE 코드는 바뀌지 않습니다.

## Swagger 확인 {#l5-swagger}

Swagger는 BE가 자동 생성하는 API 명세서입니다. 저장소에는 JSON 사본이 있습니다.

| 항목 | 값 |
|---|---|
| 파일 | `.swagger-cache/swagger-admin-20260702.json` |
| 제목 | `BASIC JAVA API` |
| API 경로 수 | 808 |
| 생성일 | 2026-07-02(파일 이름 기준) |

접속로그 API 항목을 요약하면 아래와 같습니다.

```text
GET /manages/log-logins
  summary      접속 로그 조회
  operationId  findManageLogLoginList
  parameters
    pageable             query  필수
    detailFilterEnum     query  선택  string
    detailFilterValue    query  선택  string
    dateFilterEnum       query  필수  string
    startDatetimeFilter  query  필수  string
    endDatetimeFilter    query  필수  string
  200 응답 스키마
    createDatetime       string  접속 일시
    loginId              string  관리자 아이디
    loginLogEnum         string  상태 (LOGIN : 성공, FAIL : 실패, LOGOUT_DIRECT, LOGOUT_SESSION)
    ip                   string  접속 IP
    adminCreateDatetime  string  관리자 생성 일시
```

### FE 타입과 차이

같은 API의 Swagger 스키마와 FE 타입은 다음 3개 항목이 다릅니다.

| 항목 | Swagger 표기 | FE 타입(`log-logins.types.ts`) | 정리 |
|---|---|---|---|
| 페이지 파라미터 | `pageable` 객체 하나 | `page`, `size` 두 필드(`APIPage`) | Spring의 `pageable`은 `page`, `size` 쿼리로 풀어서 보냄 |
| 응답 최상위 | 항목 하나의 필드 | 공통 응답 구조의 `data`에 `APIList<LoginLogResponse>` | Swagger 200 스키마에 목록 타입과 공통 응답 구조가 표시되지 않음 |
| 상태값 | `loginLogEnum: string` | `loginLogEnum: APICode` | FE는 `{ code, codeName }` 객체로 받아 `getEnumName()`으로 표시 |

세 번째 차이는 기존 FE 코드가 `APICode`로 쓰고 있다는 사실에 근거합니다. 실제 응답 모양은 미확인이며, DevTools Network에서 `loginLogEnum` 값이 객체인지 확인합니다.

:::note 새 API 타입 작성 순서
Swagger로 주소, 메서드, 필드 이름을 확인합니다. 페이지, 목록, 코드값의 모양은 같은 도메인의 기존 `*.types.ts`를 따릅니다. 둘이 다르면 기존 코드 패턴과 실제 응답을 기준으로 삼습니다.
:::

FEMC 하네스에는 Swagger 캐시를 다루는 명령이 있습니다.

| 명령 | 용도 |
|---|---|
| `/swagger:search` | 캐시에서 API 검색 |
| `/swagger:update` | 로컬 API 서버에서 최신 Swagger를 받아 캐시 갱신 |

캐시 생성일이 오래되었으면 `/swagger:update`로 먼저 갱신합니다.

## API 추가 절차 {#l5-steps}

1. Swagger에서 주소, 메서드, 요청, 응답 필드를 확인합니다.
2. `*.types.ts`에 코드 상수, Payload, Response 타입을 작성합니다.
3. 같은 도메인 service 클래스에 메서드를 추가합니다. 없으면 `FBService`를 상속한 클래스를 새로 만듭니다.
4. composable에서 `new XxxService()`로 인스턴스를 만들고 `fetches`와 `try / catch`로 감싸 호출합니다.
5. DevTools Network에서 요청 주소, 쿼리, 응답 구조를 확인합니다.

## 더 보기 {#l5-more}

- [상태 관리](#lesson6): `fetches.checkError()` 판별 기준
- [폼과 검증](#lesson7): 저장 API 호출 전 폼 검증
- [테이블과 엑셀](#lesson8): 목록 API 응답을 표시하는 테이블
