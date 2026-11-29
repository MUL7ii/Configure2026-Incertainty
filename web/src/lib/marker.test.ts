import { describe, expect, it } from 'vitest';
import { markerClassName } from './marker';

describe('markerClassName', () => {
  it('keeps the map library classes that position the marker', () => {
    expect(markerClassName('mk maplibregl-marker maplibregl-marker-anchor-center', 'mk mk-rider mk-rider--ok')).toBe(
      'maplibregl-marker maplibregl-marker-anchor-center mk mk-rider mk-rider--ok',
    );
  });
  it('replaces our previous state classes', () => {
    expect(markerClassName('maplibregl-marker mk mk-rider mk-rider--late mk-rider--stuck', 'mk mk-rider mk-rider--ok')).toBe(
      'maplibregl-marker mk mk-rider mk-rider--ok',
    );
  });
});
