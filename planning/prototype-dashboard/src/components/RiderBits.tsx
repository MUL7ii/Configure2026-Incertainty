'use client';
import { Tag } from '@carbon/react';
import { VEHICLE_INFO, loadOf, riskOf, lateSec, mins, type Order, type Rider, type State } from '@/lib/dispatch';

function Bar({ used, cap, unit, what }: { used: number; cap: number; unit: string; what: string }) {
  const p = (used / cap) * 100;
  const cls = p > 100 ? 'over' : p > 80 ? 'near' : 'fine';
  const u = Math.round(used * 10) / 10;
  return (
    <div className="lbar-row" title={`${what}: carrying ${u} ${unit} of the ${cap} ${unit} this vehicle can take (${Math.round(p)}% full).`}>
      <div className="lbar">
        <i className={cls} style={{ width: `${Math.min(p, 100)}%` }} />
      </div>
      <span className={cls}>
        {u}/{cap} {unit}
      </span>
    </div>
  );
}

export function RiderInfo({ state, rider }: { state: State; rider: Rider }) {
  const v = VEHICLE_INFO[rider.vehicle];
  const ld = loadOf(state, rider);
  return (
    <div className="rinfo">
      <div className="rinfo-top">
        <span title={v.name}>{v.icon}</span>
        <strong>{rider.id}</strong>
        {ld.over && (
          <Tag type="red" size="sm" title="This Rider is carrying more than the vehicle can hold. Split an Order to another Rider.">
            Overloaded
          </Tag>
        )}
        {rider.battery !== undefined && (
          <Tag
            type={rider.battery < 20 ? 'red' : rider.battery < 40 ? 'warm-gray' : 'gray'}
            size="sm"
            title="Battery charge left in this EV scooter. Below 20% it may not finish its Drops."
          >
            {Math.round(rider.battery)}%
          </Tag>
        )}
      </div>
      <Bar used={ld.kg} cap={rider.capKg} unit="kg" what="Weight" />
      <Bar used={ld.l} cap={rider.capL} unit="L" what="Space" />
    </div>
  );
}

const RISK_TEXT = { late: 'At-Risk', tight: 'Tight', ok: 'On time' } as const;
export function RiskTag({ o }: { o: Order }) {
  const r = riskOf(o);
  const l = lateSec(o);
  const tip =
    o.promiseSec < 0
      ? 'The 30-minute Promise has already passed.'
      : r === 'late'
        ? `Predicted to arrive ${mins(l)} min after the Promise.`
        : r === 'tight'
          ? `Will arrive with only ${mins(l)} min to spare.`
          : `Will arrive ${mins(l)} min before the Promise.`;
  return (
    <Tag size="sm" type={r === 'late' ? 'red' : r === 'ok' ? 'green' : 'gray'} className={r === 'tight' ? 'tag-amber' : ''} title={tip}>
      {o.promiseSec < 0 ? 'Missed' : RISK_TEXT[r]}
    </Tag>
  );
}
