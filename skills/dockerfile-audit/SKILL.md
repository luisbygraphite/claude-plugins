---
name: dockerfile-audit
description: "Statically audits Dockerfiles (multi-stage aware) for security, reproducibility, cache and image-size issues — root USER, secrets in ENV/ARG, secret-file COPY/ADD, curl|sh, :latest or untagged bases, shell-form CMD/ENTRYPOINT, apt/apk/pip/npm cache mistakes and missing HEALTHCHECK — with severities, safe fixes and CI exit codes. Use when reviewing a Dockerfile before a build or PR merge, when hardening a container image, or when the user asks whether a Dockerfile is secure or well-cached."
version: "1.0.0"
license: MIT
---

# Dockerfile Audit

Dockerfile을 정적으로 분석해 보안·재현성·캐시·이미지 크기 문제를 심각도별로 진단하고 안전한 수정을 제안한다. 표준 라이브러리만 쓰는 단일 Python 스크립트라 별도 설치가 필요 없다.

## When to Use

- "Dockerfile 점검해줘", "이 컨테이너 이미지 안전해?", "도커 빌드 캐시 왜 이렇게 느려?" 같은 요청.
- Dockerfile을 빌드·PR 머지 전에 검토하거나 CI에 컨테이너 게이트를 걸고 싶을 때.
- `root` 실행(`USER` 누락), `ENV`/`ARG` 시크릿 노출, `.env`·개인키 `COPY`, `curl|sh`, `:latest` 베이스, shell form `CMD`/`ENTRYPOINT`, `apt-get update` 분리·`--no-install-recommends` 누락·`apk add --no-cache` 누락·`pip --no-cache-dir` 누락·`npm install` vs `npm ci`, 의존성 설치 전 `COPY . .` 같은 문제를 한눈에 보고 싶을 때.
- 멀티스테이지 빌드에서 최종 런타임 스테이지를 기준으로 `USER`/`HEALTHCHECK`/`CMD` 누락을 확인하고 싶을 때.

## Workflow

1. **입력 확인**
   - Dockerfile 파일 경로 또는 디렉터리를 인자로 받는다. 디렉터리는 `Dockerfile`, `Dockerfile.*`, `*.dockerfile`을 재귀 수집해 경로 순으로 정렬한다(`.git`, `node_modules`, `.venv`, `venv`, `__pycache__`는 건너뜀). 파일은 UTF-8(BOM 허용)이어야 한다.
   - 멀티스테이지 빌드를 파싱해 `FROM ... AS name` 스테이지를 나누고 **최종 스테이지**를 판정한다. 최종 스테이지가 이전 스테이지(`FROM builder`)를 베이스로 하면 그 부모 스테이지의 `USER`/`HEALTHCHECK`/`CMD`/`ENTRYPOINT` 상속을 따라가서 판정한다.
   - `# escape=` 파서 지시문, 줄바꿈 `\` 연결, BuildKit heredoc(`RUN <<EOF`, `COPY <<EOF`)을 읽는다. `#` 전체 줄 주석은 무시한다.
   - 지원 규칙전체(코드·심각도·판정 기준·수정 예시)는 `references/rules.md`를 펼쳐 확인한다.

2. **분석 실행**
   ```bash
   python3 scripts/dockerfile_audit.py Dockerfile
   python3 scripts/dockerfile_audit.py Dockerfile --format json
   python3 scripts/dockerfile_audit.py . --format markdown > dockerfile-report.md
   python3 scripts/dockerfile_audit.py Dockerfile --ci
   python3 scripts/dockerfile_audit.py Dockerfile --ci --fail-on critical
   python3 scripts/dockerfile_audit.py Dockerfile --ignore DOCKERIGNORE_MISSING,HEALTHCHECK_MISSING
   ```
   - 검사 범주:
     - **보안**: 최종 스테이지 `USER` 누락·`root` 실행, `ENV`/`ARG` 시크릿/토큰/패스워드 값, `.env`·`*.pem`·`*.key`·`id_rsa`·자격증명 파일 `COPY`/`ADD`, `curl`/`wget` → `sh`/`bash` 파이프·프로세스 치환, `ADD` 원격 URL·불필요 `ADD`.
     - **재현성·안정성**: `:latest` 또는 태그 없는 베이스 이미지, deprecated `MAINTAINER`, shell form `CMD`/`ENTRYPOINT`(SIGTERM 미전달), `RUN cd`(WORKDIR 미사용).
     - **캐시·크기**: `RUN apt-get update`와 `install` 분리·`apt-get update` 누락, `--no-install-recommends`·`rm -rf /var/lib/apt/lists/*` 누락, `apk add --no-cache` 누락, `pip install --no-cache-dir` 누락, `npm install`(vs `npm ci`), 의존성 설치보다 앞선 `COPY . .`, `HEALTHCHECK` 누락, `.dockerignore` 누락/`.env` 미제외.
   - 멀티스테이지 최종 스테이지 판정 대상: `USER_MISSING`, `USER_ROOT`, `HEALTHCHECK_MISSING`, `SHELL_FORM_CMD`, `SHELL_FORM_ENTRYPOINT`. 나머지 캐시·보안 규칙은 모든 스테이지에 적용한다.

3. **결과 해석 후 조치**
   - `critical`(`SECRET_IN_ENV`, `CURL_PIPE_SHELL`) → 이미지에 박힌 시크릿을 제거하고 런타임 주입 또는 BuildKit `RUN --mount=type=secret`로 교체, `curl|sh`는 체크섬 검증 후 실행으로 바꾼다.
   - `high`(`USER_MISSING`, `USER_ROOT`, `SECRET_IN_ARG`, `SECRET_FILE_COPY`, `BASE_IMAGE_LATEST`) → 비루트 `USER`, 베이스 태그+다이제스트 고정, `.dockerignore` 제외 후 시크릿 제거.
   - `medium`/`low` → apt/apk/pip/npm 단일 `RUN` 병합·정리, `COPY` 순서(매니페스트 먼저 → 설치 → 소스 복사), `HEALTHCHECK` 추가, exec form 전환.
   - 각 발견 항목의 `suggestion` 문장은 PR 리뷰 코멘트에 그대로 붙여도 된다.

4. **CI에 연결**
   ```yaml
   - name: Dockerfile audit
     run: python3 scripts/dockerfile_audit.py Dockerfile --ci --format markdown >> "$GITHUB_STEP_SUMMARY"
   ```
   - `--ci`는 `--fail-on`(기본 `high`) 이상 발견이 있으면 exit `1`, 없으면 exit `0`이다. `--fail-on critical|high|medium|low|none`으로 기준선을 바꾼다.
   - `--ignore CODE1,CODE2`로 특정 규칙만 끌 수 있다(반복 가능, 대소문자 무시).

## Output / Deliverables

- `--format text`(기본): 헤더(`Dockerfile Audit - N file(s), N stage(s)` + 파일별 `final=<stage> stages: ...`), `FINDINGS (n)` 아래 항목별 `[severity] CODE  file:line stage=... instruction=...`, `risk:` / `fix:` 줄, 마지막 요약 `dockerfile-audit: N critical, N high, N medium, N low - result: PASS|FAIL (fail-on: high)`.
- `--format json`: `{"ok", "version", "fail_on", "files": [{"path", "final_stage", "dockerignore", "stages": [{"index", "name", "base", "final", "from_line"}]}], "counts": {"critical", "high", "medium", "low", "total"}, "findings": [{"severity", "code", "message", "file", "line", "stage", "instruction", "suggestion"}]}`. `ok`는 `--fail-on` 기준 실패가 없을 때만 `true`.
- `--format markdown`: `# Dockerfile Audit Report` + 결과·파일 요약 + `## Findings (n)` 표(`| Severity | Code | Location | Stage | Instruction | Risk | Fix |`). PR 코멘트·`$GITHUB_STEP_SUMMARY`에 바로 붙일 수 있다.
- 종료 코드: `0` 정상(또는 `--ci`에서 기준선 미만), `1` `--ci`에서 기준선 이상 발견, `2` 사용법·경로 없음·파일 없음·UTF-8 디코딩 실패·`FROM` 없는 입력 오류.
- 참고 문서: `references/rules.md` (규칙 코드·심각도·안전 패턴·CLI·JSON 스키마·지원 범위).

## Constraints & Error Handling

- 파이썬 3.9+ 표준 라이브러리만 사용한다. 서드파티 패키지·네트워크 접근이 없다.
- 파일 인코딩은 UTF-8(BOM 허용)만 지원한다. 경로가 없거나, 디렉터리에 Dockerfile이 없거나, 파일을 읽지 못하거나, UTF-8 디코딩이 실패하거나, `FROM` 지시문이 하나도 없으면 exit `2`와 stderr 오류 메시지를 출력한다(`--format json`이면 `{"ok": false, "version": "...", "error": "..."}`도 stdout에 출력).
- 정적 분석이다. `ARG`로 동적인 베이스 태그·이미지(`FROM ${BASE_IMAGE}`)나 `docker build` 시점에 주입되는 런타임 값, 실제 레이어 크기, 이미지 내부 `.dockerignore` 외의 파일 존재 여부는 판단하지 못한다. `RUN`을 실행하지 않는다.
- `USER`/`HEALTHCHECK`/`CMD`/`ENTRYPOINT`는 최종 스테이지와 그 베이스가 되는 이전 스테이지 체인만 본다. 빌더 스테이지의 `CMD`·shell form `CMD` 등은 최종 이미지에 영향이 없으므로 검사하지 않는다.
- `_FILE`로 끝나는 키(`DB_PASSWORD_FILE=/run/secrets/...`), `.env.example`/`.env.sample`/`.env.template` 같은 템플릿 파일, `id_rsa.pub` 공개키, 로컬 tar 아카이브 대상 `ADD`, `--checksum`을 지정한 `ADD https://...`, `npm install -g`, `FROM scratch`, `$` 변수가 포함된 베이스 이미지는 안전한 패턴으로 통과시킨다.
- `apt-get update`와 `install`은 같은 `RUN`(레이어) 안에서 `&&`로 이어져야 통과한다. `apt-get install` 뒤 `/var/lib/apt/lists` 삭제는 같은 `RUN`에 있어야 한다.
- 결과는 결정적이다. 같은 입력이면 파일 → 줄 → 심각도 → 코드 → 스테이지 → 지시문 순으로 같은 출력이 나온다.
