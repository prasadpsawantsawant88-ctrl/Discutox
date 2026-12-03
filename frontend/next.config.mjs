/** Static export: FastAPI serves the built files, so end users do not need Node.js at runtime. */
const nextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: false,
  reactStrictMode: true,
  // Development: run the backend on :8765 and open http://127.0.0.1:8765 after `npm run build`,
  // or use `npm run dev` with NEXT_PUBLIC_API_BASE unset and a proxy of your choice.
};
export default nextConfig;
