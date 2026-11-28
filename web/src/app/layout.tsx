import type { Metadata, Viewport } from 'next';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.scss';

export const metadata: Metadata = {
  title: 'Certain Last Mile',
  description: 'Dispatcher control room for the T. Nagar Hub',
};

export const viewport: Viewport = { colorScheme: 'dark', themeColor: '#161616' };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="cds--g100">
      <body>{children}</body>
    </html>
  );
}
