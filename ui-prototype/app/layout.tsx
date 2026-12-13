import type { Metadata, Viewport } from "next";
import { Geist } from "next/font/google";
import "./globals.css";
import { SessionProvider } from "./components/SessionProvider";
import { ConfirmProvider } from "./components/ConfirmProvider";
import { t } from "../lib/i18n";

/* Self-hosted at build time by next/font: browsers make no third-party requests. */
const geist = Geist({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-ui",
});

export const metadata: Metadata = {
  title: "The Discretion — Compare adoption records",
  description:
    "Compare Korean and English adoption records and see where each difference appears on the page.",
};

export const viewport: Viewport = {
  themeColor: "#F6F5F1",
  colorScheme: "light",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={geist.variable}>
      <body>
        <a className="skip-link" href="#main">
          {t.skipToContent}
        </a>
        <SessionProvider>
          <ConfirmProvider>{children}</ConfirmProvider>
        </SessionProvider>
      </body>
    </html>
  );
}
