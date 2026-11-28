import type { Metadata } from 'next';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.scss';

export const metadata: Metadata = {
  title: 'Certain Last Mile',
  description: 'Dispatcher control room for the T. Nagar Hub',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
