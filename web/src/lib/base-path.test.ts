import { describe, expect, it } from 'vitest';
import { withBasePath } from './base-path';

describe('withBasePath', () => {
  it('leaves paths alone when the site is served from the root', () => {
    expect(withBasePath('/maplibre/maplibre-gl-worker.mjs', '')).toBe('/maplibre/maplibre-gl-worker.mjs');
  });
  it('prefixes paths when the site lives under a sub-path', () => {
    expect(withBasePath('/maplibre/maplibre-gl-worker.mjs', '/Configure2026-Incertainty')).toBe(
      '/Configure2026-Incertainty/maplibre/maplibre-gl-worker.mjs',
    );
  });
  it('tolerates a trailing slash on the base path', () => {
    expect(withBasePath('/a.mjs', '/site/')).toBe('/site/a.mjs');
  });
});
