// What themes.html shows while each line of script.md is spoken (player API: see demo/tools/player.js).
// Each theme opens its demo with the page's own highlight (.shot.on), then enlarges the screenshot and rings
// the detail being described. Ring boxes are fractions of the screenshot: [left, top, right, bottom].
window.TOUR_CONFIG = {
  base: 'tour/',
  title: 'Watch a 1-minute walkthrough',
  accent: '#ff8a3d',
  hide: ['.hint'],
  end: { title: 'Six themes, 259 demos', body: 'The builder of each demo is named on its card. Ask them for a run-through.' },
};

(() => {
  const shot = id => `#${id}`;
  const img = id => `#${id} .frame img`;
  const color = id => getComputedStyle(document.getElementById(id.split('-')[0])).getPropertyValue('--c').trim();
  // open one demo: scroll to it, use the page's own highlight, and spotlight it in its theme's colour
  const open = (c, id) => {
    c.scroll(shot(id), { at: c.start - 0.35, dur: 0.8 });
    c.cls(shot(id), 'on', { at: c.start - 0.2, until: c.partEnd });
    c.spot(shot(id), { at: c.start - 0.1, pad: 14, color: color(id) });
  };
  const ring = (c, id, box, at) => c.spot(c.inZoom(box), { at, pad: 6, color: color(id) });

  window.TOUR_SCENES = {
    'intro-1': c => {
      c.scroll(null, { y: 0, at: 0, dur: 0.01 });
      c.spot('.hero h1', { at: c.start, pad: 14 });
      const demos = c.w('demos');
      c.spot('.hero p', { at: demos - 0.4, pad: 10 });
      c.mark('.hero p', '259 demos', { at: demos - 0.3 });
      c.callout({ at: demos - 0.3, until: c.end + 0.2, eyebrow: 'SINCE SEPTEMBER', count: { to: 259 }, title: 'demos',
        body: 'from 32 recorded team demo meetings' });
      c.spot('.hero .nav', { at: c.w('six'), pad: 12 });
    },
    'measure-1': c => {
      const id = 'measure-1';
      open(c, id);
      c.zoom(img(id), { at: c.w('each'), until: c.end + 0.15 });
      ring(c, id, [0.22, 0.36, 0.81, 0.61], c.w('dot'));
      ring(c, id, [0.2, 0.3, 0.37, 0.61], c.w('far'));
      ring(c, id, [0.22, 0.58, 0.81, 0.65], c.w('cost'));
      c.callout({ at: c.w('cost'), until: c.end + 0.15, eyebrow: 'HOW TO READ IT', title: 'Lower and left is better',
        body: 'Fewer counting mistakes, for less money', color: color(id) });
    },
    'dependable-1': c => {
      const id = 'dependable-1';
      open(c, id);
      const see = c.w('see');
      c.zoom(img(id), { at: see - 0.3, until: c.end + 0.15 });
      ring(c, id, [0.33, 0.18, 0.84, 0.65], c.w('orange'));
      const fall = c.w('fall');
      ring(c, id, [0.74, 0.56, 0.86, 0.66], fall);
      c.callout({ at: c.w('fourteen', '14'), until: c.end + 0.15, eyebrow: 'ERRORS', title: '14% → under 1%',
        body: 'as more models double-check', color: color(id) });
    },
    'perception-3': c => {
      const id = 'perception-3';
      open(c, id);
      c.zoom(img(id), { at: c.w('tracked'), until: c.end + 0.15 });
      ring(c, id, [0.21, 0.54, 0.97, 0.74], c.w('cards'));
      c.callout({ at: c.w('cards'), until: c.end + 0.15, eyebrow: 'SPONSOR SCREEN TIME', title: 'Who owned the goals',
        body: 'Three matches, brand by brand', color: color(id) });
    },
    'agents-2': c => {
      const id = 'agents-2';
      open(c, id);
      c.zoom(img(id), { at: c.w('simulated'), until: c.end + 0.15 });
      ring(c, id, [0.08, 0.36, 0.49, 0.6], c.w('logs'));
      ring(c, id, [0.5, 0.27, 0.9, 0.48], c.w('calls'));
      ring(c, id, [0.5, 0.6, 0.83, 0.68], c.w('asks'));
      c.callout({ at: c.w('asks'), until: c.end + 0.15, eyebrow: 'SIMULATED', title: 'It asks before it acts',
        body: 'Roll back checkout? Yes or no.', color: color(id) });
    },
    'sensors-1': c => {
      const id = 'sensors-1';
      open(c, id);
      c.zoom(img(id), { at: c.w('phone'), until: c.end + 0.6 });
      ring(c, id, [0.05, 0.3, 0.68, 0.79], c.w('four'));
      const tap = c.w('tap');
      ring(c, id, [0.055, 0.55, 0.35, 0.785], tap);
      ring(c, id, [0.72, 0.62, 0.97, 0.79], c.w('chord'));
      c.callout({ at: c.w('chord'), until: c.end + 0.6, eyebrow: 'DESK BAND', title: 'Spot 4: E minor',
        body: 'The phone hears the knock and knows the spot', color: color(id) });
    },
    'learning-1': c => {
      const id = 'learning-1';
      open(c, id);
      c.zoom(img(id), { at: c.w('windows'), until: c.end + 0.15 });
      ring(c, id, [0.0, 0.19, 0.995, 0.9], c.w('three'));
      ring(c, id, [0.0, 0.135, 0.8, 0.19], c.w('red'));
      c.callout({ at: c.w('red'), until: c.end + 0.15, eyebrow: 'ROE WALK', title: 'Two people, one door',
        body: 'Only teamwork opens it', color: color(id) });
    },
    'close-1': c => {
      const builder = c.w('builder');
      c.cls(shot('learning-1'), 'on', { at: c.start - 0.3, until: c.w('card') });
      c.spot(`${shot('learning-1')} .who`, { at: builder - 0.3, pad: 8, color: color('learning-1') });
      c.mark(`${shot('learning-1')} .who`, 'Sujal Raj Pradhan', { at: builder - 0.2, color: color('learning-1') });
      const card = c.w('card');
      c.scroll(null, { y: 0, at: card, dur: 1.1 });
      c.spot('.hero .nav', { at: card + 0.7, pad: 12 });
      c.spot(null, { at: c.end + 0.5 });
    },
  };
})();
