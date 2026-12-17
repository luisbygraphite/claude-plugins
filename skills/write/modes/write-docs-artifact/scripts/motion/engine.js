{
const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
const EASE = 'power2.inOut';
const G = window.gsap;

class Ctx {
  constructor(fig) {
    this.fig = fig;
    this.stage = fig.querySelector('.mo-stage');
    this.tpl = this.stage.innerHTML;
    this.sig = null;
  }
  q(s) { return this.stage.querySelector(s); }
  qa(s) { return [...this.stage.querySelectorAll(s)]; }
  cap(t) { this.stage.dataset.step = t; }
  wait(ms) {
    if (RM) return Promise.resolve();
    const sig = this.sig;
    return new Promise((res, rej) => {
      if (sig.aborted) return rej(sig.reason);
      const t = setTimeout(res, ms);
      sig.addEventListener('abort', () => { clearTimeout(t); rej(sig.reason); }, { once: true });
    });
  }
  pt(el, ax = .5, ay = .5) {
    const s = this.stage.getBoundingClientRect(), r = el.getBoundingClientRect();
    return [r.left - s.left + r.width * ax, r.top - s.top + r.height * ay];
  }
  setCur(c, x, y, ms) {
    if (ms && !RM) G.to(c, { x, y, duration: ms / 1000, ease: EASE, overwrite: true });
    else G.set(c, { x, y });
    c._x = x; c._y = y;
  }
  place(c, fx, fy) { this.setCur(c, this.stage.clientWidth * fx, this.stage.clientHeight * fy, 0); }
  async move(c, el, ms = 800, ax = .5, ay = .55) {
    const [x, y] = this.pt(el, ax, ay);
    this.setCur(c, x, y, ms);
    await this.wait(ms);
  }
  async click(c, n = 1) {
    for (let i = 0; i < n; i++) {
      c.classList.add('down');
      const r = document.createElement('i');
      r.className = 'mo-rip';
      r.style.left = c._x + 'px'; r.style.top = c._y + 'px';
      this.stage.append(r);
      G.fromTo(r, { scale: .3, opacity: 1 }, { scale: 1.4, opacity: 0, duration: RM ? 0 : .5, ease: 'power1.out', onComplete: () => r.remove() });
      await this.wait(110);
      c.classList.remove('down');
      await this.wait(n > 1 ? 80 : 140);
    }
  }
  async type(el, txt, ms = 45) {
    if (RM) { el.textContent += txt; return; }
    for (const ch of txt) { el.textContent += ch; await this.wait(ms); }
  }
  show(el, on = true) { el.classList.toggle('on', on); }
  async drag(c, el, target, ms = 900, ax = .5, ay = .5) {
    const s = this.stage.getBoundingClientRect(), r = el.getBoundingClientRect();
    const g = el.cloneNode(true);
    g.classList.add('mo-ghost');
    Object.assign(g.style, { left: r.left - s.left + 'px', top: r.top - s.top + 'px', width: r.width + 'px', height: r.height + 'px' });
    this.stage.append(g);
    el.classList.add('mo-lift');
    c.classList.add('down');
    await this.wait(160);
    const [tx, ty] = this.pt(target, ax, ay);
    const dx = tx - (r.left - s.left + r.width / 2), dy = ty - (r.top - s.top + r.height / 2);
    G.fromTo(g, { rotation: 0, scale: 1 }, { rotation: -4, scale: 1.04, duration: RM ? 0 : .16 });
    G.to(g, { x: dx, y: dy, duration: RM ? 0 : ms / 1000, ease: EASE });
    this.setCur(c, c._x + dx, c._y + dy, ms);
    await this.wait(ms * .7);
    target.classList.add('hov');
    await this.wait(ms * .3);
    c.classList.remove('down');
    target.classList.remove('hov');
    g.remove();
  }
}

const add = (parent, cls, html) => {
  const d = document.createElement('div');
  d.className = cls;
  if (html) d.innerHTML = html;
  parent.append(d);
  return d;
};

const scenes = {};
/*MO_SCENES*/

if (!G) {
  for (const st of document.querySelectorAll('.mo-stage')) add(st, 'mo-err').textContent = '애니메이션 라이브러리(GSAP)를 불러오지 못했습니다.';
}
for (const fig of G ? document.querySelectorAll('.mo') : []) {
  const x = new Ctx(fig), run = scenes[fig.dataset.scene];
  let ac = null, visible = false;
  const stop = () => { if (ac) { ac.abort(); ac = null; G.killTweensOf(x.stage.querySelectorAll('*')); } };
  const start = async () => {
    stop();
    if (!visible || document.hidden) return;
    const my = (ac = new AbortController());
    x.sig = my.signal;
    try {
      do {
        x.stage.innerHTML = x.tpl;
        await run(x);
        await x.wait(2600);
      } while (!RM && !my.signal.aborted);
    } catch (e) {
      if (e?.name !== 'AbortError') { add(x.stage, 'mo-err').textContent = '장면을 재생하지 못했습니다: ' + e.message; console.error(e); }
    }
  };
  const io = new IntersectionObserver((es) => {
    for (const e of es) { visible = e.isIntersecting; visible ? start() : stop(); }
  }, { threshold: .3 });
  io.observe(x.stage);
  document.addEventListener('visibilitychange', () => { document.hidden ? stop() : start(); });
}
}
