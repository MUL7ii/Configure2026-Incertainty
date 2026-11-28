'use client';
import { useCallback, useEffect } from 'react';
import { useRouter } from 'next/navigation';

export const VARIANTS = [
  { key: 'A', label: 'Map-first' },
  { key: 'B', label: 'Triage queue' },
  { key: 'C', label: 'Rider lanes' },
] as const;

export default function VariantSwitcher({ current }: { current: string }) {
  const router = useRouter();
  const go = useCallback(
    (d: number) => {
      const i = VARIANTS.findIndex((v) => v.key === current);
      const next = VARIANTS[(i + d + VARIANTS.length) % VARIANTS.length];
      router.replace(`/prototype?variant=${next.key}`, { scroll: false });
    },
    [current, router],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
      if (e.key === 'ArrowLeft') go(-1);
      else if (e.key === 'ArrowRight') go(1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go]);

  if (process.env.NODE_ENV === 'production') return null;
  const v = VARIANTS.find((x) => x.key === current) ?? VARIANTS[0];
  return (
    <div className="switcher" role="group" aria-label="Prototype variant switcher">
      <button type="button" onClick={() => go(-1)} aria-label="Previous variant">
        &#8592;
      </button>
      <span>
        {v.key} ({v.label})
      </span>
      <button type="button" onClick={() => go(1)} aria-label="Next variant">
        &#8594;
      </button>
    </div>
  );
}
