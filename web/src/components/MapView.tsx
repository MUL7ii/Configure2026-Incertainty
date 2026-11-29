'use client';

import { useEffect, useRef } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { Snapshot } from '@/lib/contract';
import { riskLabel } from './RiskIcon';
import { groupOrdersByRider, idleAtHub, orderRisk, riderRows } from '@/lib/selectors';
import { markerClassName } from '@/lib/marker';
import { withBasePath } from '@/lib/base-path';

interface Props {
  snapshot: Snapshot;
  selectedRiderId: string | null;
  onSelectRider: (id: string | null) => void;
  onSelectOrder: (id: string) => void;
}

maplibregl.setWorkerUrl(withBasePath('/maplibre/maplibre-gl-worker.mjs'));

const MAP_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      maxzoom: 19,
      attribution: '© OpenStreetMap contributors',
    },
  },
  layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
};

function markerElement(className: string): HTMLDivElement {
  const el = document.createElement('div');
  el.className = className;
  return el;
}

export default function MapView({ snapshot, selectedRiderId, onSelectRider, onSelectOrder }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const riderMarkers = useRef(new Map<string, maplibregl.Marker>());
  const dropMarkers = useRef(new Map<string, maplibregl.Marker>());
  const hubLabel = useRef<HTMLDivElement | null>(null);
  const handlers = useRef({ onSelectRider, onSelectOrder });

  useEffect(() => {
    handlers.current = { onSelectRider, onSelectOrder };
  });

  useEffect(() => {
    const el = container.current;
    if (!el) return;
    const m = new maplibregl.Map({
      container: el,
      style: MAP_STYLE,
      center: [snapshot.hub.lon, snapshot.hub.lat],
      zoom: 13.4,
      attributionControl: { compact: true },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');

    const hub = markerElement('mk mk-hub');
    hub.textContent = 'Hub';
    hub.setAttribute('role', 'img');
    hub.setAttribute('aria-label', `Hub ${snapshot.hub.name}`);
    hubLabel.current = hub;
    new maplibregl.Marker({ element: hub, anchor: 'bottom', offset: [0, -20] }).setLngLat([snapshot.hub.lon, snapshot.hub.lat]).addTo(m);

    const ro = new ResizeObserver(() => m.resize());
    ro.observe(el);
    m.on('click', () => handlers.current.onSelectRider(null));
    map.current = m;

    const riders = riderMarkers.current;
    const drops = dropMarkers.current;
    return () => {
      ro.disconnect();
      m.remove();
      map.current = null;
      riders.clear();
      drops.clear();
    };
    // The map is created once; later snapshots only move markers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;

    const rows = riderRows(snapshot);
    const parked = idleAtHub(rows);
    if (hubLabel.current) {
      hubLabel.current.textContent = parked.size ? `Hub · ${parked.size} idle` : 'Hub';
      hubLabel.current.setAttribute(
        'aria-label',
        `Hub ${snapshot.hub.name}${parked.size ? `, ${parked.size} idle riders waiting` : ''}`,
      );
    }
    const seenRiders = new Set<string>();
    for (const row of rows) {
      const id = row.rider.rider_id;
      if (parked.has(id) && selectedRiderId !== id) continue;
      seenRiders.add(id);
      let marker = riderMarkers.current.get(id);
      if (!marker) {
        const el = markerElement('');
        el.setAttribute('role', 'button');
        el.tabIndex = 0;
        const pick = (e: Event) => {
          e.stopPropagation();
          handlers.current.onSelectRider(id);
        };
        el.addEventListener('click', pick);
        el.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            pick(e);
          }
        });
        marker = new maplibregl.Marker({ element: el }).setLngLat([row.rider.lon, row.rider.lat]).addTo(m);
        riderMarkers.current.set(id, marker);
      }
      const el = marker.getElement();
      const risk = row.status === 'idle' || row.status === 'returning' ? 'idle' : row.risk === 'none' ? 'ok' : row.risk;
      el.className = markerClassName(
        el.className,
        `mk mk-rider mk-rider--${risk}${row.status === 'stuck' ? ' mk-rider--stuck' : ''}${selectedRiderId === id ? ' mk-rider--selected' : ''}`,
      );
      el.textContent = id;
      el.dataset.flag = row.status === 'stuck' || risk === 'late' || risk === 'tight' ? '!' : '';
      el.setAttribute(
        'aria-label',
        `Rider ${id}, ${row.status}${risk === 'late' ? ', has an at-risk order' : risk === 'tight' ? ', has a tight order' : ''}`,
      );
      marker.setLngLat([row.rider.lon, row.rider.lat]);
    }
    for (const [id, marker] of riderMarkers.current) {
      if (!seenRiders.has(id)) {
        marker.remove();
        riderMarkers.current.delete(id);
      }
    }

    const { byRider, unassigned } = groupOrdersByRider(snapshot);
    const open = [...[...byRider.values()].flat(), ...unassigned];
    const seenDrops = new Set<string>();
    for (const o of open) {
      seenDrops.add(o.order_id);
      let marker = dropMarkers.current.get(o.order_id);
      if (!marker) {
        const el = markerElement('');
        el.setAttribute('role', 'button');
        el.tabIndex = 0;
        const pick = (e: Event) => {
          e.stopPropagation();
          handlers.current.onSelectOrder(o.order_id);
        };
        el.addEventListener('click', pick);
        el.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            pick(e);
          }
        });
        marker = new maplibregl.Marker({ element: el }).setLngLat([o.drop.lon, o.drop.lat]).addTo(m);
        dropMarkers.current.set(o.order_id, marker);
      }
      const risk = orderRisk(o);
      const el = marker.getElement();
      el.className = markerClassName(el.className, `mk mk-drop mk-drop--${risk}`);
      el.setAttribute('aria-label', `Drop for order ${o.order_id} in ${o.locality}: ${riskLabel(risk)}`);
      el.title = `Order ${o.order_id}, ${o.locality}`;
    }
    for (const [id, marker] of dropMarkers.current) {
      if (!seenDrops.has(id)) {
        marker.remove();
        dropMarkers.current.delete(id);
      }
    }
  }, [snapshot, selectedRiderId]);

  return <div ref={container} className="map__canvas" role="application" aria-label="Map of riders and drops" />;
}
