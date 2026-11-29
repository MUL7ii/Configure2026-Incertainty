export function markerClassName(current: string, ours: string): string {
  const kept = current.split(/\s+/).filter((c) => c && c !== 'mk' && !c.startsWith('mk-'));
  return [...kept, ours].join(' ');
}
