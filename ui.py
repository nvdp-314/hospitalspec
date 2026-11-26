"""Look and motion for the Streamlit app: theme CSS, the ECG hero, and GSAP.

Streamlit has no GSAP hook, so motion() runs a zero-height component whose
script loads GSAP + ScrollTrigger into the parent page and animates
Streamlit's own DOM. The page scrolls inside [data-testid="stMain"], so that
element is ScrollTrigger's scroller.
# ponytail: depends on Streamlit's data-testid names; recheck after upgrading Streamlit.
"""
import streamlit as st
import streamlit.components.v1 as components

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Next:wght@400;600;800&display=swap');
:root {
  --hs-paper: #EEF3F1; --hs-surface: #FFFFFF; --hs-ink: #0E2A33;
  --hs-muted: #557178; --hs-trace: #07775A;
}
html, body, .stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp h1, .stApp h2, .stApp h3 {
  font-family: 'Atkinson Hyperlegible Next', system-ui, sans-serif;
}
.stApp h2, .stApp h3 { font-weight: 800; letter-spacing: -0.015em; color: var(--hs-ink); }
[data-testid="stMainBlockContainer"] { max-width: 1180px; padding-top: 2rem; }

.hs-hero { padding: 1.5rem 0 0.5rem; }
.hs-hero h1 {
  font-size: clamp(2.75rem, 7vw, 5rem); font-weight: 800; line-height: 0.95;
  letter-spacing: -0.035em; color: var(--hs-ink); margin: 0; padding: 0;
}
.hs-hero p { font-size: 1.2rem; line-height: 1.5; color: var(--hs-muted); max-width: 46ch; margin: 1rem 0 0; }
.hs-trace { width: 100%; height: 72px; margin: 1.25rem 0 0.5rem; display: block; overflow: visible; }
.hs-trace path { fill: none; stroke: var(--hs-trace); stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; }
.hs-trace circle { fill: var(--hs-trace); }

.hs-progress {
  position: fixed; left: 0; top: 0; bottom: 0; width: 4px; z-index: 999990;
  background: var(--hs-trace); transform-origin: top; transform: scaleY(0); pointer-events: none;
}
[data-testid="stMetricValue"] { font-weight: 800; letter-spacing: -0.02em; color: var(--hs-ink); }
.stButton button[kind="primary"] { font-weight: 600; padding: 0.55rem 1.6rem; }
</style>"""

# Flat baseline with two heartbeats (P wave, QRS spike, T wave).
_BEAT = "l14 -9 l14 9 h26 l8 7 l11 -54 l12 66 l9 -19 h34 q18 -16 36 0"
_TRACE = (f'<svg class="hs-trace" viewBox="0 0 1200 72" preserveAspectRatio="none" aria-hidden="true">'
          f'<path d="M0 48 h300 {_BEAT} h330 {_BEAT} h240"/><circle r="4.5" cx="0" cy="48" opacity="0"/></svg>')
HERO = """<div class="hs-hero">
  <h1>HospitalSpec</h1>
  <p>Describe a piece of hospital software in one line. You get its requirements,
     the gaps and conflicts in them, and the SDLC model to build it with.</p>
</div>"""

# st.html strips <svg>, so the script inserts the trace itself.
JS = """<script>
const HS_TRACE = '__TRACE__';
(() => {
  const P = window.parent, D = P.document;
  if (P.__hsMotion) return;          // one set-up per browser tab, not per Streamlit rerun
  P.__hsMotion = true;
  const load = src => new Promise((ok, fail) => {
    const s = D.createElement('script'); s.src = src; s.onload = ok; s.onerror = fail; D.head.appendChild(s);
  });
  const CDN = 'https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/';
  load(CDN + 'gsap.min.js').then(() => load(CDN + 'ScrollTrigger.min.js')).then(init)
    .catch(() => { P.__hsMotion = false; });

  function init() {
    const gsap = P.gsap, ST = P.ScrollTrigger;
    gsap.registerPlugin(ST);
    const reduce = P.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const scroller = () => D.querySelector('[data-testid="stMain"]');

    // Scroll trace: a monitor-green line on the left edge that fills as you scroll.
    const bar = D.createElement('div'); bar.className = 'hs-progress'; D.body.appendChild(bar);
    let progress;
    const bindProgress = () => {
      const sc = scroller(); if (!sc) return;
      if (progress) progress.kill();
      progress = gsap.to(bar, { scaleY: 1, ease: 'none',
        scrollTrigger: { scroller: sc, start: 0, end: 'max', scrub: 0.4 } });
    };

    const ensureTrace = () => {
      const h = D.querySelector('.hs-hero');
      if (h && !h.querySelector('.hs-trace')) h.insertAdjacentHTML('beforeend', HS_TRACE);
    };

    // ECG draw: on page load, and again whenever new results arrive.
    const drawTrace = () => {
      const path = D.querySelector('.hs-trace path'), dot = D.querySelector('.hs-trace circle');
      if (!path || reduce) return;
      const len = path.getTotalLength();
      gsap.killTweensOf([path, dot]);
      const tl = gsap.timeline();
      tl.fromTo(path, { strokeDasharray: len, strokeDashoffset: len },
                      { strokeDashoffset: 0, duration: 1.8, ease: 'power1.inOut' });
      const pos = { t: 0 };
      tl.fromTo(dot, { opacity: 1 }, { opacity: 0, duration: 0.4, delay: 1.8 }, 0);
      tl.to(pos, { t: 1, duration: 1.8, ease: 'power1.inOut', onUpdate: () => {
        const p = path.getPointAtLength(pos.t * len);
        dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y);
      } }, 0);
    };
    const heroIn = () => {
      if (reduce) return;
      gsap.from(D.querySelectorAll('.hs-hero h1, .hs-hero p'),
        { y: 18, autoAlpha: 0, duration: 0.7, stagger: 0.12, ease: 'power2.out' });
      drawTrace();
    };

    // Results: each block fades in once, the first time it scrolls into view.
    const seen = new WeakSet();
    const REVEAL = '[data-testid="stMetric"], [data-testid="stDataFrame"], [data-testid="stExpander"],'
                 + '[data-testid="stVegaLiteChart"], [data-testid="stTabs"], [data-testid="stHeading"]';
    const reveal = () => {
      let fresh = false, added = 0;
      D.querySelectorAll(REVEAL).forEach(el => {
        if (seen.has(el) || el.closest('.hs-hero')) return;
        seen.add(el); added++;
        if (el.matches('[data-testid="stMetric"]')) fresh = true;
        if (reduce) return;
        gsap.from(el, { y: 22, autoAlpha: 0, duration: 0.6, ease: 'power2.out',
          scrollTrigger: { scroller: scroller(), trigger: el, start: 'top 92%', once: true } });
        const value = el.querySelector('[data-testid="stMetricValue"] div, [data-testid="stMetricValue"]');
        const n = value && /^\\d+$/.test(value.textContent.trim()) ? +value.textContent.trim() : null;
        if (n) {
          const c = { v: 0 };
          gsap.to(c, { v: n, duration: 1.1, ease: 'power2.out', snap: { v: 1 },
            onUpdate: () => { value.textContent = c.v; } });
        }
      });
      if (fresh) drawTrace();            // a new "reading" came in
      // Only re-measure when new blocks arrived. ScrollTrigger.refresh() briefly
      // scrolls the page, and Streamlit closes any open dropdown on scroll.
      if (added) ST.refresh();
    };

    let pending;
    new P.MutationObserver(records => {
      // Opening a dropdown or tooltip adds a popup layer; that is not new content.
      if (records.every(r => r.target.closest && r.target.closest('[data-baseweb="popover"], [data-baseweb="layer"], [role="listbox"], [data-baseweb="tooltip"]')
                          || [...r.addedNodes].every(n => n.nodeType !== 1 || n.matches('[data-baseweb="layer"], [data-baseweb="popover"]') || n.querySelector?.('[data-baseweb="popover"]')))) return;
      clearTimeout(pending);
      pending = setTimeout(() => {
        ensureTrace();
        if (!progress || progress.scrollTrigger.scroller !== scroller()) bindProgress();
        reveal();
      }, 120);
    }).observe(D.body, { childList: true, subtree: true });
    D.addEventListener('click', e => {   // tab switches change layout heights
      if (e.target.closest('[role="tab"]')) setTimeout(() => ST.refresh(), 60);
    });

    ensureTrace(); bindProgress(); heroIn();
    D.querySelectorAll(REVEAL).forEach(el => seen.add(el));  // leave what's already on screen alone
  }
})();
</script>"""


def apply_theme() -> None:
    st.html(CSS)


def hero() -> None:
    st.html(HERO)


def motion() -> None:
    components.html(JS.replace("__TRACE__", _TRACE), height=0)
