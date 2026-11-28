import type { NextConfig } from 'next';
import path from 'path';

const nextConfig: NextConfig = {
  sassOptions: {
    loadPaths: [path.join(process.cwd(), 'node_modules/@carbon/styles'), path.join(process.cwd(), 'node_modules')],
  },
};

export default nextConfig;
