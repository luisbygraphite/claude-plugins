// Playwright MCP 실행용 레퍼런스 치수 비교, 자리표시자 치환은 prepare_checks.py 담당
async (page) => {
  const REF_URL = 'https://developers.openai.com/api/docs/quickstart';
  const OURS_URL = '__URL__';
  const WIDTH = 1440;

  // 비교 모드는 box 높이 포함, type 서체와 여백 한정, x 왼쪽 기준선 포함
  const PROBES = [
    ['header', 'box', `document.querySelector('header')`, `document.querySelector('.ds-header')`],
    ['header.logo', 'box,x', `document.querySelector('header a')`, `document.querySelector('.ds-header__logo')`],
    ['header.nav.link', 'box', `document.querySelector('header nav a')`, `document.querySelector('.ds-nav__link')`],
    ['header.nav.active', 'box', `[...document.querySelectorAll('header nav a')].find(a => getComputedStyle(a).backgroundColor !== 'rgba(0, 0, 0, 0)')`, `document.querySelector('.ds-nav__link[aria-current]')`],
    ['header.button', 'box', `[...document.querySelectorAll('header a')].find(a => getComputedStyle(a).borderRadius === '9999px')`, `document.querySelector('.ds-header__actions a.ds-btn')`],
    ['header.theme', 'box', `[...document.querySelectorAll('header button')].find(b => Math.round(b.getBoundingClientRect().width) === 16)`, `document.querySelector('.ds-header__theme')`],
    ['header.search', 'box', `[...document.querySelectorAll('header button')].find(b => Math.round(b.getBoundingClientRect().width) === 44)`, `document.querySelector('.ds-header__search')`],
    ['subnav', 'box', `[...document.querySelectorAll('div')].find(d => { const r = d.getBoundingClientRect(); return r.top === 64 && r.height === 48; })`, `document.querySelector('.ds-subnav')`],
    ['subnav.link', 'type', `[...document.querySelectorAll('div')].find(d => { const r = d.getBoundingClientRect(); return r.top === 64 && r.height === 48; })?.querySelector('a span')`, `document.querySelector('.ds-subnav__label')`],
    ['sidebar.group', 'type,x', `[...document.querySelectorAll('*')].find(e => e.children.length === 0 && e.textContent.trim() === 'Get started' && e.getBoundingClientRect().x < 240 && e.getBoundingClientRect().height > 0)`, `document.querySelector('.ds-sidebar__group-title')`],
    ['sidebar.link', 'box', `[...document.querySelectorAll('a')].find(a => a.textContent.trim() === 'Quickstart' && a.getBoundingClientRect().x < 240 && a.getBoundingClientRect().height > 0)`, `document.querySelector('.ds-sidebar__group .ds-sidebar__link')`],
    ['article.h1', 'type,x', `document.querySelector('main h1')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-article__title')`],
    ['article.lead', 'type', `[...document.querySelectorAll('main p')].find(p => getComputedStyle(p).fontSize === '18px')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-article__lead')`],
    ['prose.h2', 'type', `document.querySelector('main h2')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-prose h2')`],
    ['prose.p', 'type', `[...document.querySelectorAll('main p')].find(p => getComputedStyle(p).fontSize === '16px')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-prose p')`],
    ['prose.code', 'type', `document.querySelector('main p code')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-prose p code')`],
    ['code.root', 'type', `document.querySelector('main pre')?.closest('.code-sample')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-code-sample')`],
    ['code.pre', 'type', `document.querySelector('main pre')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-code-sample__pre')`],
    ['toc.link', 'type', `[...document.querySelectorAll('a')].find(a => { const r = a.getBoundingClientRect(); return r.x > 1100 && r.y > 100 && r.y < 400 && r.height > 0; })`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-toc__link')`],
    ['toc.copy', 'box', `[...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Copy Page')`, `document.querySelector('.ds-article-grid:not([hidden]) .ds-copy-page')`],
  ];

  const measure = async (url, index) => {
    await page.setViewportSize({ width: WIDTH, height: 1000 });
    await page.goto(url, { waitUntil: 'networkidle', timeout: 45000 });
    await page.evaluate(() => { document.documentElement.dataset.theme = 'light'; document.documentElement.classList.remove('dark'); });
    await page.waitForTimeout(1000);
    return page.evaluate(({ probes, index }) => {
      const out = {};
      for (const p of probes) {
        let el = null;
        try { el = new Function(`return (${p[index]});`)(); } catch (e) { el = null; }
        if (!el) { out[p[0]] = null; continue; }
        const r = el.getBoundingClientRect();
        const c = getComputedStyle(el);
        out[p[0]] = { x: Math.round(r.x), h: Math.round(r.height), fs: c.fontSize, lh: c.lineHeight, fw: c.fontWeight, radius: c.borderRadius, pad: c.padding, bg: c.backgroundColor };
      }
      return out;
    }, { probes: PROBES, index });
  };

  const ref = await measure(REF_URL, 2);
  const ours = await measure(OURS_URL, 3);
  const lines = [];
  let diffCount = 0;
  for (const [key, mode] of PROBES) {
    const a = ref[key];
    const b = ours[key];
    if (!a || !b) {
      if (!b) diffCount++;
      lines.push(`${!b ? 'MISSING' : 'ref-missing'} ${key}`);
      continue;
    }
    const keys = ['fs', 'lh', 'fw', 'radius', 'pad'];
    const modes = mode.split(',');
    if (modes.includes('box')) keys.unshift('h');
    const nums = (v) => String(v).match(/-?[\d.]+/g) || [];
    const close = (x, y) => { const p = nums(x); const q = nums(y); return p.length === q.length && p.every((n, i) => Math.abs(n - q[i]) < 0.1); };
    const diff = keys.filter((k) => a[k] !== b[k] && !close(a[k], b[k]));
    if (modes.includes('x') && Math.abs(a.x - b.x) > 2) diff.push('x');
    if (diff.length) {
      diffCount++;
      lines.push(`DIFF ${key} ${diff.map((k) => `${k}: ref=${a[k]} ours=${b[k]}`).join(' | ')}`);
    } else {
      lines.push(`same ${key}`);
    }
  }
  lines.push(`결과: 차이 ${diffCount}건 / ${PROBES.length}개 요소 (글꼴 계열은 비교 제외: 레퍼런스 전용 서체, 이 문서는 Pretendard)`);
  return lines.join('\n');
}
