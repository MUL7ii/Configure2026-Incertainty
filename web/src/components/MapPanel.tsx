'use client';

import dynamic from 'next/dynamic';
import { IconButton } from '@carbon/react';
import { Close } from '@carbon/icons-react';
import type { Snapshot } from '@/lib/contract';
import { formatSlack, vehicleLabel } from '@/lib/format';
import { riderRows } from '@/lib/selectors';
import LoadBars from './LoadBars';
import VehicleIcon from './VehicleIcon';
import type { WhyTarget } from './WhyPanel';

const MapView = dynamic(() => import('./MapView'), {
  ssr: false,
  loading: () => <div className="map__loading">Loading map</div>,
});

interface Props {
  snapshot: Snapshot;
  selectedRiderId: string | null;
  onSelectRider: (id: string | null) => void;
  onWhy: (target: WhyTarget) => void;
}

function learnedNote(snapshot: Snapshot): string | null {
  const entries = Object.entries(snapshot.learned_speeds)
    .map(([roadClass, byHour]) => {
      const hours = Object.keys(byHour);
      const latest = hours.length ? byHour[hours[hours.length - 1]] : null;
      return latest === null ? null : `${roadClass} roads ${Math.round(latest)} km/h`;
    })
    .filter(Boolean);
  return entries.length ? `Speeds learned from live GPS right now: ${entries.join(', ')}.` : null;
}

export default function MapPanel({ snapshot, selectedRiderId, onSelectRider, onWhy }: Props) {
  const selected = selectedRiderId ? riderRows(snapshot).find((r) => r.rider.rider_id === selectedRiderId) : undefined;
  const note = learnedNote(snapshot);

  return (
    <div className="map">
      <MapView
        snapshot={snapshot}
        selectedRiderId={selectedRiderId}
        onSelectRider={onSelectRider}
        onSelectOrder={(id) => onWhy({ kind: 'order', id })}
      />

      <ul className="map__legend" aria-label="Map key">
        <li>
          <i className="swatch swatch--ok" /> On time
        </li>
        <li>
          <i className="swatch swatch--tight" /> Tight
        </li>
        <li>
          <i className="swatch swatch--late" /> Late
        </li>
        <li>
          <i className="swatch swatch--idle" /> Idle
        </li>
      </ul>

      {note && <p className="map__note">{note}</p>}

      {selected && (
        <aside className="map__detail" aria-label={`Rider ${selected.rider.rider_id}`}>
          <div className="map__detail-head">
            <VehicleIcon vehicle={selected.rider.vehicle} size={20} />
            <div>
              <h3 className="map__detail-title">Rider {selected.rider.rider_id}</h3>
              <p className="map__detail-sub">
                {vehicleLabel(selected.rider.vehicle)}
                {selected.status === 'stuck' ? ', stuck' : selected.status === 'idle' ? ', idle' : selected.status === 'returning' ? ', returning to the hub' : `, ${Math.round(selected.rider.speed_kmh)} km/h`}
              </p>
            </div>
            <IconButton label="Close rider details" kind="ghost" size="sm" onClick={() => onSelectRider(null)}>
              <Close />
            </IconButton>
          </div>
          <LoadBars rider={selected.rider} />
          {selected.orders.length === 0 ? (
            <p className="map__detail-sub">No open orders.</p>
          ) : (
            <ul className="map__orders">
              {selected.orders.map((o) => (
                <li key={o.order_id}>
                  <button type="button" className="cds--link why-link" onClick={() => onWhy({ kind: 'order', id: o.order_id })}>
                    {o.order_id} to {o.locality}
                  </button>
                  <span className="why__muted"> {formatSlack(o.slack_s)}</span>
                </li>
              ))}
            </ul>
          )}
        </aside>
      )}
    </div>
  );
}
