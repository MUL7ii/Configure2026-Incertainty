import type { NextConfig } from 'next';
import path from 'node:path';

const basePath = process.env.NEXT_PUBLIC_BASE_PATH?.trim() || undefined;
const staticExport = process.env.STATIC_EXPORT === '1';

const nextConfig: NextConfig = {
  reactStrictMode: true,
  basePath,
  ...(staticExport ? { output: 'export' as const, images: { unoptimized: true } } : {}),
  agentRules: false,
  devIndicators: false,
  sassOptions: {
    loadPaths: [path.join(process.cwd(), 'node_modules')],
    quietDeps: true,
    silenceDeprecations: ['import', 'global-builtin', 'legacy-js-api'],
  },
};

export default nextConfig;
