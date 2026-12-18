import type { NextConfig } from 'next';

// A static export: the agent runs in the browser, so the site needs no server.
const config: NextConfig = {
  output: 'export',
  images: { unoptimized: true },
  reactStrictMode: true,
  poweredByHeader: false,
};

export default config;
