// Playwright MCP 실행용 렌더 검사, 자리표시자 치환은 prepare_checks.py 담당
async (page) => {
  const URL = '__URL__';
  const SHOT_DIR = '__SHOT_DIR__';
  const errors = [];
  const fails = [];
  const info = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });

  const open = async (width, theme) => {
    await page.setViewportSize({ width, height: width < 600 ? 844 : 1000 });
    await page.goto(URL + (URL.includes('?') ? '&' : '?') + 't=' + Date.now(), { waitUntil: 'load' });
    await page.evaluate((t) => { document.documentElement.dataset.theme = t; document.documentElement.classList.toggle('dark', t === 'dark'); }, theme);
    await page.evaluate(() => document.fonts && document.fonts.ready);
    await page.waitForTimeout(300);
  };

  await open(1440, 'light');
  const ids = await page.evaluate(() => [...document.querySelectorAll('.ds-article-grid[data-page]')].map((g) => g.dataset.page));
  info.push(`pages ${ids.length}`);
  const font = await page.evaluate(() => document.fonts.check('16px "Pretendard Variable"') && getComputedStyle(document.body).fontFamily.includes('Pretendard'));
  if (!font) fails.push('Pretendard Variable 폰트 미적용');

  for (const theme of ['light', 'dark']) {
    for (const width of [1440, 390]) {
      await open(width, theme);
      for (const id of ids) {
        await page.evaluate((h) => { location.hash = h; }, id);
        await page.waitForTimeout(120);
        const r = await page.evaluate(({ width, theme }) => {
          const vis = (el) => !!el && getComputedStyle(el).display !== 'none' && el.getBoundingClientRect().width > 0;
          const g = document.querySelector('.ds-article-grid:not([hidden])');
          const body = getComputedStyle(document.body);
          const h1 = g && g.querySelector('.ds-article__title');
          const out = {
            page: g && g.dataset.page,
            overflow: document.body.scrollWidth - document.body.clientWidth,
            toc: g ? g.querySelectorAll('.ds-toc__link').length : 0,
            h1: h1 ? h1.textContent.trim() : '',
            h1Color: h1 ? getComputedStyle(h1).color : '',
            bg: body.backgroundColor,
            samples: g ? g.querySelectorAll('.ds-code-sample pre[data-line-numbers]').length : 0,
            toks: g ? g.querySelectorAll('[class^="tok-"]').length : 0,
            visible: {},
          };
          if (width >= 1024) {
            out.visible = {
              nav: vis(document.querySelector('.ds-nav')),
              search: vis(document.querySelector('.ds-header__search')),
              subnav: vis(document.querySelector('.ds-subnav')),
              sidebar: vis(document.querySelector('.ds-sidebar')),
              burgerHidden: !vis(document.querySelector('.ds-header__burger')),
            };
          } else {
            out.visible = { burger: vis(document.querySelector('.ds-header__burger')), sidebarHidden: !vis(document.querySelector('.ds-sidebar')) };
          }
          out.expectBg = theme === 'dark' ? 'rgb(0, 0, 0)' : 'rgb(255, 255, 255)';
          return out;
        }, { width, theme });
        const tag = `${theme}/${width}/${id}`;
        if (r.page !== id) fails.push(`${tag} 페이지 전환 실패(${r.page})`);
        if (r.overflow > 0) fails.push(`${tag} 가로 넘침 ${r.overflow}px`);
        if (r.toc === 0) fails.push(`${tag} TOC 비어 있음`);
        if (!r.h1) fails.push(`${tag} 제목 없음`);
        if (r.h1Color === r.bg) fails.push(`${tag} 제목 색과 배경 색 동일`);
        if (r.bg !== r.expectBg) fails.push(`${tag} 배경 ${r.bg} (기대 ${r.expectBg})`);
        if (r.samples > 0 && r.toks === 0) fails.push(`${tag} 코드 강조 토큰 없음`);
        for (const [k, v] of Object.entries(r.visible)) if (!v) fails.push(`${tag} 셸 표시 조건 실패: ${k}`);
      }
      await page.evaluate((h) => { location.hash = h; }, ids[1] || ids[0]);
      await page.waitForTimeout(200);
      if (SHOT_DIR && !SHOT_DIR.startsWith('__')) await page.screenshot({ path: `${SHOT_DIR}/render-${theme}-${width}.png` });
    }
  }

  // 검색 오버레이 동작 확인
  await open(1440, 'light');
  const query = await page.evaluate(() => {
    const h2 = document.querySelector('.ds-article-grid:not([hidden]) .ds-prose h2');
    return h2 ? h2.firstChild.textContent.trim() : '';
  });
  await page.click('.ds-header__search');
  await page.waitForTimeout(200);
  await page.fill('#search-input', query);
  await page.waitForTimeout(150);
  const hits = await page.evaluate(() => [...document.querySelectorAll('.ds-search-overlay__hit')].filter((h) => !h.hidden).length);
  if (!hits) fails.push(`검색 "${query}" 결과 0건`);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  const closed = await page.evaluate(() => !document.getElementById('search-overlay').classList.contains('is-open'));
  if (!closed) fails.push('검색 오버레이 ESC 닫기 실패');
  info.push(`검색 "${query}" ${hits}건`);

  // 헤더 드롭다운 hover 표시 확인
  const menuLink = await page.$('.ds-nav__link[aria-haspopup]');
  if (menuLink) {
    await menuLink.hover();
    await page.waitForTimeout(300);
    const menuVisible = await page.evaluate(() => {
      const m = document.querySelector('.ds-nav__link[aria-haspopup] + .ds-nav__menu');
      return m && getComputedStyle(m).visibility === 'visible';
    });
    if (!menuVisible) fails.push('헤더 드롭다운 hover 표시 실패');
  }

  if (errors.length) fails.push(...errors.slice(0, 5).map((e) => `콘솔 오류: ${e}`));
  return [...info.map((l) => `info ${l}`), ...fails.map((l) => `FAIL ${l}`), `결과: 실패 ${fails.length}건`].join('\n');
}
