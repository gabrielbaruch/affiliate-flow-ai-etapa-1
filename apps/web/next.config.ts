import type { NextConfig } from "next";

const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const development = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // Pastas do Windows montadas no Docker não emitem eventos de alteração.
  watchOptions: development ? { pollIntervalMs: 1000 } : undefined,
  // Mesmo limite do envio de mídia na API; o padrão do Next.js corta o arquivo em 10 MB.
  experimental: { proxyClientMaxBodySize: "51mb" },
  // Neste computador o Next.js repassa /api. Na VPS e na ponte quem faz isso é o Nginx.
  async rewrites() {
    if (!development && process.env.PROXY_API !== "true") return [];
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/((?!api/).*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default nextConfig;
