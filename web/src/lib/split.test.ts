import { describe, expect, it } from 'vitest';
import { clampSplit, ratioFromPointer, nudgeSplit } from './split';

describe('split', () => {
  it('keeps both panes usable', () => {
    expect(clampSplit(0.1)).toBe(0.35);
    expect(clampSplit(0.95)).toBe(0.75);
    expect(clampSplit(0.5)).toBe(0.5);
  });
  it('turns a pointer position into a ratio of the container', () => {
    expect(ratioFromPointer(600, 200, 1000)).toBe(0.4);
    expect(ratioFromPointer(0, 200, 1000)).toBe(0.35);
  });
  it('nudges by keyboard in 3 percent steps', () => {
    expect(nudgeSplit(0.5, 1)).toBeCloseTo(0.53);
    expect(nudgeSplit(0.36, -1)).toBe(0.35);
  });
});
