'use strict';
// Walkthrough player: plays a narrated, lip-synced tour over any HTML page.
//
// The page loads, in order: player.css, each presenter's tour/<speaker>/timeline.js (narrate.py), the page's
// scenes.js, then this file. scenes.js sets
//   window.TOUR_CONFIG = { base: 'tour/', title, url, end: { title, body }, hide: ['.selector'], accent: '#e8590c' }
//   window.TOUR_SCENES = { '<cue id>': c => { ... }, ... }      // one function per "### <cue id>" in script.md
// A scene says what happens while its line is spoken, at times taken from the words themselves:
//   c.w('word')            when that word is said (first match; c.w('word', after) to look later in the line)
//   c.scroll(target, { at, block: 'center' | 'start', dur })   c.spot(target, { at, pad, color })
//   c.mark(root, 'exact phrase', { at, until, color })         c.callout({ at, until, eyebrow, count: { to }, title, body })
//   c.cls(target, 'class', { at, until })   adds a class of the page's own (for its own highlight style)
//   c.zoom(img, { at, until })              enlarges a picture; c.spot(c.inZoom([x0, y0, x1, y1])) rings part of it
// A target is a CSS selector, an element, a function returning one, or an array of these (their union).
// Everything is a function of one clock, the presenter video's time, so pausing, jumping between parts and the
// frame-by-frame recording (?record&speaker=<id>, used by record.mjs) all show the same thing.
(() => {
  const TLS = window.TOUR_TIMELINES || {}, SCENES = window.TOUR_SCENES || {}, CFG = window.TOUR_CONFIG || {};
  const speakers = Object.keys(TLS);
  if (!speakers.length) return;
  const params = new URLSearchParams(location.search);
  const RECORD = params.has('record');
  const BASE = CFG.base || 'tour/';
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const easeOut = k => 1 - (1 - k) ** 3;
  const easeInOut = k => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);
  const norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') n.className = v; else if (k.startsWith('on')) n[k] = v; else n.setAttribute(k, v);
    }
    n.append(...kids.filter(k => k != null && k !== false));
    return n;
  };
  const resolve = x => (typeof x === 'string' ? document.querySelector(x) : typeof x === 'function' ? x() : x);
  const nodes = t => (t == null ? [] : [t].flat().map(resolve).filter(Boolean));
  if (CFG.accent) document.documentElement.style.setProperty('--tp-accent', CFG.accent);

  // light or dark, from the page's own background
  const rgb = getComputedStyle(document.body).backgroundColor.match(/\d+(\.\d+)?/g)?.map(Number) || [255, 255, 255, 1];
  const dark = (rgb[3] ?? 1) > 0.1 && (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) < 110;
  document.documentElement.classList.toggle('tp-dark', dark);

  // -- the scene list for one presenter's timing
  let TL, cues, parts, lastEnd, acts, ui = null;
  const wrapped = new Map();
  const zoomBox = { rect: null };                  // where the enlarged picture is on screen, this frame
  function compile(speaker) {
    TL = TLS[speaker]; cues = TL.cues; parts = [];
    for (const c of cues) if (!parts.length || parts.at(-1).id !== c.part) parts.push({ id: c.part, title: c.chapter, start: c.start });
    parts.forEach((p, i) => { p.end = parts[i + 1]?.start ?? TL.duration; });
    lastEnd = cues.at(-1).end;
    acts = { scrolls: [], spots: [], marks: [], callouts: [], classes: [], zooms: [] };
    for (const cue of cues) {
      const part = parts.find(p => p.id === cue.part);
      const c = {
        start: cue.start, end: cue.end, partEnd: part.end,
        w(...alts) {
          const after = typeof alts.at(-1) === 'number' ? alts.pop() : 0;
          for (const a of alts) {
            const ok = x => cue.start + x.s >= after - 1e-3;
            const hit = cue.words.find(x => ok(x) && norm(x.w) === norm(a)) || cue.words.find(x => ok(x) && norm(x.w).startsWith(norm(a)));
            if (hit) return cue.start + hit.s;
          }
          console.warn(`tour: "${alts[0]}" not heard in ${cue.id}; placed by its position in the line`);
          return cue.start + (cue.end - cue.start) * Math.max(0, cue.text.toLowerCase().indexOf(alts[0].toLowerCase())) / cue.text.length;
        },
        scroll: (target, { at = cue.start - 0.25, block = 'center', dur = 0.9, y } = {}) => acts.scrolls.push({ T: at, target, block, dur, y }),
        spot: (target, { at = cue.start, pad = 12, color } = {}) => acts.spots.push({ T: at, target, pad, color }),
        mark: (root, phrase, { at = cue.start, until = part.end - 0.1, color } = {}) => acts.marks.push({ T: at, root, phrase, until, color }),
        callout: ({ at = cue.start, until = cue.end + 0.2, ...spec } = {}) => acts.callouts.push({ T: at, until, ...spec }),
        cls: (target, name, { at = cue.start, until = part.end } = {}) => acts.classes.push({ T: at, until, target, name }),
        zoom: (img, { at = cue.start, until = cue.end + 0.1, width } = {}) => acts.zooms.push({ T: at, until, img, width }),
        inZoom: box => ({ rect: () => zoomBox.rect && { left: zoomBox.rect.left + box[0] * zoomBox.rect.width,
          top: zoomBox.rect.top + box[1] * zoomBox.rect.height, right: zoomBox.rect.left + box[2] * zoomBox.rect.width,
          bottom: zoomBox.rect.top + box[3] * zoomBox.rect.height, fixed: true } }),
      };
      SCENES[cue.id]?.(c);
    }
    for (const k of Object.keys(acts)) acts[k].sort((a, b) => a.T - b.T);
    for (const m of acts.marks) {
      const key = `${nodes(m.root)[0]?.textContent.length}|${m.phrase}`;
      m.node = wrapped.get(key) || wrap(m.root, m.phrase);
      wrapped.set(key, m.node);
    }
    const H = innerHeight, max = document.documentElement.scrollHeight - H;
    for (const s of acts.scrolls) {
      if (s.y != null) continue;
      const r = docRect(nodes(s.target));
      if (!r) { s.y = 0; continue; }
      s.y = s.block === 'start' || r.bottom - r.top > H - 240 ? r.top - 90 : (r.top + r.bottom) / 2 - H * 0.44;
      s.y = clamp(s.y, 0, max);
    }
    for (const s of acts.spots) s.nodes = nodes(s.target);
    for (const k of acts.classes) k.nodes = nodes(k.target);
    for (const z of acts.zooms) z.node = nodes(z.img)[0];
  }
  function wrap(root, phrase) {
    const node = nodes(root)[0];
    if (!node) return null;
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let t; (t = walk.nextNode());) {
      const k = t.data.indexOf(phrase);
      if (k < 0) continue;
      const range = document.createRange();
      range.setStart(t, k); range.setEnd(t, k + phrase.length);
      const m = el('mark', { class: 'tp-mark' });
      range.surroundContents(m);
      return m;
    }
    console.warn(`tour: phrase not found: ${phrase}`);
    return null;
  }
  // a union of rects in page coordinates (fixed ones, like the enlarged picture, are converted)
  function docRect(list, pad = 0) {
    const rs = list.map(n => (n.rect ? n.rect() : n.getBoundingClientRect())).filter(r => r && (r.right - r.left || r.bottom - r.top));
    if (!rs.length) return null;
    return { left: Math.min(...rs.map(r => r.left)) - pad, top: Math.min(...rs.map(r => r.top)) + scrollY - pad,
      right: Math.max(...rs.map(r => r.right)) + pad, bottom: Math.max(...rs.map(r => r.bottom)) + scrollY + pad };
  }

  async function prepare() {
    for (const img of document.images) img.loading = 'eager';
    await Promise.all([...document.images].map(img => img.decode().catch(() => {})));
    await document.fonts?.ready;
    // hidden while the tour shows (a stylesheet rule, so the page's own scripts can't bring them back)
    if (CFG.hide?.length && !ui) document.head.append(el('style', {}, `.tp-on :is(${CFG.hide.join(', ')}) { visibility: hidden !important; }`));
    ui ||= buildUi();
  }

  function buildUi() {
    const u = {
      spot: el('div', { class: 'tp-spot', 'aria-hidden': 'true' }),
      zoom: el('figure', { class: 'tp-zoom', 'aria-hidden': 'true' }, el('img', { alt: '' })),
      callout: el('div', { class: 'tp-callout tp-glass', 'aria-hidden': 'true' }),
      chapter: el('div', { class: 'tp-chapter tp-glass', 'aria-hidden': 'true' }),
      fill: el('span'),
      caption: el('p', { class: 'tp-caption', 'aria-live': 'polite' }),
      where: el('span', { class: 'tp-where' }),
      play: el('button', { type: 'button', onclick: () => togglePause() }, 'Pause'),
      end: el('div', { class: 'tp-end tp-glass', role: 'dialog', 'aria-label': 'Walkthrough finished', hidden: '' },
        el('b', {}, CFG.end?.title || 'Thanks for watching'), CFG.end?.body && el('p', {}, CFG.end.body),
        el('div', { class: 'tp-end-actions' },
          !RECORD && el('button', { type: 'button', onclick: () => restart() }, 'Watch again'),
          CFG.url && el('a', { class: 'primary', href: CFG.url, target: '_blank', rel: 'noopener' }, CFG.end?.link || 'Open the page'))),
      presenter: el('figure', { class: 'tp-presenter' + (RECORD ? ' hole' : ''), 'aria-hidden': 'true', hidden: '' }),
      ai: el('div', { class: 'tp-ai', 'aria-hidden': 'true', hidden: '' }, 'AI VOICE · AI LIP SYNC'),
    };
    u.bar = el('nav', { class: 'tp-bar tp-glass', 'aria-label': 'Walkthrough', hidden: '' },
      el('div', { class: 'tp-progress', 'aria-hidden': 'true' }, u.fill), u.caption,
      el('div', { class: 'tp-controls' },
        el('button', { type: 'button', title: 'Previous part (Left arrow)', onclick: () => jump(-1) }, '‹'), u.play,
        el('button', { type: 'button', title: 'Next part (Right arrow)', onclick: () => jump(1) }, '›'),
        u.where, el('span', { class: 'grow' }),
        el('button', { type: 'button', onclick: () => stop() }, 'Exit', el('kbd', {}, 'Esc'))));
    document.body.append(u.zoom, u.spot, u.callout, u.chapter, u.presenter, u.ai, u.bar, u.end);
    return u;
  }

  // -- the page at time t (seconds)
  let shown = {}, words = [];
  function render(t, { scroll = true } = {}) {
    if (scroll) {
      let y = 0;
      for (const s of acts.scrolls) { if (t < s.T) break; y += (s.y - y) * easeInOut(clamp((t - s.T) / s.dur)); }
      window.scrollTo({ top: Math.round(y), behavior: 'instant' });
    }
    for (const k of acts.classes) for (const n of k.nodes) n.classList.toggle(k.name, k.T <= t && t < k.until);
    // enlarged picture: grows out of the picture on the page and shrinks back into it
    const z = acts.zooms.findLast(x => x.T <= t && t < x.until + 0.45);
    zoomBox.rect = null;
    if (z?.node) {
      const img = ui.zoom.firstChild;
      if (img.getAttribute('src') !== z.node.currentSrc) img.src = z.node.currentSrc || z.node.src;
      const src = z.node.getBoundingClientRect(), ratio = (z.node.naturalWidth || 16) / (z.node.naturalHeight || 10);
      const face = (ui.presenter.offsetWidth || 200) + 70;
      let w = Math.min(z.width || 1100, innerWidth - 2 * face, (innerHeight - 190) * ratio), h = w / ratio;
      const target = { left: (innerWidth - face - w) / 2 + 10, top: Math.max(70, (innerHeight - 110 - h) / 2), width: w, height: h };
      const k = easeOut(clamp((t - z.T) / 0.5)) * (1 - easeInOut(clamp((t - z.until) / 0.45)));
      const r = { left: src.left + (target.left - src.left) * k, top: src.top + (target.top - src.top) * k,
        width: src.width + (target.width - src.width) * k, height: src.height + (target.height - src.height) * k };
      Object.assign(ui.zoom.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`, opacity: clamp(k * 3) });
      zoomBox.rect = { ...r, right: r.left + r.width, bottom: r.top + r.height };
    } else ui.zoom.style.opacity = 0;
    // spotlight: glides from target to target
    let i = -1;
    while (i + 1 < acts.spots.length && acts.spots[i + 1].T <= t) i++;
    const cur = acts.spots[i], prev = acts.spots[i - 1];
    let rect = null, alpha = 0;
    const live = s => s?.nodes.length && docRect(s.nodes, s.pad);
    if (live(cur)) {
      rect = live(cur);
      const from = live(prev), k = easeOut(clamp((t - cur.T) / 0.55));
      if (from) for (const side of ['left', 'top', 'right', 'bottom']) rect[side] = from[side] + (rect[side] - from[side]) * k;
      alpha = from ? 1 : clamp((t - cur.T) / 0.3);
    } else if (cur && live(prev)) { rect = live(prev); alpha = 1 - clamp((t - cur.T) / 0.3); }
    if (rect) Object.assign(ui.spot.style, { left: `${rect.left}px`, top: `${rect.top - scrollY}px`,
      width: `${rect.right - rect.left}px`, height: `${rect.bottom - rect.top}px` });
    ui.spot.style.opacity = rect ? alpha : 0;
    ui.spot.style.setProperty('--ring', cur?.color || 'var(--tp-accent)');
    for (const m of acts.marks) {
      if (!m.node) continue;
      if (t < m.T - 0.05 && acts.marks.some(o => o !== m && o.node === m.node && o.T <= t)) continue;
      m.node.style.setProperty('--hl-size', `${(t < m.T ? 0 : easeOut(clamp((t - m.T) / 0.6)) * 100).toFixed(1)}%`);
      m.node.style.setProperty('--hl-a', (1 - clamp((t - m.until) / 0.4)).toFixed(3));
      m.node.style.setProperty('--hl', m.color || 'var(--tp-accent)');
    }
    // callout: beside the spotlight (or the enlarged picture), never over the presenter
    const co = acts.callouts.findLast(c => c.T <= t && t < c.until + 0.3);
    if (co !== shown.callout) {
      shown.callout = co;
      if (co) {
        ui.stat = co.count ? el('strong', { class: 'tp-stat' }) : null;
        ui.callout.replaceChildren(...[co.eyebrow && el('span', { class: 'tp-eyebrow' }, co.eyebrow), ui.stat,
          co.title && el('b', {}, co.title), co.body && el('p', {}, co.body)].filter(Boolean));
        ui.callout.style.setProperty('--tp-accent', co.color || '');
      }
    }
    if (co) {
      const a = clamp((t - co.T) / 0.3) * (1 - clamp((t - co.until) / 0.3));
      if (ui.stat) ui.stat.textContent = Math.round(co.count.to * easeOut(clamp((t - co.T) / 1.0))).toLocaleString('en-US') + (co.count.suffix || '');
      const near = zoomBox.rect || (rect && { left: rect.left, right: rect.right, top: rect.top - scrollY, bottom: rect.bottom - scrollY });
      const w = ui.callout.offsetWidth, h = ui.callout.offsetHeight, face = ui.presenter.offsetWidth + 60;
      let x, y;
      if (!near) { x = innerWidth - w - face; y = 90; }
      else if (near.right + 28 + w < innerWidth - 24) { x = near.right + 28; y = near.top; }
      else if (near.left - 28 - w > 24) { x = near.left - 28 - w; y = near.top; }
      else { x = near.right - w - 16; y = near.top + 16; }
      y = clamp(y, 80, innerHeight - h - (x + w > innerWidth - face ? face + 60 : 110));
      ui.callout.style.transform = `translate(${Math.round(x)}px, ${Math.round(y + (1 - a) * 10)}px)`;
      ui.callout.style.opacity = a;
    } else ui.callout.style.opacity = 0;
    // chapter card at the start of each part
    const part = parts.findLast(p => p.start - 0.3 <= t) || parts[0];
    if (part !== shown.part) {
      shown.part = part;
      ui.chapter.replaceChildren(el('span', {}, String(parts.indexOf(part) + 1).padStart(2, '0')), el('b', {}, part.title));
      ui.where.textContent = `${parts.indexOf(part) + 1}/${parts.length} · ${part.title}`;
    }
    const ca = clamp((t - part.start + 0.3) / 0.3) * (1 - clamp((t - part.start - 2.0) / 0.4));
    ui.chapter.style.opacity = ca;
    ui.chapter.style.translate = `-50% ${((1 - ca) * -12).toFixed(1)}px`;
    // captions, word by word
    const cue = cues.findLast(c => c.start - 0.2 <= t) || cues[0];
    if (cue !== shown.cue) {
      shown.cue = cue;
      const said = cue.text.split(/\s+/), heard = cue.words, n = said.length, m = heard.length;
      words = said.map((w, k) => ({ span: el('span', {}, w),
        at: cue.start + (m ? heard[Math.min(m - 1, Math.floor((k * m) / n))].s : (k / n) * (cue.end - cue.start)) }));
      ui.caption.replaceChildren(...words.flatMap((w, k) => (k ? [' ', w.span] : [w.span])));
    }
    for (const w of words) w.span.classList.toggle('said', w.at <= t + 0.05);
    ui.bar.style.opacity = 1 - clamp((t - lastEnd - 0.3) / 0.4);
    ui.fill.style.width = `${clamp(t / TL.duration) * 100}%`;
    const ea = clamp((t - lastEnd - 0.4) / 0.4);
    ui.end.hidden = ea <= 0;
    ui.end.style.opacity = ea;
  }
  function showUi(on) {
    for (const n of [ui.bar, ui.presenter, ui.ai]) n.hidden = !on;
    document.documentElement.classList.toggle('tp-on', on);
  }

  // -- recording (record.mjs): it sets the time, takes a screenshot, and lays the face into the hole
  if (RECORD) {
    const speaker = params.get('speaker') || speakers[0];
    window.tourRecorder = {
      duration: TLS[speaker].duration,
      ready: (async () => { await prepare(); compile(speaker); showUi(true); render(0); })(),
      render: t => render(t),
      face: () => { const r = ui.presenter.getBoundingClientRect(); return { x: r.left, y: r.top, size: r.width }; },
    };
    return;
  }

  // -- watching: the presenter video keeps time
  let media = null, running = false, frame = 0;
  const launch = el('div', { class: 'tp-launch tp-glass' }, el('b', {}, CFG.title || 'Watch a walkthrough'),
    ...speakers.map(s => el('button', { type: 'button', onclick: () => start(s) },
      el('img', { src: `${BASE}${s}/face.jpg`, alt: '' }),
      el('span', {}, `With ${TLS[s].name}`, el('small', {}, `${Math.round(TLS[s].duration)} s · AI voice and lip sync`)))));
  document.body.append(launch);

  function loop() {
    if (!running) return;
    render(media.currentTime, { scroll: !media.paused });
    frame = requestAnimationFrame(loop);
  }
  async function start(speaker) {
    launch.hidden = true;
    await prepare();
    compile(speaker);
    shown = {};
    media = el('video', { playsinline: '', preload: 'auto' });
    media.src = `${BASE}${speaker}/face.mp4`;
    media.onended = () => { ui.play.textContent = 'Play'; };
    ui.presenter.replaceChildren(media);
    showUi(true);
    running = true;
    media.play().catch(() => {});
    ui.play.textContent = 'Pause';
    document.documentElement.classList.remove('tp-paused');
    cancelAnimationFrame(frame);
    loop();
  }
  function togglePause() {
    if (!running) return;
    if (media.paused) { if (media.ended) media.currentTime = 0; media.play(); } else media.pause();
    document.documentElement.classList.toggle('tp-paused', media.paused);
    ui.play.textContent = media.paused ? 'Play' : 'Pause';
  }
  function jump(d) {
    if (!running) return;
    const i = parts.findLastIndex(p => p.start - 0.3 <= media.currentTime);
    media.currentTime = Math.max(0, parts[clamp(i + d, 0, parts.length - 1)].start - 0.3);
  }
  function restart() { media.currentTime = 0; if (media.paused) togglePause(); }
  function stop() {
    running = false;
    cancelAnimationFrame(frame);
    media?.pause();
    for (const m of acts.marks) m.node?.style.setProperty('--hl-size', '0%');
    for (const k of acts.classes) for (const n of k.nodes) n.classList.remove(k.name);
    for (const n of [ui.spot, ui.callout, ui.chapter, ui.zoom]) n.style.opacity = 0;
    showUi(false);
    ui.end.hidden = true;
    document.documentElement.classList.remove('tp-paused');
    launch.hidden = false;
  }
  addEventListener('keydown', e => {
    if (!running || e.target.closest?.('input, textarea')) return;
    const act = { ' ': togglePause, ArrowLeft: () => jump(-1), ArrowRight: () => jump(1), Escape: stop }[e.key];
    if (act) { e.preventDefault(); e.stopImmediatePropagation(); act(); }
  }, true);
})();
