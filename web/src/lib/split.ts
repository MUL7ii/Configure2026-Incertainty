export const SPLIT_MIN = 0.35;
export const SPLIT_MAX = 0.75;
export const SPLIT_STEP = 0.03;

export function clampSplit(ratio: number): number {
  return Math.min(SPLIT_MAX, Math.max(SPLIT_MIN, ratio));
}

export function ratioFromPointer(clientX: number, left: number, width: number): number {
  return clampSplit((clientX - left) / width);
}

export function nudgeSplit(ratio: number, direction: 1 | -1): number {
  return clampSplit(ratio + direction * SPLIT_STEP);
}
