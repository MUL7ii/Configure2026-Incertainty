'use client';

import { OperationalTag, Tag, Tooltip } from '@carbon/react';
import { WarningFilled, Time } from '@carbon/icons-react';
import type { Order, Snapshot } from '@/lib/contract';
import { formatClock, formatSlack } from '@/lib/format';
import { buildTicks, layoutLane, type LaneBar } from '@/lib/gantt';
import { groupOrdersByRider, riderRows, type RiderRow } from '@/lib/selectors';
import LoadBars from './LoadBars';
import VehicleIcon from './VehicleIcon';
import type { WhyTarget } from './WhyPanel';

interface Props {
  snapshot: Snapshot;
  onWhy: (target: WhyTarget) => void;
}

function BarTip({ order }: { order: Order }) {
  return (
    <span className="bartip">
      <strong>
        Order {order.order_id} to {order.locality}
      </strong>
      <span>
        Arrives {order.eta_ts ? formatClock(order.eta_ts, false) : 'unknown'}, promise {formatClock(order.promise_ts, false)}
      </span>
      <span>{formatSlack(order.slack_s)}</span>
      <span className="bartip__hint">Select for the reasons</span>
    </span>
  );
}

function Bar({ bar, onWhy }: { bar: LaneBar; onWhy: Props['onWhy'] }) {
  const { order } = bar;
  const showText = bar.widthPct >= 6;
  const spoken = `Order ${order.order_id} to ${order.locality}, ${formatSlack(order.slack_s)}`;
  return (
    <>
      <div className="lane__slot" style={{ left: `${bar.startPct}%`, width: `${bar.widthPct}%` }}>
        <Tooltip label={<BarTip order={order} />} align="top" enterDelayMs={120} leaveDelayMs={0}>
          <button
            type="button"
            className={`bar bar--${bar.risk}${bar.clipped ? ' bar--clipped' : ''}`}
            aria-label={spoken}
            onClick={() => onWhy({ kind: 'order', id: order.order_id })}
          >
            {bar.risk === 'late' && <WarningFilled size={14} aria-hidden="true" />}
            {bar.risk === 'tight' && <Time size={14} aria-hidden="true" />}
            {showText && <span className="bar__id">{order.order_id}</span>}
          </button>
        </Tooltip>
      </div>
      {!bar.promiseOutside && (
        <span
          className={`promise promise--${bar.risk}`}
          style={{ left: `${bar.promisePct}%` }}
          aria-hidden="true"
          title={`Promise for ${order.order_id}: ${formatClock(order.promise_ts, false)}`}
        />
      )}
    </>
  );
}

function Lane({ row, nowTs, onWhy }: { row: RiderRow; nowTs: string; onWhy: Props['onWhy'] }) {
  const { rider, status } = row;
  const { bars, beyond, pending } = layoutLane(row.orders, nowTs);
  const summary = `${rider.rider_id}, ${status}${rider.overloaded ? ', overloaded' : ''}, ${row.orders.length} open ${row.orders.length === 1 ? 'order' : 'orders'}`;

  return (
    <li className={`lane${status === 'stuck' ? ' lane--stuck' : ''}`} aria-label={summary}>
      <div className="lane__label">
        <div className="lane__who">
          <VehicleIcon vehicle={rider.vehicle} size={18} />
          <strong className="lane__id">{rider.rider_id}</strong>
          {status === 'stuck' && (
            <OperationalTag
              type="red"
              size="sm"
              text="Stuck"
              onClick={() => onWhy({ kind: 'rider', id: rider.rider_id })}
              title="Why is this rider stuck?"
            />
          )}
          {rider.overloaded && (
            <OperationalTag
              type="magenta"
              size="sm"
              text="Overloaded"
              onClick={() => onWhy({ kind: 'rider', id: rider.rider_id })}
              title="Why is this rider overloaded?"
            />
          )}
          {(status === 'idle' || status === 'returning') && (
            <Tag type="outline" size="sm">
              {status === 'idle' ? 'Idle' : 'Returning'}
            </Tag>
          )}
        </div>
        <LoadBars rider={rider} />
      </div>
      <div className="lane__track">
        {bars.length === 0 && (
          <span className="lane__empty">{status === 'idle'
              ? 'Waiting at the hub for the next order'
              : status === 'returning'
                ? 'Riding back to the hub'
                : 'No arrival estimate yet'}</span>
        )}
        {bars.map((bar) => (
          <Bar key={bar.orderId} bar={bar} onWhy={onWhy} />
        ))}
        {beyond > 0 && (
          <span className="lane__beyond" title={`${beyond} more orders arrive after the next 40 minutes`}>
            +{beyond} later
          </span>
        )}
        {pending > 0 && bars.length > 0 && (
          <span className="lane__beyond" title="Orders still waiting for an arrival estimate">
            +{pending} not yet estimated
          </span>
        )}
      </div>
    </li>
  );
}

export default function RiderLanes({ snapshot, onWhy }: Props) {
  const rows = riderRows(snapshot);
  const ticks = buildTicks(snapshot.sim_ts);
  const waiting = groupOrdersByRider(snapshot).unassigned.length;

  if (rows.length === 0) {
    return (
      <div className="empty">
        <p className="empty__title">No riders on shift</p>
        <p className="empty__body">Riders appear here as soon as they register with the hub.</p>
      </div>
    );
  }

  return (
    <div className="lanes">
      <div className="lanes__legend" aria-label="How to read the lanes">
        <span className="legend__item">
          <i className="swatch swatch--ok" /> On time
        </span>
        <span className="legend__item">
          <i className="swatch swatch--tight" /> Tight, under 3 min to spare
        </span>
        <span className="legend__item">
          <i className="swatch swatch--late" /> Late
        </span>
        <span className="legend__item">
          <i className="swatch swatch--promise" /> Promise
        </span>
        {waiting > 0 && (
          <span className="legend__waiting">
            {waiting} {waiting === 1 ? 'order is' : 'orders are'} waiting for a rider
          </span>
        )}
      </div>

      <div className="lanes__scroll">
        <div className="lanes__axis" role="presentation">
          <div className="lanes__corner">Rider</div>
          <div className="lanes__ticks">
            {ticks.map((t) => (
              <span
                key={t.offsetMin}
                className={`tick${t.major ? ' tick--major' : ''}${t.offsetMin === 0 ? ' tick--now' : ''}`}
                style={{ left: `${t.leftPct}%` }}
              >
                <span className="tick__label">{t.offsetMin === 0 ? 'Now' : t.major && t.offsetMin < 40 ? t.label : `+${t.offsetMin}`}</span>
                {t.major && <span className="tick__clock">{t.clock}</span>}
              </span>
            ))}
          </div>
        </div>
        <ul className="lanes__list">
          {rows.map((row) => (
            <Lane key={row.rider.rider_id} row={row} nowTs={snapshot.sim_ts} onWhy={onWhy} />
          ))}
        </ul>
      </div>
    </div>
  );
}
