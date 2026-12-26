import type { NextConfig } from "next";

const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Pastas do Windows montadas no Docker não emitem eventos de alteração.
  watchOptions: process.env.NODE_ENV === "development" ? { pollIntervalMs: 1000 } : undefined,
  // Mesmo limite do envio de mídia na API; o padrão do Next.js corta o arquivo em 10 MB.
  experimental: { proxyClientMaxBodySize: "51mb" },
  // O navegador fala só com o Next.js; o cookie de sessão fica na mesma origem.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/((?!api/).*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default nextConfig;
