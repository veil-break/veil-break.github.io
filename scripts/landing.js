// landing.js — the scroll is the run. One reading per frame: how far it has come, in beats (--p, which every beat's
// cut is a function of in styles/pages/landing.css), and which beat is on stage. This file writes custom properties,
// classes and attributes only; everything seen is CSS.
import { beatAt, nearBeat, restingBeat, runProgress } from './lib/run.js';

const REST = 140; // ms without a scroll event before the run is taken to have stopped

const root = document.documentElement;
const beats = [...document.querySelectorAll('.beat')];
const ticks = [...document.querySelectorAll('.rail a')];
const still = matchMedia('(prefers-reduced-motion: reduce)');
const fine = matchMedia('(pointer: fine)');
let onStage = -1;
let queued = 0;
let heading = 0;
let lastTop = scrollY;
let rest = 0;
let touching = false;

const beatSize = () => beats[1].offsetTop - beats[0].offsetTop;

const render = () => {
  queued = 0;
  const progress = runProgress(scrollY, beatSize(), beats.length);
  const beat = beatAt(progress);
  // reduced motion: no scrubbed cut, the scene changes whole
  const shown = still.matches ? beat : progress;
  root.style.setProperty('--p', shown.toFixed(4));
  beats.forEach((element, index) => element.classList.toggle('is-near', nearBeat(index, shown)));
  if (beat === onStage) return;
  onStage = beat;
  root.dataset.beat = String(beat);
  beats.forEach((element, index) => element.classList.toggle('is-on', index === beat));
  ticks.forEach((tick, index) => (index === beat ? tick.setAttribute('aria-current', 'step') : tick.removeAttribute('aria-current')));
};

// A wheel or a key rarely stops on a beat, and scroll snap sends a single wheel notch back where it came from. So once
// the scroll rests, finish the cut it started. Touch keeps the browser's own snap (a held finger is not a rest).
const settle = () => {
  if (!fine.matches || touching) return;
  const size = beatSize();
  const top = restingBeat(scrollY / size, heading, beats.length) * size;
  heading = 0;
  if (Math.abs(top - scrollY) > 1) scrollTo({ top }); // smooth, or a cut under reduced motion: the stylesheet's scroll-behavior
};

const scrolled = () => {
  heading = Math.sign(scrollY - lastTop) || heading;
  lastTop = scrollY;
  clearTimeout(rest);
  rest = setTimeout(settle, REST);
  queued ||= requestAnimationFrame(render);
};

addEventListener('scroll', scrolled, { passive: true });
addEventListener('resize', scrolled);
addEventListener('touchstart', () => { touching = true; }, { passive: true });
for (const type of ['touchend', 'touchcancel']) addEventListener(type, () => { touching = false; scrolled(); }, { passive: true });
still.addEventListener('change', scrolled);
// a link reached by keyboard brings its beat on stage
for (const element of beats) element.addEventListener('focusin', () => { if (!element.classList.contains('is-on')) element.scrollIntoView(); });

// the frame floats a little against the pointer
if (matchMedia('(hover: hover) and (pointer: fine)').matches) {
  addEventListener('pointermove', (event) => {
    if (still.matches) return;
    root.style.setProperty('--mx', (event.clientX / innerWidth - 0.5).toFixed(3));
    root.style.setProperty('--my', (event.clientY / innerHeight - 0.5).toFixed(3));
  }, { passive: true });
}

// decode every capture before its cut reaches it, so the first pass through the run does not hitch
for (const shot of document.querySelectorAll('.scene__shot')) shot.decode?.().catch(() => {});

render();
