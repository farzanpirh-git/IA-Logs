import type { NextConfig } from "next";

const config: NextConfig = {
  devIndicators: false,
  output: "standalone",
  async rewrites() {
    const origin = process.env.API_ORIGIN;
    return origin
      ? [{ source: "/api/v1/:path*", destination: origin + "/api/v1/:path*" }]
      : [];
  },
};
export default config;
