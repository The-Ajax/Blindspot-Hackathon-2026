import type { Metadata } from "next";
import "./globals.css";
import { SessionProvider } from "./components/SessionProvider";
export const metadata: Metadata = {
  title: "The Discretion — Records, in perspective",
  description:
    "Compare Korean and English adoption records with source evidence.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body>
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
