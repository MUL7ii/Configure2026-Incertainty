'use client';
import { Button, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, Tag } from '@carbon/react';
import { SCENARIOS, VEHICLE_INFO, fmtMS, isAtRisk, lateSec, mins, suggestionText, type Store } from '@/lib/dispatch';
import MapPanel from './MapPanel';
import { RiderInfo, RiskTag } from './RiderBits';

export default function VariantB({ store }: { store: Store }) {
  const { state, kpis, scenario, accept, dismiss } = store;
  const rows = state.orders.slice().sort((a, b) => lateSec(b) - lateSec(a));
  const stuck = new Set(state.riders.filter((r) => r.stuck).map((r) => r.id));
  return (
    <div className="vb">
      <div className="vb-kpis">
        <span>
          On-time Promise <strong>{kpis.onTimePct}%</strong>
        </span>
        <span>
          At-Risk Orders <strong className={kpis.atRisk ? 'bad' : ''}>{kpis.atRisk}</strong>
        </span>
        <span>
          Open Orders <strong>{kpis.open}</strong>
        </span>
        <Tag type="green" size="sm">{kpis.active} active</Tag>
        <Tag type="gray" size="sm">{kpis.idle} idle</Tag>
        <Tag type="red" size="sm">{kpis.stuck} stuck</Tag>
      </div>

      <div className="vb-body">
        <div className="vb-table">
          <Table size="sm" aria-label="Orders by risk">
            <TableHead>
              <TableRow>
                <TableHeader>Order</TableHeader>
                <TableHeader>Drop</TableHeader>
                <TableHeader>Rider</TableHeader>
                <TableHeader>Size</TableHeader>
                <TableHeader>Promise in</TableHeader>
                <TableHeader>Predicted</TableHeader>
                <TableHeader>Status</TableHeader>
                <TableHeader>Reassignment Suggestion</TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((o) => {
                const late = lateSec(o);
                const g = state.suggestions.find((x) => x.orderId === o.id);
                return (
                  <TableRow key={o.id} className={isAtRisk(o) ? 'row-risk' : ''}>
                    <TableCell>
                      <strong>{o.id}</strong>
                    </TableCell>
                    <TableCell>{o.area}</TableCell>
                    <TableCell title={VEHICLE_INFO[state.riders.find((r) => r.id === o.riderId)!.vehicle].name}>
                      {VEHICLE_INFO[state.riders.find((r) => r.id === o.riderId)!.vehicle].icon} {o.riderId}
                    </TableCell>
                    <TableCell title="Weight and space this Order takes in the Rider's bag.">
                      {o.weightKg} kg / {o.volumeL} L
                    </TableCell>
                    <TableCell title="Time left before the 30-minute Promise is broken." className={o.promiseSec < 300 ? 'bad mono' : 'mono'}>{fmtMS(o.promiseSec)}</TableCell>
                    <TableCell title="Predicted arrival compared with the Promise." className={late > 0 ? 'bad' : late > -180 ? 'amber' : 'good'}>
                      {late > 0 ? `${mins(late)} min late` : `${mins(late)} min spare`}
                    </TableCell>
                    <TableCell>
                      <div className="tags">
                        <RiskTag o={o} />
                        {o.bulk && <Tag type="blue" size="sm" title="Bulk item (water can, rice bag). Only fits a cargo three-wheeler.">Bulk</Tag>}
                        {stuck.has(o.riderId) && <Tag type="warm-gray" size="sm">Rider stuck</Tag>}
                        {o.waitSec > 0 && <Tag type="purple" size="sm">Not home</Tag>}
                      </div>
                    </TableCell>
                    <TableCell>
                      {g && (
                        <div className="inline-sugg">
                          <span>{suggestionText(g)}</span>
                          <Button size="sm" onClick={() => accept(g.id)}>Accept</Button>
                          <Button size="sm" kind="ghost" onClick={() => dismiss(g.id)}>Dismiss</Button>
                        </div>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>

        <aside className="vb-side">
          <div className="vb-scen">
            <h4>Scenario</h4>
            {SCENARIOS.map((s) => (
              <Button
                key={s.key}
                size="sm"
                kind={s.key === 'reset' ? 'ghost' : 'tertiary'}
                onClick={() => scenario(s.key)}
              >
                {s.label}
              </Button>
            ))}
            <h4>Latest alert</h4>
            <p className="muted">{state.alerts[0]?.text}</p>
          </div>
          <div className="vb-riders">
            <h4>Rider load</h4>
            <div className="rlist">
              {state.riders.map((r) => (
                <RiderInfo key={r.id} state={state} rider={r} />
              ))}
            </div>
          </div>
          <div className="vb-inset">
            <MapPanel riders={state.riders} orders={state.orders} />
          </div>
        </aside>
      </div>
    </div>
  );
}
