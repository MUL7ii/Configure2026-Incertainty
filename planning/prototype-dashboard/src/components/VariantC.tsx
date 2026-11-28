'use client';
import { useState } from 'react';
import { ActionableNotification, Button, Modal, Tag } from '@carbon/react';
import {
  SCENARIOS,
  fmtClock,
  fmtMS,
  lateSec,
  mins,
  riderStatus,
  riskOf,
  suggestionText,
  type Order,
  type Store,
} from '@/lib/dispatch';
import MapPanel from './MapPanel';
import { RiderInfo } from './RiderBits';

const SPAN = 2400;
const TICKS = [0, 5, 10, 15, 20, 25, 30, 35, 40];
const pct = (sec: number) => `${(Math.min(Math.max(sec, 0), SPAN) / SPAN) * 100}%`;

function explain(o: Order) {
  const l = lateSec(o);
  const verdict =
    o.promiseSec < 0
      ? 'The Promise has already passed.'
      : l > 0
        ? `Predicted ${mins(l)} min after the Promise.`
        : `Predicted ${mins(l)} min before the Promise.`;
  return `${o.id} to ${o.area} (${o.weightKg} kg, ${o.volumeL} L). Arrives in ${fmtMS(o.etaSec)}. Promise ends in ${fmtMS(o.promiseSec)}. ${verdict}`;
}

export default function VariantC({ store }: { store: Store }) {
  const { state, kpis, scenario, accept, dismiss } = store;
  const [mapOpen, setMapOpen] = useState(false);
  const stack = state.suggestions.slice(0, 4);
  return (
    <div className="vc">
      <div className="vc-toolbar">
        <span className="kpi-label">Scenario</span>
        {SCENARIOS.map((s) => (
          <Button key={s.key} size="sm" kind={s.key === 'reset' ? 'ghost' : 'tertiary'} onClick={() => scenario(s.key)}>
            {s.label}
          </Button>
        ))}
        <span className="vc-kpi" title="On-time: finished Orders that met the Promise. At-Risk: open Orders predicted to be late.">
          On-time {kpis.onTimePct}% | At-Risk <strong className={kpis.atRisk ? 'bad' : ''}>{kpis.atRisk}</strong> |{' '}
          {kpis.stuck} stuck | {kpis.idle} idle
        </span>
        <Button size="sm" onClick={() => setMapOpen(true)}>
          Show map
        </Button>
      </div>

      <div className="vc-legend">
        <span><i className="sw ok" /> On time</span>
        <span><i className="sw tight" /> Tight (under 3 min to spare)</span>
        <span><i className="sw late" /> Late (after Promise)</span>
        <span><i className="sw flag" /> Promise deadline</span>
        <span><i className="sw now" /> Now</span>
        <span className="muted">Each bar is one Order on its Rider&apos;s route. Hover for details.</span>
      </div>

      <div className="vc-body">
        <div className="vc-lanes">
          <div className="vc-row vc-axis">
            <div className="vc-label">Rider</div>
            <div className="vc-track">
              {TICKS.map((t) => (
                <span key={t} className="vc-tick" style={{ left: pct(t * 60) }} title={`${t} minutes from now`}>
                  <b>{t === 0 ? 'Now' : `+${t} min`}</b>
                  <em>{fmtClock(state.clock + t * 60).slice(0, 5)}</em>
                </span>
              ))}
            </div>
          </div>
          {state.riders.map((r) => {
            const status = riderStatus(state, r);
            const mine = state.orders.filter((o) => o.riderId === r.id).sort((a, b) => a.etaSec - b.etaSec);
            let prev = 0;
            return (
              <div key={r.id} className={`vc-row${r.stuck ? ' stuck' : ''}`}>
                <div className="vc-label">
                  <RiderInfo state={state} rider={r} />
                  <Tag size="sm" type={status === 'stuck' ? 'red' : status === 'idle' ? 'gray' : 'green'}>
                    {status === 'stuck' ? `Stuck: ${r.reason ?? 'blocked'}` : status === 'idle' ? 'Idle' : 'Active'}
                  </Tag>
                </div>
                <div className="vc-track vc-grid">
                  {mine.length === 0 && <span className="vc-empty">No Orders. Free to take work.</span>}
                  {mine.map((o) => {
                    const end = Math.min(o.etaSec, SPAN);
                    const start = Math.max(prev, end - 240);
                    prev = Math.max(end, start + 60);
                    const risk = riskOf(o);
                    return (
                      <div key={o.id}>
                        <div
                          className={`vc-block ${risk}`}
                          style={{ left: pct(start), width: `${((prev - start) / SPAN) * 100}%` }}
                          title={explain(o)}
                        >
                          {o.id}
                        </div>
                        <div className={`vc-promise ${risk}`} style={{ left: pct(o.promiseSec) }} title={`Promise deadline for ${o.id}: in ${fmtMS(o.promiseSec)}`} />
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>

        <aside className="vc-stack">
          <h4>Reassignment Suggestions ({state.suggestions.length})</h4>
          {stack.length === 0 && <p className="muted">No suggestions right now.</p>}
          {stack.map((g) => (
            <ActionableNotification
              key={g.id}
              kind="warning"
              lowContrast
              title={g.kind === 'split' ? 'Overloaded Rider' : 'At-Risk Order'}
              subtitle={suggestionText(g)}
              actionButtonLabel="Accept"
              onActionButtonClick={() => accept(g.id)}
              onClose={() => {
                dismiss(g.id);
                return false;
              }}
            />
          ))}
          {state.suggestions.length > stack.length && (
            <p className="muted">+{state.suggestions.length - stack.length} more</p>
          )}
        </aside>
      </div>

      <Modal passiveModal open={mapOpen} onRequestClose={() => setMapOpen(false)} modalHeading="Rider map" size="lg">
        {mapOpen && (
          <div className="vc-map">
            <MapPanel riders={state.riders} orders={state.orders} />
          </div>
        )}
      </Modal>
    </div>
  );
}
