'use client';

import { useId, useState } from 'react';
import { Button, DismissibleTag, Select, SelectItem } from '@carbon/react';
import { ChevronDown, ChevronUp } from '@carbon/icons-react';
import type { Command, Snapshot } from '@/lib/contract';
import { DEFAULT_PUNCTURE_RIDER, SCENARIOS, endScenarioCommand, punctureCandidate, scenarioCommand, scenarioLabel } from '@/lib/scenarios';

interface Props {
  snapshot: Snapshot | null;
  onCommand: (command: Command) => void;
}

export default function ScenarioBar({ snapshot, onCommand }: Props) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const panelId = useId();
  const active = snapshot?.scenarios_active ?? [];
  const riders = snapshot?.riders ?? [];
  const disabled = !snapshot;
  const rider = picked ?? punctureCandidate(snapshot);

  return (
    <section className="scenarios" aria-label="Scenarios">
      <div className="scenarios__bar">
        <button
          type="button"
          className="scenarios__toggle"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronUp size={16} aria-hidden="true" />}
          <span>Scenarios</span>
        </button>
        <div className="scenarios__active" aria-live="polite">
          {active.length === 0 ? (
            <span className="scenarios__none">{open ? 'Pick a disruption to see how the plan copes.' : 'None running'}</span>
          ) : (
            active.map((name) => (
              <DismissibleTag
                key={name}
                type="gray"
                size="md"
                text={scenarioLabel(name)}
                title="Stop this scenario"
                dismissTooltipLabel={`Stop ${scenarioLabel(name)}`}
                onClose={() => onCommand(endScenarioCommand(name))}
              />
            ))
          )}
        </div>
      </div>

      <div id={panelId} className="scenarios__panel" hidden={!open}>
        {SCENARIOS.map((s) =>
          s.name === 'puncture' ? (
            <div key={s.name} className="scenarios__puncture">
              <Button
                size="md"
                kind="tertiary"
                disabled={disabled}
                onClick={() => onCommand(scenarioCommand('puncture', rider))}
              >
                {s.label}
              </Button>
              <Select
                id={`${panelId}-rider`}
                size="md"
                inline
                hideLabel
                labelText="Rider who gets the puncture"
                value={rider}
                onChange={(e) => setPicked(e.target.value)}
                disabled={disabled}
              >
                {(riders.length ? riders.map((r) => r.rider_id) : [DEFAULT_PUNCTURE_RIDER]).map((id) => (
                  <SelectItem key={id} value={id} text={`Rider ${id}`} />
                ))}
              </Select>
            </div>
          ) : (
            <Button
              key={s.name}
              size="md"
              kind="tertiary"
              disabled={disabled}
              onClick={() => onCommand(scenarioCommand(s.name))}
            >
              {s.label}
            </Button>
          ),
        )}
      </div>
    </section>
  );
}
