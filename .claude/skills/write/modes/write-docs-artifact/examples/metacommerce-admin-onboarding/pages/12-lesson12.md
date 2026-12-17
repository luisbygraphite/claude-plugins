# 저장소와 배포
lead: 어드민 코드는 작업 브랜치에서 커밋 규칙 검사를 통과한 뒤 `develop` 에 병합되고, 빌드 산출물은 Docker 이미지 안에서 pm2로 실행됩니다.

## 저장소 구성 {#l12-repos}

| 저장소 | 종류 | 원격 | 역할 |
|---|---|---|---|
| `metacommerce-fe-admin` | 솔루션 | Bitbucket | 모든 고객사가 공유하는 원본 |
| `global-metacommerce-fe-admin` | 고객사 | Bitbucket | 고객사 전용 수정 반영 |
| `babybonjuk-metacommerce-fe-admin` | 고객사 | Gitea | 고객사 전용 수정 반영 |

고객사 저장소는 솔루션 저장소와 별개의 원격 저장소입니다. 로컬 클론의 `git remote -v` 에는 `origin` 만 있고 솔루션 저장소를 가리키는 원격은 없습니다.

솔루션의 변경은 고객사 저장소에 같은 내용의 커밋으로 옮겨 적용합니다. 커밋 `feat: 업로드 이미지 FE 압축 적용` 이 솔루션(`ffe49e0d7`)과 `global-metacommerce-fe-admin`(`2865d4cb5`)에 각각 존재합니다. 옮기는 절차와 기준은 저장소에 문서화되어 있지 않습니다(추정: cherry-pick 또는 수동 반영).

:::note 고객사 수정의 솔루션 반영
고객사 저장소에서 만든 수정 중 모든 고객사에 필요한 변경은 솔루션 저장소로 다시 반영합니다. FEMC 하네스의 `/backport` 명령이 반영 후보 커밋 목록을 작성합니다.
:::

## 브랜치 {#l12-branches}

| 브랜치 | 용도 |
|---|---|
| `main` | 승격 최종 브랜치. 직접 커밋 금지 |
| `develop` | 통합 브랜치. 작업 브랜치의 PR 대상. 직접 커밋 금지 |
| `feature/*`, `feat/*` | 기능 추가 |
| `fix/*` | 버그 수정 |
| `chore/*` | 빌드, 의존성, 설정 변경 |
| `refactor/*`, `docs/*` | 리팩터링, 문서 |

브랜치 접두사는 `git branch -a` 결과의 실제 브랜치 이름 기준입니다. 작업 브랜치는 Bitbucket PR로 `develop` 에 병합합니다.

```text git log --oneline
991604b43 Merged in chore/jenkins-library-unpin (pull request #671)
8f7cfdf5d chore: 젠킨스 라이브러리 임시 고정을 해제한다
d7a89c5e1 Merged in chore/pnpm-migration (pull request #670)
```

작업 순서는 다음과 같습니다.

1. `develop` 에서 작업 브랜치를 만듭니다.
2. 작업 단위마다 커밋 규칙에 맞춰 커밋합니다.
3. 작업 브랜치를 푸시하고 `develop` 대상 PR을 생성합니다.
4. 리뷰 후 PR을 병합합니다.
5. 배포 시점에 `develop` 을 `main` 으로 승격합니다.

FEMC 하네스의 기본 브랜치 전략은 `develop-first` 입니다. 작업 브랜치 시작점은 `develop`, 승격 순서는 `develop` → `main` 입니다(`$FEMC_HOME/references/workflow/git-workflow.md`).

## 커밋 규칙 {#l12-commit}

커밋 메시지는 Conventional Commits 형식을 따르며 `commitlint` 가 검사합니다.

```js .commitlintrc.cjs (축약)
module.exports = {
  parserPreset: {
    name: 'conventional-changelog-conventionalcommits',
    parserOpts: {
      issuePrefixes: ['JB-'],
    },
  },
  rules: {
    'header-max-length': [2, 'always', 100],
    'type-enum': [2, 'always', ['feat', 'fix', 'hotfix', 'design', 'style', 'refactor', 'comment', 'test', 'docs', 'rename', 'remove', 'chore', 'ci', 'build', 'pref']],
    'type-case': [2, 'always', 'lower-case'],
    'subject-empty': [2, 'never'],
    'subject-full-stop': [2, 'never', '.'],
    'body-max-line-length': [2, 'always', 100],
  },
};
```

| type | 용도 |
|---|---|
| `feat` | 기능 추가 |
| `fix` | 버그 수정 |
| `hotfix` | 긴급 버그 수정 |
| `design` | UI 디자인 수정 |
| `style` | 로직 변경 없는 코드 포맷 수정 |
| `refactor` | 리팩터링 |
| `comment` | 주석 추가, 변경 |
| `test` | 테스트 코드 |
| `docs` | 문서 수정 |
| `rename` | 파일, 폴더 이름 변경 또는 이동 |
| `remove` | 파일 삭제 |
| `chore` | 빌드, 패키지 관련 수정 |
| `ci` | CI 설정 수정 |
| `build` | 빌드 파일 수정 |
| `pref` | 성능 개선 |

출처는 `commit-msg-template.txt` 의 커밋 유형 목록입니다. 제목은 100자 이하이며 마침표로 끝나지 않습니다.

### Git 훅

`.husky/` 에 훅 2개가 있습니다.

| 훅 | 동작 |
|---|---|
| `prepare-commit-msg` | `commit-msg-template.txt` 를 커밋 메시지 편집기에 삽입하고 `refs: ISSUE` 의 `ISSUE` 를 현재 브랜치 이름의 마지막 경로 조각으로 치환 |
| `commit-msg` | `pnpm exec commitlint --edit $1` 실행 |

`prepare-commit-msg` 는 `git commit -m`, merge 커밋, cherry-pick 커밋에서 템플릿 삽입을 건너뜁니다.

```bash .husky/commit-msg
#!/bin/sh
. "$(dirname "$0")/_/husky.sh"

pnpm exec commitlint --edit $1
```

## 로컬 명령 {#l12-scripts}

| 명령 | 동작 |
|---|---|
| `pnpm run dev` | `tsx ./server.ts`. Vite 미들웨어 모드 개발 서버 |
| `pnpm run build` | `build:client` → `build:server` → `build:external` 순서 빌드 |
| `pnpm run serve` | `NODE_ENV=production` 으로 `server.ts` 실행. 빌드 산출물 사용 |
| `pnpm run build:serve` | 빌드 후 `serve` |
| `pnpm run lint` | `eslint src --ext .vue,.ts` |
| `pnpm run tslint` | `vue-tsc --noEmit` 타입 검사 |

`tsconfig.json` 은 `"incremental": true` 입니다. 이전 빌드 정보 없이 타입 검사를 실행하려면 증분 옵션을 끈 명령을 사용합니다.

```bash 타입 검사와 린트
node_modules/.bin/vue-tsc --noEmit --pretty false --incremental false --tsBuildInfoFile null
pnpm run lint
```

### 빌드 산출물

| 설정 파일 | 출력 경로 | 내용 |
|---|---|---|
| `vite.config.client.ts` | `dist/client` | 브라우저 번들, `index.html`, `.vite/ssr-manifest.json`, `.vite/manifest.json` |
| `vite.config.server.ts` | `dist/server` | `src/entry-server` 를 SSR 번들로 빌드 |
| `external/image-viewer/vite.config.iv.ts` | `dist/libs` | 이미지 뷰어 외부 모듈 |

운영 모드의 `server.ts` 는 `dist/client/index.html` 을 템플릿으로, `dist/server/entry-server.js` 의 `render()` 를 렌더러로 사용합니다.

## 운영 실행 {#l12-runtime}

### Docker 이미지

`Dockerfile` 은 2단계 빌드입니다.

1. `build` 단계: `node:22.17.0-slim` 에서 `pnpm install --prod --frozen-lockfile` 후 소스 전체를 복사합니다.
2. `image` 단계: `build` 단계 결과를 복사하고 `pm2@6.0.8` 을 설치한 뒤 `pm2-runtime` 으로 실행합니다.

```text Dockerfile (축약)
FROM node:22.17.0-slim AS build
WORKDIR /applications/meta-commerce/front-admin
COPY ./package.json ./pnpm-lock.yaml ./pnpm-workspace.yaml ./
RUN npm i -g pnpm@12.3.4
RUN pnpm install --prod --frozen-lockfile
COPY . .

FROM node:22.17.0-slim AS image
WORKDIR /applications/meta-commerce/front-admin
COPY --from=build /applications/meta-commerce/front-admin .
ARG ACTIVE_PROFILE
ARG TEMPLATE_TYPE
RUN npm install -g pm2@6.0.8 ts-node@10.9.1 --production
CMD ["pm2-runtime", "start", "ecosystem.config.cjs", "--only", "front-admin"]
```

### pm2 앱

| 앱 | 인스턴스 | `NODE_ENV` | 로그 |
|---|---|---|---|
| `front-admin` | 2개, cluster 모드 | `production` | `./console/info.<날짜>.log`, `./console/error.<날짜>.log` |
| `local-admin` | 1개, cluster 모드 | `development` | `./console/info.log`, `./console/error.log` |

두 앱 모두 `node --import tsx` 로 `server.ts` 를 실행하고, 메모리 2GB 초과 시 재시작합니다(`ecosystem.config.cjs`).

### 서버 엔드포인트

| 경로 또는 포트 | 용도 |
|---|---|
| `20000` | 페이지 요청을 처리하는 Express 포트 |
| `10000` | 메트릭 전용 Express 서버 포트(`initMetrics`) |
| `/fe-health`, `/api/systems/status/fe-health-check` | FE 헬스 체크. `{ success: true, server: 'FE-Admin-Node' }` 반환 |
| `/metrics` | Prometheus 메트릭 |

### Jenkins

```text jenkins/Jenkinsfile-admin
@Library('metacommerce-jenkins') _

feDeployPipeline(
    commonName: 'front-admin',
    composeFile: 'admin-docker-compose.yml',
    slackLabel: 'FRONT ADMIN',
    etcBuildEnabled: true,
    passEnvModeBuildArg: false
)
```

파이프라인 단계는 공유 라이브러리 `metacommerce-jenkins` 의 `feDeployPipeline` 에 정의되어 있습니다. 이 저장소에는 단계 정의가 없습니다(미확인). 설치 명령은 라이브러리 기본값 `pnpm install --frozen-lockfile` 을 사용합니다(`Jenkinsfile-admin` 주석).

## 더 보기 {#l12-more}

- [개요](#overview): 로컬 실행 준비와 문서 구성
- [스타일과 다국어](#lesson11): 배포 환경별 `.env` 파일과 `VITE_DEPLOY_TYPE`
- [SSR](#lesson2): 운영 모드 `server.ts` 의 렌더링 순서
