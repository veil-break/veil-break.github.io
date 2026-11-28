import { expect, test } from 'bun:test';
import { beatAt, nearBeat, restingBeat, runProgress } from '../scripts/lib/run.js';

test('progress is measured in beats and clamped to the run', () => {
  expect(runProgress(0, 900, 6)).toBe(0);
  expect(runProgress(1350, 900, 6)).toBe(1.5);
  expect(runProgress(-120, 900, 6)).toBe(0);
  expect(runProgress(99999, 900, 6)).toBe(5);
});

test('a run that cannot be measured stays at its first beat', () => {
  expect(runProgress(500, 0, 6)).toBe(0);
  expect(runProgress(500, Number.NaN, 6)).toBe(0);
  expect(runProgress(500, 900, 1)).toBe(0);
});

test('the beat on stage is the nearest one', () => {
  expect(beatAt(0.49)).toBe(0);
  expect(beatAt(0.5)).toBe(1);
  expect(beatAt(4.6)).toBe(5);
});

test('a beat is near while its cut can show: from 0.8 of a beat before it until the next covers it', () => {
  // styles/pages/landing.css starts a scene's cut at i - 0.8 and ends it at i - 0.2
  for (const progress of [1.21, 1.5, 2, 2.79]) expect(nearBeat(2, progress)).toBe(true);
  for (const progress of [0, 1, 3, 5]) expect(nearBeat(2, progress)).toBe(false);
  expect(nearBeat(0, 0)).toBe(true);
});

test('a scroll that stops comes to rest on the next beat the way it was heading', () => {
  // one wheel notch (100 of 900 px) or one arrow key (40 px) down finishes the cut; the same up goes back
  expect(restingBeat(100 / 900, 1, 6)).toBe(1);
  expect(restingBeat(40 / 900, 1, 6)).toBe(1);
  expect(restingBeat(2.6, -1, 6)).toBe(2);
  expect(restingBeat(3.4, 1, 6)).toBe(4);
});

test('a stray pixel is not a step, no heading means the nearest beat, and the run has ends', () => {
  expect(restingBeat(2.01, 1, 6)).toBe(2);
  expect(restingBeat(1.99, -1, 6)).toBe(2);
  expect(restingBeat(2.4, 0, 6)).toBe(2);
  expect(restingBeat(2.6, 0, 6)).toBe(3);
  expect(restingBeat(4.9, 1, 6)).toBe(5);
  expect(restingBeat(5, 1, 6)).toBe(5);
  expect(restingBeat(0.1, -1, 6)).toBe(0);
});
