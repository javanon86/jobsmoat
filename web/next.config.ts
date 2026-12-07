import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  experimental: {
    // resumes up to 4 MB are uploaded through a server action
    serverActions: { bodySizeLimit: "5mb" },
  },
};

export default nextConfig;
