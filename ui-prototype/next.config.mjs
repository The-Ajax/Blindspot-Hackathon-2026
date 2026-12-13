/** @type {import('next').NextConfig} */
const nextConfig = {
  // Build output lives under node_modules so the main app's `tsc` and
  // `eslint .` (which scan the whole repository) never pick it up.
  distDir: "node_modules/.prototype-next",
};
export default nextConfig;
