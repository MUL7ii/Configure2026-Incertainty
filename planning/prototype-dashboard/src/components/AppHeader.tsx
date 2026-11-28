'use client';
import { ContentSwitcher, Header, HeaderName, Switch } from '@carbon/react';
import { fmtClock } from '@/lib/dispatch';

interface Props {
  clock: number;
  mode: 'suggest' | 'auto';
  onMode: (m: 'suggest' | 'auto') => void;
}

export default function AppHeader({ clock, mode, onMode }: Props) {
  return (
    <Header aria-label="Certain Last Mile">
      <HeaderName href="/prototype" prefix="Certain">
        Last Mile
      </HeaderName>
      <div className="hdr-meta">
        <span>Hub: T. Nagar, Chennai</span>
        <label
          className="hdr-mode"
          title="Suggest: you approve every Reassignment Suggestion. Auto: the system accepts them for you."
        >
          Dispatch mode
          <ContentSwitcher
            size="sm"
            selectedIndex={mode === 'auto' ? 1 : 0}
            onChange={(e) => onMode(e.name as 'suggest' | 'auto')}
          >
            <Switch name="suggest" text="Suggest" />
            <Switch name="auto" text="Auto" />
          </ContentSwitcher>
        </label>
        <strong title="Current time at the Hub">{fmtClock(clock)}</strong>
      </div>
    </Header>
  );
}
