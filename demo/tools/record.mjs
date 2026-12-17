// Record a walkthrough to <demo>/walkthrough-<speaker>.mp4, frame by frame, so voice, face and highlights stay in sync.
//
//   PLAYWRIGHT=<path to the playwright package> node demo/tools/record.mjs demo/blog-1 --page index.html --speaker anand
//       [--fps 25] [--size 1920x1080] [--out walkthrough-anand.mp4]
//
// Opens <page>?record&speaker=<id> in Chrome (Playwright, system Chrome), sets the tour's clock for each frame and
// takes a screenshot. ffmpeg then lays tour/<speaker>/face.mp4 into the presenter circle the page leaves empty and
// adds tour/<speaker>/narration.wav as the sound. Needs ffmpeg and Google Chrome.
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const DEMO = resolve(process.argv[2] || '.');
const arg = (name, def) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : def; };
const fps = Number(arg('fps', 25));
const [W, H] = arg('size', '1920x1080').split('x').map(Number);
const speaker = arg('speaker', 'anand'), pageFile = arg('page', 'index.html');
const out = join(DEMO, arg('out', `walkthrough-${speaker}.mp4`));

const browser = await chromium.launch({ channel: 'chrome', args: ['--hide-scrollbars', '--force-color-profile=srgb'] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light' });
page.on('console', m => { if (m.type() === 'warning' || m.type() === 'error') console.log(`page ${m.type()}: ${m.text()}`); });
await page.goto(`${pathToFileURL(join(DEMO, pageFile))}?record&speaker=${speaker}`);
await page.evaluate(() => window.tourRecorder.ready);
const { duration } = await page.evaluate(() => ({ duration: window.tourRecorder.duration }));
const face = await page.evaluate(() => window.tourRecorder.face());
const S = Math.round(face.size), X = Math.round(face.x), Y = Math.round(face.y);
const frames = Math.ceil(duration * fps);
console.log(`${frames} frames at ${W}x${H}, ${duration.toFixed(1)} s; face ${S}px at ${X},${Y}`);

// the face: square video, cut to a circle with a soft edge, laid into the hole
const circle = `geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip(${S / 2}-hypot(X-${S / 2 - 0.5},Y-${S / 2 - 0.5})+0.5,0,1)'`;
const ffmpeg = spawn('ffmpeg', ['-v', 'error', '-y',
  '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
  '-i', join(DEMO, `tour/${speaker}/face.mp4`), '-i', join(DEMO, `tour/${speaker}/narration.wav`),
  '-filter_complex', `[1:v]fps=${fps},scale=${S}:${S}:flags=lanczos,format=rgba,${circle}[f];[0:v][f]overlay=${X}:${Y}:eof_action=pass,format=yuv420p[v]`,
  '-map', '[v]', '-map', '2:a', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
  '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = new Promise((resolve, reject) => ffmpeg.on('close', c => (c ? reject(new Error(`ffmpeg exit ${c}`)) : resolve())));

const t0 = Date.now();
for (let f = 0; f < frames; f++) {
  await page.evaluate(t => window.tourRecorder.render(t), f / fps);
  const jpg = await page.screenshot({ type: 'jpeg', quality: 92 });
  if (!ffmpeg.stdin.write(jpg)) await new Promise(r => ffmpeg.stdin.once('drain', r));
  if (f % (fps * 5) === 0) console.log(`  ${(f / fps).toFixed(0)} s / ${duration.toFixed(0)} s  (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
}
ffmpeg.stdin.end();
await done;
await browser.close();
console.log(`${out} written`);
