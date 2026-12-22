# Dockerfile Audit — Rules Reference

이 문서는 `scripts/dockerfile_audit.py`가 탐지하는 규칙 코드, 심각도, 판정 기준, 안전한 수정 예시,
CLI·출력 스키마, 지원 문법과 한계를 정리한다.

## 심각도 단계

| Severity | 의미 | 기본 `--ci` 실패 여부 |
|---|---|---|
| `critical` | 이미지에 시크릿이 박히거나, 원격 코드를 검증 없이 실행 | 실패 (기본 `--fail-on high`) |
| `high` | 최종 이미지가 root로 실행, 시크릿 노출 경로, `:latest` 베이스 | 실패 |
| `medium` | 재현성·캐시·크기가 나빠지는 패턴(분리된 apt, `npm install`, shell form, `COPY . .` 순서 등) | 통과 (`--fail-on medium`부터 실패) |
| `low` | 권장 개선 사항(deprecated `MAINTAINER`, `RUN cd`, `HEALTHCHECK` 누락, `.dockerignore` 누락 등) | 통과 (`--fail-on low`부터 실패) |

`--fail-on {critical,high,medium,low,none}`으로 실패 기준선을 바꾼다. `--ci`가 없으면
발견이 있어도 종료 코드는 항상 `0`(리포트만 출력)이다.

## 규칙 코드

### 보안

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `SECRET_IN_ENV` | critical | `ENV` 값이 비어 있지 않고 키가 시크릿성(`PASSWORD`, `SECRET`, `TOKEN`, `API_KEY`, `ACCESS_KEY`, `PRIVATE_KEY`, `CREDENTIAL`, `CLIENT_SECRET`, `AUTH` 등)이거나 값이 자격증명 패턴(`://user:pass@`, `AKIA…`, `ghp_…`, `sk-…`, `-----BEGIN … PRIVATE KEY-----` 등) | 이미지 config와 레이어 히스토리에 시크릿이 영구 저장됨 | `ENV`에서 제거하고 런타임 주입, 또는 BuildKit `RUN --mount=type=secret,id=…,dst=/run/secrets/…` 사용 |
| `SECRET_IN_ARG` | high | `ARG NAME=default`에 시크릿성 이름 또는 시크릿 패턴의 기본값이 있음(기본값 없는 `ARG DB_PASSWORD`는 통과) | build-arg 기본값·값이 이미지 메타데이터/히스토리에 기록됨 | 기본값 제거, `--mount=type=secret` 또는 런타임 주입 |
| `SECRET_FILE_COPY` | high | `COPY`/`ADD` 소스가 `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `*.kdbx`, `id_rsa`/`id_dsa`/`id_ecdsa`/`id_ed25519`, `.npmrc`, `.netrc`, `.pypirc`, `.git-credentials`, `credentials(.json)`, `secrets.*`, `service-account*.json` | 시크릿 파일이 이미지 레이어에 포함됨 | `.dockerignore`로 제외하고 런타임 마운트/`--mount=type=secret` 사용 |
| `CURL_PIPE_SHELL` | critical | `RUN`에서 `curl`/`wget` 출력을 파이프(`\|`)로 `sh`/`bash` 등에 넘기거나 `sh <(curl …)`, `sh -c "$(curl …)"` | 검증되지 않은 원격 스크립트가 빌드 중 실행됨 | 파일로 받아 고정 체크섬/서명 검증 후 실행, 패키지 매니저 또는 멀티스테이지 `COPY --from` 사용 |
| `USER_MISSING` | high | 최종 스테이지(부모 스테이지 체인 포함)에 `USER` 없음 | 컨테이너가 root(uid 0)로 실행됨 | 사용자 생성(`adduser`/`useradd`) 후 `USER <name>` 또는 `USER 10001:10001` |
| `USER_ROOT` | high | 최종 스테이지의 유효 `USER`가 `root`, `0`, `0:0`, `root:root` 등 | 컨테이너가 root로 실행됨 | 비루트 `USER` 사용(최종 스테이지에서 설정) |
| `ADD_REMOTE_URL` | medium | `ADD` 소스가 `http://`, `https://`, `ftp://`, `git@`, `github.com/` (단 `--checksum=…` 지정은 통과) | 무결성 검증 없이 원격 콘텐츠 다운로드 | `RUN curl -fsSLo file <url> && echo "<sha256>  file" \| sha256sum -c - && tar -xzf file` 또는 `ADD --checksum=sha256:<hash>` |
| `ADD_UNNECESSARY` | low | `ADD`가 원격 URL도 로컬 tar 아카이브도 아닌 로컬 파일에 사용 | `ADD`의 암묵적 원격 다운로드·tar 자동 해제 동작이 의도치 않은 결과를 만듦 | 특별한 이유가 없으면 `COPY` 사용 |

### 재현성·안정성

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `BASE_IMAGE_LATEST` | high | `FROM image:latest` | 가변 태그로 빌드가 재현되지 않음 | `FROM <image>:<version>@sha256:<digest>` |
| `BASE_IMAGE_UNPINNED` | medium | `FROM image`에 태그·다이제스트가 없음(이전 스테이지 이름, `scratch`, `$` 변수는 제외) | 암묵적으로 `:latest`로 풀려 빌드가 재현되지 않음 | 태그+다이제스트 고정 |
| `MAINTAINER_DEPRECATED` | low | `MAINTAINER` 지시문 | deprecated | `LABEL org.opencontainers.image.authors="Name <email>"` |
| `SHELL_FORM_CMD` | medium | 최종 스테이지의 유효 `CMD`가 JSON 배열(exec form)이 아님 | `/bin/sh -c`로 실행돼 PID 1이 SIGTERM을 받지 못할 수 있음 | `CMD ["executable", "arg1", "arg2"]` |
| `SHELL_FORM_ENTRYPOINT` | medium | 최종 스테이지의 유효 `ENTRYPOINT`가 JSON 배열이 아님 | 신호 전달·종료 처리가 꼬임 | `ENTRYPOINT ["executable", "arg1"]` |
| `RUN_CD_INSTEAD_OF_WORKDIR` | low | `RUN` 안에서 `cd <path>` 사용 | 각 `RUN`은 새 셸이라 디렉터리 변경이 유지되지 않음 | `WORKDIR <path>` 사용 |
| `APT_UPDATE_SEPARATE` | medium | 한 `RUN`에 `apt-get update`만 있고 `install`/`upgrade`가 없음 | 레이어 캐시로 패키지 목록이 낡음 | `RUN apt-get update && apt-get install -y --no-install-recommends <pkgs> && rm -rf /var/lib/apt/lists/*` |
| `APT_INSTALL_WITHOUT_UPDATE` | medium | 같은 `RUN`에서 `apt-get update` 없이 `apt-get install` | 패키지 인덱스가 없거나 낡아 실패/구버전 설치 | 같은 `RUN`을 `apt-get update`로 시작 |
| `APT_NO_INSTALL_RECOMMENDS` | low | `apt-get install`에 `--no-install-recommends` 없음 | 불필요한 추천 패키지까지 설치돼 이미지가 커짐 | `--no-install-recommends`(비대화면 `-y`) 추가 |
| `APT_LISTS_NOT_CLEANED` | medium | `apt-get install`이 있는 `RUN`에 `/var/lib/apt/lists` 삭제(`rm -rf /var/lib/apt/lists/*`)가 없음 | 패키지 목록이 레이어에 남아 이미지가 커짐 | 같은 `RUN` 끝에 `&& rm -rf /var/lib/apt/lists/*` |
| `APK_NO_CACHE` | medium | `apk add`에 `--no-cache` 없음 | APK 인덱스가 레이어에 남아 이미지가 커짐 | `apk add --no-cache <pkgs>` |
| `PIP_NO_CACHE_DIR` | low | `pip install`/`pip3 install`/`python -m pip install`에 `--no-cache-dir` 없음 | 휠 캐시가 이미지에 남음 | `pip install --no-cache-dir …` 또는 해당 `RUN`에만 `PIP_NO_CACHE_DIR=1` |
| `NPM_INSTALL_NOT_CI` | medium | 전역(`-g`/`--global`)이 아닌 `npm install`/`npm i` | `package-lock.json` 무시로 설치가 비결정적 | `package*.json` 먼저 `COPY` 후 `npm ci`(런타임은 `npm ci --omit=dev`) |
| `COPY_BEFORE_DEPS` | medium | 같은 스테이지에서 `COPY . .` 뒤에 의존성 설치 `RUN`(npm/yarn/pnpm/pip/poetry/bundle/go/composer/apt/apk)이 있음 | 소스가 바뀔 때마다 의존성 캐시 레이어가 무효화됨 | 의존성 매니페스트만 먼저 `COPY` → 설치 → 나머지 소스 `COPY` |

### 런타임·위생

| Code | Severity | 트리거 | 위험 | 안전한 대안 |
|---|---|---|---|---|
| `HEALTHCHECK_MISSING` | low | 최종 스테이지(체인 포함)에 `HEALTHCHECK`가 없거나 `HEALTHCHECK NONE` | 오케스트레이터가 비정상 컨테이너를 감지 못함 | `HEALTHCHECK --interval=30s --timeout=5s CMD <probe>` |
| `DOCKERIGNORE_MISSING` | low | `COPY .`/`COPY ./` 사용인데 Dockerfile 옆에 `.dockerignore` 없음 | 빌드 컨텍스트에 `.git`, `.env`, `node_modules`까지 포함 | `.git`, `.env*`, `node_modules`, `*.pem`, `*.key` 등을 제외하는 `.dockerignore` 추가 |
| `DOCKERIGNORE_ENV_NOT_EXCLUDED` | low | `.dockerignore`는 있으나 `.env` 패턴으로 제외하지 않음(`COPY .` 사용 시) | `.env`가 이미지에 섞여 들어갈 수 있음 | `.env`, `.env.*`(예: `.env.example` 제외) 패턴 추가 |

## 안전한 멀티스테이지 기준선

```dockerfile
# syntax=docker/dockerfile:1
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-alpine AS runtime
ENV NODE_ENV=production
WORKDIR /app
COPY --from=builder /app/dist ./dist
COPY --from=builder /app/node_modules ./node_modules
USER node
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://localhost:3000/health || exit 1
CMD ["node", "dist/server.js"]
```

- `USER`/`HEALTHCHECK`/`CMD`/`ENTRYPOINT`는 **최종 스테이지** 기준으로 판정한다. 최종 스테이지가 `FROM builder`처럼 이전 스테이지를 베이스로 하면 그 체인의 지시문을 상속으로 인정한다.
- 빌더 스테이지의 `CMD`·shell form `CMD`는 최종 이미지에 영향이 없으므로 검사하지 않는다. 캐시·보안 규칙(apt/pip/npm, 시크릿, `COPY . .` 등)은 모든 스테이지에 적용한다.
- apt 패키지를 런타임 스테이지에 처음 추가할 때는 한 `RUN`으로: `RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*`.

## 절대 잡지 않는(안전으로 통과시키는) 패턴

- `DB_PASSWORD_FILE=/run/secrets/db_password`처럼 `_FILE`로 끝나는 Docker secrets 키(값만 파일 경로).
- 기본값이 없는 `ARG GITHUB_TOKEN`(빌드 시 `--secret`으로 넘기는 용도).
- `.env.example`, `.env.sample`, `.env.template`, `.env.dist`, `.env.defaults` 템플릿 파일 `COPY`.
- `id_rsa.pub` 같은 공개키 `COPY`, `*.crt` 인증서.
- `ADD local.tar.gz /tmp/`처럼 로컬 tar 아카이브 자동 해제를 위한 `ADD`.
- `ADD --checksum=sha256:<hash> https://… /tmp/`처럼 체크섬을 고정한 원격 `ADD`.
- `npm install -g pnpm` 같은 전역 설치.
- `FROM scratch`, `FROM <이전 스테이지 이름>`, `FROM ${BASE_IMAGE}`(동적), `FROM image@sha256:…`(다이제스트 고정).
- `RUN apt-get update && apt-get install -y --no-install-recommends … && rm -rf /var/lib/apt/lists/*`.
- `apk add --no-cache …`, `pip install --no-cache-dir …`, `npm ci`.
- `RUN curl -fsSL https://… -o /tmp/file` 같은 파일 다운로드(파이프 아님), `curl … | grep sh` 같은 비-셸 파이프.
- `COPY package*.json ./`처럼 매니페스트만 먼저 복사하는 패턴(`COPY . .`가 아님).
- `CMD ["…"]`, `ENTRYPOINT ["…"]` exec form.
- `USER 10001:10001`, `USER app` 같은 비루트 사용자.

## CLI

```bash
python3 scripts/dockerfile_audit.py Dockerfile
python3 scripts/dockerfile_audit.py Dockerfile --format json
python3 scripts/dockerfile_audit.py . --format markdown > report.md
python3 scripts/dockerfile_audit.py Dockerfile --ci
python3 scripts/dockerfile_audit.py Dockerfile --ci --fail-on critical
python3 scripts/dockerfile_audit.py Dockerfile --ignore DOCKERIGNORE_MISSING,HEALTHCHECK_MISSING
```

| Flag | 기본값 | 설명 |
|---|---|---|
| `paths...` | (없음) | Dockerfile 파일 또는 디렉터리(`Dockerfile`, `Dockerfile.*`, `*.dockerfile` 재귀 수집, 정렬) |
| `--format` | `text` | `text` \| `json` \| `markdown` |
| `--ci` | off | `--fail-on` 이상 발견 시 exit `1` |
| `--fail-on` | `high` | `critical` \| `high` \| `medium` \| `low` \| `none` |
| `--ignore` | 없음 | 쉼표 구분 규칙 코드 무시(반복 가능, 대소문자 무시) |

## 종료 코드

| Code | 의미 |
|---|---|
| `0` | `--fail-on` 이상 발견 없음 (또는 `--ci` 미사용) |
| `1` | `--ci` 사용 중 `--fail-on` 이상 발견 |
| `2` | 사용법 오류, 경로 없음, Dockerfile 없음, 읽기/UTF-8 디코딩 실패, `FROM` 없음 |

## 출력 스키마 (`--format json`)

```json
{
  "ok": false,
  "version": "1.0.0",
  "fail_on": "high",
  "files": [
    {
      "path": "Dockerfile",
      "final_stage": "runtime",
      "dockerignore": "found",
      "stages": [
        {"index": 1, "name": "builder", "base": "node:20-alpine", "final": false, "from_line": 2},
        {"index": 2, "name": "runtime", "base": "node:20-alpine", "final": true, "from_line": 9}
      ]
    }
  ],
  "counts": {"critical": 0, "high": 1, "medium": 1, "low": 1, "total": 3},
  "findings": [
    {
      "severity": "high",
      "code": "USER_MISSING",
      "message": "Final stage sets no USER - the container runs as root (uid 0).",
      "file": "Dockerfile",
      "line": 9,
      "stage": "runtime",
      "instruction": "FROM",
      "suggestion": "Create a dedicated user ..."
    }
  ]
}
```

- `ok`는 `--fail-on` 기준으로 실패가 없을 때만 `true`.
- `stage`는 `FROM ... AS name` 이름, 없으면 `stage<N>`. `FROM` 전역 `ARG`는 `-`.
- `dockerignore`는 `found` / `missing` / `not-needed`(COPY . 미사용) 중 하나.
- 입력 오류(exit `2`) 시 `{"ok": false, "version": "...", "error": "..."}`를 stdout에, 메시지를 stderr에 출력한다.

## 지원 문법과 한계

- 단일 Python 3.9+ 표준 라이브러리만 사용한다. 네트워크·서드파티 의존성 없음.
- 지원: 줄바꿈 `\` 연결(또는 `# escape=` 문자), 전체 줄 `#` 주석, BuildKit heredoc(`<<EOF`/`<<-EOF`), `FROM --platform=… image AS name`, `COPY`/`ADD`의 `[...]` JSON 형식과 `--from`/`--chown`/`--chmod`/`--checksum` 플래그, `RUN`의 `--mount`/`--network` 플래그, `ENV key=value` 다중 쌍과 레거시 `ENV key value` 형식, `ARG NAME[=default]`.
- `RUN` 명령은 실행하지 않는다. 셸 문법(변수 확장, 조건문, 함수)을 평가하지 않고 명령 문자열의 정적 패턴만 본다.
- `COPY`/`ADD`의 실제 파일 존재 여부와 `.dockerignore`의 전체 규칙(글롭 매칭)은 판단하지 않는다. Dockerfile 옆 `.dockerignore`에 `.env` 패턴이 있는지만 본다.
- `FROM ${BASE}`처럼 변수로 동적으로 정해지는 베이스 태그, 멀티플랫폼별 조건부 `FROM`, 상속 체인 밖(`COPY --from=other`)의 스테이지 설정은 판단하지 않는다.
- `RUN` 안의 `apt-get install`은 `apt`/`apt-get` 둘 다 인식한다. `pip`/`npm`의 버전·플래그 변형은 흔한 형태만 인식한다.
- 결과는 결정적이다: 입력이 같으면 같은 순서(파일 → 줄 → 심각도 → 코드 → 스테이지 → 지시문)로 출력된다.
