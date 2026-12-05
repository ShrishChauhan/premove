import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Manrope, Outfit } from "next/font/google";
import { cn } from "@/lib/utils";

// next/font downloads these at build time and serves them from this site.
const outfit = Outfit({ subsets: ["latin"], weight: "700", variable: "--font-display" });
const manrope = Manrope({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-sans" });

/** Page title and description for every route. */
export const metadata: Metadata = {
  title: "Premove",
  description: "Daily chess training built from your Lichess games.",
};

/** The app is dark only. The browser bar matches the page colour. */
export const viewport: Viewport = {
  colorScheme: "dark",
  themeColor: "#08070C",
};

/** Root layout: sets the language and fonts for every page. */
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={cn("font-sans", outfit.variable, manrope.variable)}>
      <body>{children}</body>
    </html>
  );
}
