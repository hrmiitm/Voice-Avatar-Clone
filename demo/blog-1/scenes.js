'use strict';
// What the page shows while each line of script.md is spoken (played by ../tools/player.js).
window.TOUR_CONFIG = {
  base: 'tour/',
  title: 'Watch a 1-minute walkthrough',
  url: 'https://www.s-anand.net/blog/52-ways-i-specify-and-verify-agents/',
  end: { title: 'Thanks for watching', body: '52 ways to tell AI agents what to do, and to check their work.', link: 'Read the full post' },
  accent: '#e8590c',
  hide: ['#top-link'],
};

(() => {
  const RED = '#e03131';
  const post = () => document.querySelector('.post-content');
  const para = text => () => [...post().querySelectorAll(':scope > p')].find(p => p.textContent.includes(text));
  const list = i => () => post().querySelectorAll(':scope > ol')[i];   // 0 problems, 1 top specify, 2 #28-30, 3 top verify, 4 #19-22
  const item = (i, k) => () => list(i)()?.children[k];
  const specChart = '.post-content img[src*="specification"]', verifyChart = '.post-content img[src*="verification"]';
  // cards on the two charts, as fractions of the picture: [left, top, right, bottom]
  const SPEC = { title: [0.105, 0.04, 0.385, 0.115], save: [0.178, 0.283, 0.334, 0.44], format: [0.178, 0.448, 0.334, 0.585],
    source: [0.338, 0.283, 0.494, 0.46] };
  const VERIFY = { title: [0.38, 0.04, 0.612, 0.115], run: [0.338, 0.283, 0.494, 0.398], stage: [0.658, 0.283, 0.814, 0.392],
    check: [0.498, 0.283, 0.654, 0.423] };

  window.TOUR_SCENES = {
    'intro-1': c => {
      c.scroll(null, { y: 0, at: 0, dur: 0.01 });
      c.spot('.post-title', { at: c.start + 0.05, pad: 14 });
      const t52 = c.w('fifty', '52');
      c.spot(['.post-title', '.post-description'], { at: t52, pad: 14 });
      c.mark('.post-description', '52 techniques', { at: t52 });
      c.callout({ at: t52, until: c.end + 0.2, eyebrow: 'IN THIS POST', count: { to: 52 }, title: 'techniques',
        body: '30 to specify the work, 22 to verify it' });
      c.mark('.post-description', 'verify its results', { at: c.w('check') });
    },
    'intro-2': c => {
      c.scroll(para('Luckily'), { dur: 0.7 });
      c.spot(para('Luckily'));
      const t = c.w('eleven', '11');
      c.mark(para('Luckily'), 'searched over 11,000 prompts', { at: t });
      c.callout({ at: t, until: c.end + 0.25, eyebrow: 'MINED FROM', count: { to: 11000 }, title: 'real prompts to agents' });
    },
    'specify-1': c => {
      c.scroll(specChart, { at: c.start - 0.4, dur: 0.6 });
      c.zoom(specChart, { at: c.start + 0.1, until: c.end + 0.15 });
      c.spot(c.inZoom(SPEC.title), { at: c.start + 0.45, pad: 6 });
      c.callout({ at: c.w('thirty', '30'), until: c.w('save') - 0.1, eyebrow: 'SPECIFY', count: { to: 30 }, title: 'ways, in six groups' });
      c.spot(c.inZoom(SPEC.save), { at: c.w('save') - 0.15, pad: 4 });
      c.spot(c.inZoom(SPEC.format), { at: c.w('output') - 0.15, pad: 4 });
      c.spot(c.inZoom(SPEC.source), { at: c.w('point') - 0.15, pad: 4 });
    },
    'specify-2': c => {
      c.scroll(list(1), { at: c.start - 0.3, dur: 0.5 });
      c.spot(list(1), { at: c.start });
      c.mark(item(1, 0), 'Say where and how to save it', { at: c.start + 0.1 });
      c.mark(item(1, 1), 'Give it the output format', { at: c.start + 0.35 });
      c.mark(item(1, 2), 'Point it to the right source', { at: c.start + 0.6 });
    },
    'specify-3': c => {
      c.scroll(item(2, 2), { dur: 0.7 });
      c.spot(item(2, 2), { at: c.start + 0.2 });
      c.mark(item(2, 2), 'Just say', { at: c.w('continue') - 0.1 });
    },
    'verify-1': c => {
      c.scroll(verifyChart, { at: c.start - 0.4, dur: 0.7 });
      c.zoom(verifyChart, { at: c.start + 0.1, until: c.end + 0.15 });
      c.spot(c.inZoom(VERIFY.title), { at: c.start + 0.45, pad: 6 });
      c.callout({ at: c.w('twenty', '22'), until: c.w('run') - 0.1, eyebrow: 'VERIFY', count: { to: 22 }, title: 'ways to check the work' });
      c.spot(c.inZoom(VERIFY.run), { at: c.w('run') - 0.15, pad: 4 });
      c.spot(c.inZoom(VERIFY.stage), { at: c.w('stage') - 0.15, pad: 4 });
      c.spot(c.inZoom(VERIFY.check), { at: c.w('check') - 0.15, pad: 4 });
    },
    'verify-2': c => {
      const p = para('Again, most people');
      c.scroll(p, { at: c.start - 0.3, dur: 0.6 });
      c.spot(p, { at: c.start });
      c.mark(p, '#3 was initially a surprise to me', { at: c.w('surprise') });
      c.mark(p, 'break', { at: c.w('break'), color: RED });
    },
    'verify-3': c => {
      c.scroll(list(4), { dur: 0.6 });
      c.spot(item(4, 2), { at: c.w('flag') - 0.15 });
      c.mark(item(4, 2), 'Flag the guesses', { at: c.w('flag') });
      c.spot(item(4, 3), { at: c.w('fail') - 0.15, color: RED });
      c.mark(item(4, 3), 'Fail loudly', { at: c.w('fail'), color: RED });
    },
    'close-1': c => {
      const tip = para('Better yet'), prompt = '.post-content > blockquote:last-of-type';
      c.scroll([tip, prompt], { at: c.start - 0.35, dur: 0.7 });
      c.spot(tip, { at: c.start });
      const paste = c.w('paste');
      c.mark(tip, 'paste this in your agent', { at: paste });
      c.spot(prompt, { at: paste + 0.2 });
      c.callout({ at: paste + 0.2, until: c.end + 0.3, eyebrow: 'TRY IT', title: 'Paste this into your agent',
        body: 'It lists the techniques you tend to miss' });
      c.spot(null, { at: c.end + 0.4 });
    },
  };
})();
