'use client';

import { Button, ComposedModal, ModalBody, ModalHeader } from '@carbon/react';
import { Checkmark, Subtract } from '@carbon/icons-react';
import type { Order, Rider, Snapshot, Suggestion } from '@/lib/contract';
import { alternativesNote, causeLabel, constraintLabel, formatClock, formatMinutes, formatSlack, vehicleLabel } from '@/lib/format';
import { orderRisk, suggestionBenefit, suggestionSummary } from '@/lib/selectors';
import { RiskIcon, riskLabel } from './RiskIcon';

export type WhyTarget =
  | { kind: 'order'; id: string }
  | { kind: 'suggestion'; id: string }
  | { kind: 'rider'; id: string };

interface Props {
  target: WhyTarget | null;
  snapshot: Snapshot | null;
  onClose: () => void;
  onWhy: (target: WhyTarget) => void;
  onAccept: (id: string) => void;
  onDismiss: (id: string) => void;
}

const ALL_CONSTRAINTS = ['capacity', 'vehicle_type', 'promise'] as const;

function Gone({ what }: { what: string }) {
  return (
    <p className="why__note">
      {what} is no longer on the board. It may have been delivered or reassigned since you opened this.
    </p>
  );
}

function MinuteBars({ items, prefix = '+' }: { items: { label: string; seconds: number }[]; prefix?: string }) {
  const max = Math.max(...items.map((i) => i.seconds), 1);
  return (
    <ol className="causes">
      {items.map((c, i) => (
        <li key={c.label} className="causes__row">
          <span className="causes__label">{c.label}</span>
          <span className="causes__bar" aria-hidden="true">
            <span className={`causes__fill${i === 0 ? ' causes__fill--top' : ''}`} style={{ width: `${(c.seconds / max) * 100}%` }} />
          </span>
          <span className="causes__value">
            {prefix}
            {formatMinutes(c.seconds)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function OrderWhy({ order, snapshot, onWhy }: { order: Order; snapshot: Snapshot; onWhy: Props['onWhy'] }) {
  const risk = orderRisk(order);
  const causes = [...order.causes].sort((a, b) => b.seconds - a.seconds);
  const related = snapshot.suggestions.filter((s) => s.moves.some((m) => m.order_id === order.order_id));
  const closed = order.status === 'delivered' || order.status === 'failed';

  return (
    <>
      <div className="why__verdict">
        <RiskIcon risk={risk} size={20} />
        <div>
          <p className="why__verdict-title">{closed ? (order.status === 'delivered' ? 'Delivered' : 'Delivery failed') : riskLabel(risk)}</p>
          <p className="why__verdict-sub">{formatSlack(order.slack_s)}</p>
        </div>
      </div>

      <dl className="facts">
        <div>
          <dt>Predicted arrival</dt>
          <dd>{order.eta_ts ? formatClock(order.eta_ts, false) : 'Not yet known'}</dd>
        </div>
        <div>
          <dt>Promise</dt>
          <dd>{formatClock(order.promise_ts, false)}</dd>
        </div>
        <div>
          <dt>Rider</dt>
          <dd>{order.rider_id ?? 'Not assigned'}</dd>
        </div>
        <div>
          <dt>Parcel</dt>
          <dd>
            {order.weight_kg} kg, {order.volume_l} L{order.bulk ? ', bulk order' : ''}
          </dd>
        </div>
      </dl>

      <h3 className="why__h">What is slowing it down</h3>
      {causes.length === 0 ? (
        <p className="why__note">Nothing is delaying this order. It is moving at normal speed.</p>
      ) : (
        <>
          <MinuteBars items={causes.map((c) => ({ label: causeLabel(c.cause), seconds: c.seconds }))} />
          <p className="why__note">Minutes are how much later the order arrives because of each cause.</p>
        </>
      )}

      {related.length > 0 && (
        <>
          <h3 className="why__h">Suggested fix</h3>
          <ul className="why__list">
            {related.map((s) => (
              <li key={s.suggestion_id}>
                <button type="button" className="cds--link why-link" onClick={() => onWhy({ kind: 'suggestion', id: s.suggestion_id })}>
                  {suggestionSummary(s)}: {suggestionBenefit(s).toLowerCase()}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function SuggestionWhy({
  suggestion,
  onAccept,
  onDismiss,
}: {
  suggestion: Suggestion;
  onAccept: Props['onAccept'];
  onDismiss: Props['onDismiss'];
}) {
  const { explain } = suggestion;
  const before = Math.max(explain.late_before_s, explain.late_after_s, 1);
  return (
    <>
      <p className="why__lead">{suggestionSummary(suggestion)}</p>
      {suggestion.reason && <p className="why__note">{suggestion.reason}</p>}

      {suggestion.saves_s >= 60 ? (
        <>
          <h3 className="why__h">Time saved per order</h3>
          <MinuteBars items={suggestion.moves.map((m) => ({ label: `Order ${m.order_id}, ${m.from} to ${m.to}`, seconds: m.saves_s }))} prefix="" />
          <p className="why__total">
            Total saved <strong>{formatMinutes(suggestion.saves_s)}</strong>
          </p>
        </>
      ) : (
        <p className="why__note">{suggestionBenefit(suggestion)}.{suggestion.explain.late_after_s === 0 ? ' Every promise stays safe.' : ''}</p>
      )}

      <h3 className="why__h">Lateness before and after</h3>
      <ul className="before-after">
        <li>
          <span className="before-after__label">Before</span>
          <span className="causes__bar" aria-hidden="true">
            <span className="causes__fill causes__fill--late" style={{ width: `${(explain.late_before_s / before) * 100}%` }} />
          </span>
          <span className="causes__value">{explain.late_before_s > 0 ? formatMinutes(explain.late_before_s) : 'On time'}</span>
        </li>
        <li>
          <span className="before-after__label">After</span>
          <span className="causes__bar" aria-hidden="true">
            <span className="causes__fill causes__fill--late" style={{ width: `${(explain.late_after_s / before) * 100}%` }} />
          </span>
          <span className="causes__value">{explain.late_after_s > 0 ? formatMinutes(explain.late_after_s) : 'On time'}</span>
        </li>
      </ul>

      <h3 className="why__h">Checked before suggesting</h3>
      <ul className="checks">
        {ALL_CONSTRAINTS.map((c) => {
          const ok = explain.constraints_ok.includes(c);
          return (
            <li key={c} className={ok ? 'checks__item' : 'checks__item checks__item--open'}>
              {ok ? <Checkmark size={16} aria-label="Satisfied" /> : <Subtract size={16} aria-label="Not fully satisfied" />}
              <span>{constraintLabel(c)}</span>
            </li>
          );
        })}
      </ul>

      <h3 className="why__h">Alternatives considered</h3>
      <p className="why__note">
        {alternativesNote(explain.alternatives, suggestion.moves.length)}
      </p>

      <div className="why__actions">
        <Button kind="primary" size="md" onClick={() => onAccept(suggestion.suggestion_id)}>
          Accept
        </Button>
        <Button kind="ghost" size="md" onClick={() => onDismiss(suggestion.suggestion_id)}>
          Dismiss
        </Button>
      </div>
    </>
  );
}

function RiderWhy({ rider, snapshot, onWhy }: { rider: Rider; snapshot: Snapshot; onWhy: Props['onWhy'] }) {
  const orders = snapshot.orders.filter((o) => o.rider_id === rider.rider_id && o.status !== 'delivered' && o.status !== 'failed');
  const related = snapshot.suggestions.filter((s) => s.moves.some((m) => m.from === rider.rider_id));
  const overKg = Math.max(0, rider.load_kg - rider.cap_kg);
  const overL = Math.max(0, rider.load_l - rider.cap_l);
  return (
    <>
      <dl className="facts">
        <div>
          <dt>Vehicle</dt>
          <dd>{vehicleLabel(rider.vehicle)}</dd>
        </div>
        <div>
          <dt>Weight</dt>
          <dd>
            {rider.load_kg} of {rider.cap_kg} kg
          </dd>
        </div>
        <div>
          <dt>Volume</dt>
          <dd>
            {rider.load_l} of {rider.cap_l} L
          </dd>
        </div>
        {rider.stuck && rider.stuck_since && (
          <div>
            <dt>Stopped since</dt>
            <dd>{formatClock(rider.stuck_since, false)}</dd>
          </div>
        )}
      </dl>

      {rider.stuck && <p className="why__lead">Rider {rider.rider_id} has stopped moving, so their orders are waiting.</p>}
      {rider.overloaded && (
        <p className="why__lead">
          Rider {rider.rider_id} carries{' '}
          {[overKg > 0 && `${Math.round(overKg * 10) / 10} kg`, overL > 0 && `${overL} L`].filter(Boolean).join(' and ')} more than the vehicle can hold.
        </p>
      )}

      <h3 className="why__h">Orders on board</h3>
      {orders.length === 0 ? (
        <p className="why__note">No open orders.</p>
      ) : (
        <ul className="why__list">
          {orders.map((o) => (
            <li key={o.order_id}>
              <button type="button" className="cds--link why-link" onClick={() => onWhy({ kind: 'order', id: o.order_id })}>
                Order {o.order_id} to {o.locality}
              </button>
              <span className="why__muted">
                {' '}
                {o.weight_kg} kg, {o.volume_l} L, {formatSlack(o.slack_s)}
              </span>
            </li>
          ))}
        </ul>
      )}

      {related.length > 0 && (
        <>
          <h3 className="why__h">Suggested fix</h3>
          <ul className="why__list">
            {related.map((s) => (
              <li key={s.suggestion_id}>
                <button type="button" className="cds--link why-link" onClick={() => onWhy({ kind: 'suggestion', id: s.suggestion_id })}>
                  {suggestionSummary(s)}: {suggestionBenefit(s).toLowerCase()}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function titleFor(target: WhyTarget, snapshot: Snapshot | null): string {
  if (target.kind === 'order') {
    const o = snapshot?.orders.find((x) => x.order_id === target.id);
    if (!o) return `Order ${target.id}`;
    return orderRisk(o) === 'late' ? `Why order ${o.order_id} is at risk` : `Order ${o.order_id} to ${o.locality}`;
  }
  if (target.kind === 'suggestion') return 'Why this move';
  const r = snapshot?.riders.find((x) => x.rider_id === target.id);
  if (r?.stuck) return `Why ${target.id} is stuck`;
  if (r?.overloaded) return `Why ${target.id} is overloaded`;
  return `Rider ${target.id}`;
}

export default function WhyPanel({ target, snapshot, onClose, onWhy, onAccept, onDismiss }: Props) {
  const open = target !== null && snapshot !== null;
  let body: React.ReactNode = null;

  if (target && snapshot) {
    if (target.kind === 'order') {
      const order = snapshot.orders.find((o) => o.order_id === target.id);
      body = order ? <OrderWhy order={order} snapshot={snapshot} onWhy={onWhy} /> : <Gone what={`Order ${target.id}`} />;
    } else if (target.kind === 'suggestion') {
      const s = snapshot.suggestions.find((x) => x.suggestion_id === target.id);
      body = s ? (
        <SuggestionWhy
          suggestion={s}
          onAccept={(id) => {
            onAccept(id);
            onClose();
          }}
          onDismiss={(id) => {
            onDismiss(id);
            onClose();
          }}
        />
      ) : (
        <Gone what="This suggestion" />
      );
    } else {
      const r = snapshot.riders.find((x) => x.rider_id === target.id);
      body = r ? <RiderWhy rider={r} snapshot={snapshot} onWhy={onWhy} /> : <Gone what={`Rider ${target.id}`} />;
    }
  }

  return (
    <ComposedModal open={open} onClose={onClose} size="sm" className="why" aria-label="Explanation" preventCloseOnClickOutside={false}>
      <ModalHeader title={target ? titleFor(target, snapshot) : ''} closeModal={onClose} />
      <ModalBody className="why__body">{body}</ModalBody>
    </ComposedModal>
  );
}
