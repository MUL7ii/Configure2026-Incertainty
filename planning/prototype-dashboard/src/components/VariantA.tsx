'use client';
import { Button, InlineNotification, ProgressBar, Tag, Tile } from '@carbon/react';
import { SCENARIOS, fmtClock, loadOf, suggestionText, type Store } from '@/lib/dispatch';
import MapPanel from './MapPanel';
import { RiderInfo } from './RiderBits';

export default function VariantA({ store }: { store: Store }) {
  const { state, kpis, scenario, accept, dismiss } = store;
  return (
    <div className="va">
      <section className="va-kpis">
        <Tile title="Share of finished Orders that arrived within their 30-minute Promise.">
          <ProgressBar
            label="On-time Promise rate"
            value={kpis.onTimePct}
            max={100}
            helperText={`${kpis.onTimePct}% of ${state.delivered} Orders`}
            status={kpis.onTimePct < 90 ? 'error' : 'active'}
          />
        </Tile>
        <Tile title="Open Orders predicted to arrive after their Promise.">
          <div className="kpi-label">At-Risk Orders</div>
          <div className={`kpi-big${kpis.atRisk ? ' bad' : ''}`}>{kpis.atRisk}</div>
          <div className="kpi-sub">of {kpis.open} open Orders</div>
        </Tile>
        <Tile title="Active: carrying Orders. Idle: free to take work. Stuck: cannot move right now.">
          <div className="kpi-label">Riders</div>
          <div className="kpi-tags">
            <Tag type="green">{kpis.active} active</Tag>
            <Tag type="gray">{kpis.idle} idle</Tag>
            <Tag type="red">{kpis.stuck} stuck</Tag>
            <Tag type="red" title="Riders carrying more than their vehicle can hold.">
              {state.riders.filter((r) => loadOf(state, r).over).length} overloaded
            </Tag>
          </div>
        </Tile>
      </section>

      <section className="va-main">
        <div className="va-map">
          <MapPanel riders={state.riders} orders={state.orders} />
        </div>
        <aside className="va-rail">
          <h4>Reassignment Suggestions ({state.suggestions.length})</h4>
          {state.suggestions.length === 0 && <p className="muted">No suggestions. All At-Risk Orders covered.</p>}
          {state.suggestions.map((g) => (
            <Tile key={g.id} className="sugg">
              <p>{suggestionText(g)}</p>
              <div className="row">
                <Button size="sm" onClick={() => accept(g.id)}>
                  Accept
                </Button>
                <Button size="sm" kind="ghost" onClick={() => dismiss(g.id)}>
                  Dismiss
                </Button>
              </div>
            </Tile>
          ))}
          <h4>Rider load (weight and space used)</h4>
          <div className="rlist">
            {state.riders.map((r) => (
              <RiderInfo key={r.id} state={state} rider={r} />
            ))}
          </div>
          <h4>Alert feed</h4>
          {state.alerts.slice(0, 12).map((a) => (
            <InlineNotification
              key={a.id}
              kind={a.level}
              lowContrast
              hideCloseButton
              title={fmtClock(a.at)}
              subtitle={a.text}
            />
          ))}
        </aside>
      </section>

      <section className="va-scen">
        <span className="kpi-label">Scenario</span>
        {SCENARIOS.map((s) => (
          <Button key={s.key} size="sm" kind={s.key === 'reset' ? 'ghost' : 'tertiary'} onClick={() => scenario(s.key)}>
            {s.label}
          </Button>
        ))}
      </section>
    </div>
  );
}
