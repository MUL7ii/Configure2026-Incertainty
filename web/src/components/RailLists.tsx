'use client';

import { WarningFilled, InformationFilled } from '@carbon/icons-react';
import type { Alert, Snapshot } from '@/lib/contract';
import { causeLabel, formatMinutes, formatSlack, relativeTime } from '@/lib/format';
import { alertsNewestFirst, atRiskOrders, topCause } from '@/lib/selectors';
import type { WhyTarget } from './WhyPanel';

export function AtRiskList({ snapshot, onWhy }: { snapshot: Snapshot; onWhy: (t: WhyTarget) => void }) {
  const orders = atRiskOrders(snapshot);
  if (orders.length === 0) {
    return (
      <div className="empty empty--rail">
        <p className="empty__title">No at-risk orders</p>
        <p className="empty__body">Every open order is predicted to arrive within its promise.</p>
      </div>
    );
  }
  return (
    <ul className="feed">
      {orders.map((o) => {
        const cause = topCause(o);
        return (
          <li key={o.order_id}>
            <button
              type="button"
              className="feed__item"
              onClick={() => onWhy({ kind: 'order', id: o.order_id })}
              aria-label={`Order ${o.order_id} to ${o.locality}, ${formatSlack(o.slack_s)}. Show why.`}
            >
              <WarningFilled size={16} className="risk-icon risk-icon--late feed__icon" aria-hidden="true" />
              <span className="feed__body">
                <span className="feed__title">
                  Order {o.order_id} to {o.locality}
                </span>
                <span className="feed__meta">
                  {formatSlack(o.slack_s)}
                  {o.rider_id ? ` · Rider ${o.rider_id}` : ' · No rider yet'}
                </span>
                {cause && (
                  <span className="feed__cause">
                    {causeLabel(cause.cause)}, +{formatMinutes(cause.seconds)}
                  </span>
                )}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function AlertRow({ alert, nowTs }: { alert: Alert; nowTs: string }) {
  const critical = alert.severity === 'critical';
  return (
    <li className="feed__row">
      {critical ? (
        <WarningFilled size={16} className="risk-icon risk-icon--late feed__icon" aria-label="Critical" />
      ) : (
        <InformationFilled size={16} className="feed__icon feed__icon--info" aria-label="Information" />
      )}
      <span className="feed__body">
        <span className="feed__title">{alert.message}</span>
        <span className="feed__meta">{relativeTime(alert.sim_ts, nowTs)}</span>
      </span>
    </li>
  );
}

export function AlertsList({ snapshot }: { snapshot: Snapshot }) {
  const alerts = alertsNewestFirst(snapshot.alerts);
  if (alerts.length === 0) {
    return (
      <div className="empty empty--rail">
        <p className="empty__title">No alerts</p>
        <p className="empty__body">Stuck riders, overloads and other problems will show up here.</p>
      </div>
    );
  }
  return (
    <ul className="feed">
      {alerts.map((a) => (
        <AlertRow key={a.alert_id} alert={a} nowTs={snapshot.sim_ts} />
      ))}
    </ul>
  );
}
