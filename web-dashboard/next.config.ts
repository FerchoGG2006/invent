import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  basePath: "/invent",
  images: { unoptimized: true },
};
export default config;
