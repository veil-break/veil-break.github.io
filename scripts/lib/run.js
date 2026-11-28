// run.js — the landing's scroll model, pure. A beat is one viewport of scroll; progress is measured in beats.

/** How near a beat the scroll must stop to count as resting on it: a stray pixel is not a step. */
export const SLACK = 0.02;

/** How far the run has come: 0 at the first beat, `count - 1` at the last, clamped (a rubber-band scroll overshoots). */
export function runProgress(scrollTop, beatSize, count) {
  if (!(beatSize > 0) || count < 2) return 0;
  return Math.min(Math.max(scrollTop / beatSize, 0), count - 1);
}

/** The beat on stage: the nearest one, so the lines change as the cut passes the middle of the frame. */
export function beatAt(progress) {
  return Math.round(progress);
}

/** Whether beat `index` can show anything at `progress`: its cut is under way, or it is not yet covered by the next. */
export function nearBeat(index, progress) {
  return Math.abs(index - progress) < 1;
}

/**
 * Where a scroll that stopped at `progress` comes to rest: the next beat the way it was heading (`heading` > 0 is down
 * the page), so one wheel notch or one arrow key finishes the cut it started; the nearest beat when it has no heading.
 */
export function restingBeat(progress, heading, count) {
  const beat = heading > 0 ? Math.ceil(progress - SLACK) : heading < 0 ? Math.floor(progress + SLACK) : Math.round(progress);
  return Math.min(Math.max(beat, 0), count - 1);
}
