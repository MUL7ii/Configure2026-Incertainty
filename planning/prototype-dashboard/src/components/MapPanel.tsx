'use client';
import dynamic from 'next/dynamic';

const MapPanel = dynamic(() => import('./MapView'), {
  ssr: false,
  loading: () => <div className="map-loading">Loading map...</div>,
});

export default MapPanel;
