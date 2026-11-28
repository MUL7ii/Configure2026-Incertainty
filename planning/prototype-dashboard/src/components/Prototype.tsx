'use client';
import { Theme } from '@carbon/react';
import { useDispatch } from '@/lib/dispatch';
import AppHeader from './AppHeader';
import VariantSwitcher from './VariantSwitcher';
import VariantA from './VariantA';
import VariantB from './VariantB';
import VariantC from './VariantC';

export default function Prototype({ variant }: { variant: string }) {
  const store = useDispatch();
  return (
    <Theme theme="g100" className="proto-theme">
      <AppHeader clock={store.state.clock} mode={store.state.mode} onMode={store.setMode} />
      <main className="proto-main">
        {variant === 'B' ? <VariantB store={store} /> : variant === 'C' ? <VariantC store={store} /> : <VariantA store={store} />}
      </main>
      <VariantSwitcher current={variant} />
    </Theme>
  );
}
