# Claude Code
lead: Claude Code에는 `claude mcp add` 명령으로 메타커머스 MCP 서버를 등록합니다.

@motion cli


## 서버 등록 {#cli-add}

보고서를 저장할 폴더의 터미널에서 다음 명령을 실행합니다. `--scope user` 로 등록하면 모든 폴더에서 같은 서버를 사용합니다.

```bash 서버 등록
claude mcp add --transport http --scope user metacommerce https://aipc.junglan.com/mcp
```

```text 실행 결과
Added HTTP MCP server metacommerce with URL: https://aipc.junglan.com/mcp to user config
```

## 로그인 {#cli-auth}

1. 터미널에서 `claude` 를 실행합니다.
2. `/mcp` 를 입력합니다.
3. 목록에서 `metacommerce` 를 선택합니다. 상태는 `인증 필요` 로 표시됩니다.
4. **Authenticate** 를 선택합니다.
5. 브라우저의 관리자 로그인 화면에 관리자 계정으로 로그인합니다.

로그인 후 `/mcp` 목록의 상태가 `connected` 로 바뀝니다.

## 연결 확인 {#cli-ping}

Claude Code에 다음 질문을 보냅니다.

```text 질문
메타커머스 MCP ping 해 줘
```

`ping` 도구가 서버 시각을 반환하면 연결이 끝납니다.

```text 응답 예시
● metacommerce: ping
  pong 2026-12-14T15:52:44+09:00
```

## 더 보기 {#cli-more}

- [질문 작성](#ask): 조회 질문 형식
- [문제 해결](#trouble): 연결 오류와 대처
