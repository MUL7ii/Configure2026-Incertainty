'use client';
import { useEffect, useRef } from 'react';
import * as maplibregl from 'maplibre-gl';
import { HUB, isAtRisk, type Order, type Rider } from '@/lib/dispatch';

interface Props {
  riders: Rider[];
  orders: Order[];
}

export default function MapView({ riders, orders }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const riderMarkers = useRef(new Map<string, maplibregl.Marker>());
  const orderMarkers = useRef(new Map<string, maplibregl.Marker>());

  useEffect(() => {
    const m = new maplibregl.Map({
      container: el.current!,
      center: [HUB.lon, HUB.lat],
      zoom: 13.2,
      attributionControl: { compact: true },
      style: {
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
        layers: [
          {
            id: 'osm',
            type: 'raster',
            source: 'osm',
            paint: { 'raster-brightness-max': 0.6, 'raster-saturation': -0.4 },
          },
        ],
      },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');
    const hub = document.createElement('div');
    hub.className = 'mk mk-hub';
    hub.textContent = 'HUB';
    new maplibregl.Marker({ element: hub }).setLngLat([HUB.lon, HUB.lat]).addTo(m);
    const ro = new ResizeObserver(() => m.resize());
    ro.observe(el.current!);
    map.current = m;
    const rm = riderMarkers.current;
    const om = orderMarkers.current;
    return () => {
      ro.disconnect();
      m.remove();
      map.current = null;
      rm.clear();
      om.clear();
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const busy = new Set(orders.map((o) => o.riderId));
    riders.forEach((r) => {
      let mk = riderMarkers.current.get(r.id);
      if (!mk) {
        const e = document.createElement('div');
        e.textContent = r.id;
        mk = new maplibregl.Marker({ element: e }).setLngLat([r.lon, r.lat]).addTo(m);
        riderMarkers.current.set(r.id, mk);
      }
      const status = r.stuck ? 'stuck' : busy.has(r.id) ? 'active' : 'idle';
      const e = mk.getElement();
      e.className = `mk mk-rider mk-${status}`;
      e.title = `${r.id} ${status}${r.reason ? ` (${r.reason})` : ''}`;
      mk.setLngLat([r.lon, r.lat]);
    });
    const ids = new Set(orders.map((o) => o.id));
    orderMarkers.current.forEach((mk, id) => {
      if (!ids.has(id)) {
        mk.remove();
        orderMarkers.current.delete(id);
      }
    });
    orders.forEach((o) => {
      let mk = orderMarkers.current.get(o.id);
      if (!mk) {
        mk = new maplibregl.Marker({ element: document.createElement('div') }).setLngLat([o.lon, o.lat]).addTo(m);
        orderMarkers.current.set(o.id, mk);
      }
      const e = mk.getElement();
      e.className = `mk mk-order${isAtRisk(o) ? ' risk' : ''}`;
      e.title = `${o.id} ${o.area} (${o.riderId})`;
    });
  }, [riders, orders]);

  return <div ref={el} className="map-root" />;
}

