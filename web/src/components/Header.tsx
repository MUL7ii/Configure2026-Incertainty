'use client';

import { ContentSwitcher, Switch, Tag } from '@carbon/react';
import { Time } from '@carbon/icons-react';
import type { Command, Snapshot } from '@/lib/contract';
import type { ConnectionStatus } from '@/lib/use-dispatch';
import { formatClock } from '@/lib/format';

const MODES = ['suggest', 'auto'] as const;
const SPEEDS = [1, 5, 10] as const;

const STATUS_COPY: Record<ConnectionStatus, { label: string; tone: 'ok' | 'wait' | 'bad' | 'demo' }> = {
  live: { label: 'Live', tone: 'ok' },
  demo: { label: 'Demo data', tone: 'demo' },
  connecting: { label: 'Connecting', tone: 'wait' },
  reconnecting: { label: 'Reconnecting', tone: 'bad' },
};

interface Props {
  snapshot: Snapshot | null;
  status: ConnectionStatus;
  onCommand: (command: Command) => void;
}

export default function Header({ snapshot, status, onCommand }: Props) {
  const modeIndex = snapshot ? MODES.indexOf(snapshot.mode) : 0;
  const speedIndex = snapshot ? Math.max(0, SPEEDS.indexOf(snapshot.sim_speed as (typeof SPEEDS)[number])) : 0;
  const state = STATUS_COPY[status];

  return (
    <header className="topbar">
      <div className="topbar__brand">
        <span className="topbar__name">Certain Last Mile</span>
        <span className="topbar__hub">Hub {snapshot?.hub.name ?? 'T. Nagar'}</span>
      </div>

      <div className="topbar__controls">
        <div className="topbar__control" role="group" aria-label="Dispatch mode">
          <span className="topbar__label">Dispatch mode</span>
          <ContentSwitcher
            size="sm"
            selectedIndex={modeIndex}
            onChange={({ index }) => {
              const mode = MODES[Number(index)];
              if (mode && mode !== snapshot?.mode) onCommand({ type: 'command.dispatch_mode', data: { mode } });
            }}
          >
            <Switch name="suggest" text="Suggest" />
            <Switch name="auto" text="Auto" />
          </ContentSwitcher>
        </div>

        <div className="topbar__control" role="group" aria-label="Simulation speed">
          <span className="topbar__label">Speed</span>
          <ContentSwitcher
            size="sm"
            selectedIndex={speedIndex}
            onChange={({ index }) => {
              const factor = SPEEDS[Number(index)];
              if (factor && factor !== snapshot?.sim_speed) onCommand({ type: 'command.sim_speed', data: { factor } });
            }}
          >
            {SPEEDS.map((s) => (
              <Switch key={s} name={String(s)} text={`${s}x`} />
            ))}
          </ContentSwitcher>
        </div>

        <div className="topbar__clock" aria-label="Simulated time">
          <Time size={16} aria-hidden="true" />
          <time dateTime={snapshot?.sim_ts}>{snapshot ? formatClock(snapshot.sim_ts) : '--:--:--'}</time>
        </div>

        <div className="topbar__status" role="status">
          <span className={`dot dot--${state.tone}`} aria-hidden="true" />
          {status === 'demo' ? (
            <Tag type="gray" size="sm" title="No dispatch service is configured, so this board runs on simulated data.">
              Demo data
            </Tag>
          ) : (
            <span>{state.label}</span>
          )}
        </div>
      </div>
    </header>
  );
}
