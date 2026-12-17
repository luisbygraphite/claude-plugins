const login = async (x, c) => {
  const web = x.q('.mo-login'), [id, pw] = x.qa('.mo-login .mo-in');
  x.show(web);
  await x.wait(500);
  await x.move(c, id, 700); await x.click(c);
  id.classList.add('f'); await x.type(id, '관리자 ID', 90);
  await x.move(c, pw, 500); await x.click(c);
  id.classList.remove('f'); pw.classList.add('f'); await x.type(pw, '••••••••', 60);
  await x.move(c, x.q('.mo-login .mo-pbtn'), 600); await x.click(c);
  pw.classList.remove('f');
  x.show(x.q('.lg-ok'));
  await x.wait(1100);
  x.show(web, false);
  await x.wait(300);
};


Object.assign(scenes, {
  async overview(x) {
    const cs = x.qa('.mo-cur'), ch = x.qa('.ov-q .mo-chip'), rs = x.qa('.ov-res'), hub = x.q('.ov-hub'), tool = x.q('.ov-tool');
    [[.02, .02], [.96, .04], [.03, .92], [.95, .9]].forEach(([fx, fy], i) => x.place(cs[i], fx, fy));
    x.cap('MD, 물류, CS, 정산 담당자가 각자 질문을 고릅니다.');
    await x.wait(400);
    await Promise.all(cs.map(async (c, i) => { await x.wait(i * 220); await x.move(c, ch[i], 900); }));
    x.cap('질문을 metacommerce MCP 서버로 보냅니다.');
    await Promise.all(cs.map(async (c, i) => { await x.wait(i * 260); await x.drag(c, ch[i], hub, 950, .2 + i * .2, .5); }));
    hub.classList.add('hit');
    x.cap('서버가 관리자 자료를 조회합니다.');
    for (const t of ['admin-category-sales', 'admin-order-shipping-delays', 'admin-order-claim-reason-stats']) {
      tool.textContent = t;
      await x.wait(650);
    }
    hub.classList.remove('hit');
    tool.textContent = '';
    x.cap('담당자마다 결과를 받습니다.');
    await Promise.all(cs.map(async (c, i) => { await x.wait(i * 240); x.show(rs[i]); await x.move(c, rs[i], 800, .55, .95); }));
  },

  async cli(x) {
    const b = x.q('.term-body'), c = x.q('.mo-cur');
    const prompt = async (t) => {
      const d = add(b, 'tl', '<span class="p">❯ </span>');
      const s = document.createElement('span'), k = document.createElement('span');
      k.className = 'caret';
      d.append(s, k);
      await x.type(s, t, 26);
      await x.wait(250);
      k.remove();
    };
    x.place(c, .92, .92);
    x.cap('1. 서버를 등록합니다.');
    await x.wait(300);
    await prompt('claude mcp add --transport http --scope user metacommerce https://aipc.junglan.com/mcp');
    add(b, 'tl', '<span class="g">Added HTTP MCP server metacommerce with URL: https://aipc.junglan.com/mcp to user config</span>');
    await x.wait(900);
    x.cap('2. claude에서 /mcp를 열고 Authenticate를 누릅니다.');
    await prompt('claude');
    await prompt('/mcp');
    add(b, 'tl');
    add(b, 'tl', '<span class="d">MCP 서버</span>');
    add(b, 'tl', '  <span class="sel">❯ metacommerce</span>  <span class="w">인증 필요</span>');
    const a = add(b, 'tl', '    <span class="t-act">Authenticate</span>').querySelector('.t-act');
    await x.wait(300);
    await x.move(c, a, 900);
    await x.click(c);
    x.cap('3. 브라우저에서 관리자 계정으로 로그인합니다.');
    await login(x, c);
    x.cap('4. 연결되면 ping으로 확인합니다.');
    b.textContent = '';
    add(b, 'tl', '<span class="d">MCP 서버</span>');
    add(b, 'tl', '  <span class="sel">❯ metacommerce</span>  <span class="g">connected</span>');
    add(b, 'tl');
    await x.move(c, b, 600, .92, .96);
    await prompt('메타커머스 MCP ping 해 줘');
    await x.wait(500);
    add(b, 'tl', '<span class="g">●</span> metacommerce: ping');
    await x.wait(400);
    add(b, 'tl', '  <span class="d">pong 2026-12-14T15:52:44+09:00</span>');
  },

  async app(x) {
    const c = x.q('.mo-cur'), f = x.q('.fd-file'), d1 = x.q('.d1'), d2 = x.q('.d2'), ext = x.q('.cl-ext'), chat = x.q('.cl-chat'), perm = x.q('.cl-perm');
    x.place(c, .55, .96);
    x.cap('1. 받은 .mcpb 파일을 더블클릭합니다.');
    await x.wait(300);
    await x.move(c, x.q('.fd-ic'), 900);
    await x.click(c, 2);
    f.classList.add('sel');
    await x.wait(300);
    x.show(d1);
    x.cap('2. 설치 창에서 설치를 누릅니다.');
    await x.wait(500);
    await x.move(c, d1.querySelector('.mo-pbtn'), 900);
    await x.click(c);
    x.show(d1, false);
    await x.wait(250);
    x.show(d2);
    x.cap('3. 확인 창에서 한 번 더 설치를 누릅니다.');
    await x.wait(500);
    await x.move(c, d2.querySelector('.mo-pbtn'), 700);
    await x.click(c);
    x.show(d2, false);
    await x.wait(250);
    x.show(ext);
    await x.wait(400);
    x.q('.cl-ext .mo-tog').classList.add('on');
    x.cap('4. 사용 중이 되면 설치가 끝납니다.');
    await x.wait(1100);
    x.cap('5. 브라우저에서 관리자 계정으로 로그인합니다.');
    await login(x, c);
    x.show(ext, false);
    x.cap('6. 새 채팅에서 ping을 보내고 한 번 허용을 누릅니다.');
    await x.wait(300);
    await x.type(add(chat, 'bub'), '메타커머스 MCP ping 해 줘', 40);
    await x.wait(300);
    x.show(perm);
    await x.wait(400);
    await x.move(c, perm.querySelector('.mo-pbtn'), 800);
    await x.click(c);
    x.show(perm, false);
    await x.wait(300);
    const r = add(chat, 'cl-ans', '<code class="pill">MCP: Ping</code><div></div>');
    await x.type(r.lastChild, '메타커머스 MCP 서버와 정상적으로 연결되어 있습니다. 서버 시각은 2026-12-14 17:04:47 KST입니다.', 18);
  },

  async ask(x) {
    const c = x.q('.mo-cur'), out = x.q('.ask-out');
    x.place(c, .95, .96);
    x.cap('날짜, 집계 단위, 출력 형식을 질문의 빈칸에 넣습니다.');
    await x.wait(300);
    for (const ch of x.qa('.ask-pool .mo-chip[data-s]')) {
      const slot = x.q(`.slot[data-s="${ch.dataset.s}"]`);
      await x.move(c, ch, 800);
      await x.drag(c, ch, slot, 850);
      slot.textContent = ch.dataset.v;
      slot.classList.add('fill');
      await x.wait(250);
    }
    x.cap('질문을 보내면 조회 도구를 호출합니다.');
    await x.move(c, x.q('.ask-in .mo-pbtn'), 700);
    await x.click(c);
    await x.wait(300);
    x.show(out);
    await x.wait(500);
    x.qa('.ask-out .bar i').forEach((i) => { i.style.transform = `scaleX(${i.dataset.w})`; });
    x.cap('대분류별 매출 비중이 표로 돌아옵니다.');
    await x.move(c, out, 900, .9, 1.02);
  },

  async examples(x) {
    const cl = x.q('.mo-cur[data-c="1"]'), md = x.q('.mo-cur[data-c="2"]'), tabs = x.qa('.xt'), cells = x.qa('.cell i'), file = x.q('.xl-file');
    x.place(cl, .5, 1.1);
    x.place(md, 1.1, .15);
    x.cap('MD 일일보고서를 엑셀로 요청합니다.');
    await x.type(x.q('.xl-q span'), '2026-10-02 기준 MD 일일보고서를 엑셀로 만들어 줘', 35);
    x.cap('시트를 나눠 매출, 재고, 클레임, 프로모션, 고객 문의를 채웁니다.');
    for (const tab of tabs) {
      x.show(tab);
      await x.wait(150);
      await x.move(cl, tab, 500);
      await x.click(cl);
      tabs.forEach((t) => t.classList.toggle('cur', t === tab));
      cells.forEach((e) => { e.style.transitionDelay = '0ms'; e.classList.remove('on'); });
      await x.wait(120);
      cells.forEach((e, k) => { e.style.transitionDelay = k * 22 + 'ms'; e.classList.add('on'); });
      await x.wait(800);
    }
    x.show(file);
    x.cap('완성된 엑셀 파일을 받습니다.');
    await x.move(cl, file, 600, 1.3, 2);
    await x.move(md, file, 1000, .3);
    await x.click(md, 2);
    file.classList.add('hit');
  },

  async trouble(x) {
    const c = x.q('.mo-cur'), tog = x.q('.tr-bar .mo-tog'), chat = x.q('.tr-chat'), send = x.q('.tr .mo-pbtn');
    const say = (cls, t) => { const d = add(chat, cls + ' mo-x'); d.textContent = t; requestAnimationFrame(() => d.classList.add('on')); };
    x.place(c, .5, 1.1);
    x.cap('사내망에 연결하지 않으면 ping에 응답이 없습니다.');
    await x.wait(300);
    await x.move(c, send, 800);
    await x.click(c);
    say('bub', '메타커머스 MCP ping 해 줘');
    await x.wait(900);
    say('tr-ans bad', '응답 없음');
    await x.wait(900);
    x.cap('VPN을 켭니다.');
    await x.move(c, tog, 900);
    await x.click(c);
    tog.classList.add('on');
    x.q('.tr-st').textContent = '연결됨';
    await x.wait(600);
    x.cap('다시 보내면 서버 시각이 돌아옵니다.');
    await x.move(c, send, 800);
    await x.click(c);
    say('bub', '메타커머스 MCP ping 해 줘');
    await x.wait(800);
    say('tr-ans ok', 'pong 2026-12-14T15:52:44+09:00');
  },
});
