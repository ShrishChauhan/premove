import type { Metadata } from "next";
import "./globals.css";
import { Geist } from "next/font/google";
import { cn } from "@/lib/utils";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });

/** Page title and description for every route. */
export const metadata: Metadata = {
  title: "Premove",
  description: "Daily chess training built from your Lichess games.",
};

/** Root layout: sets the language and font for every page. */
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={cn("font-sans", geist.variable)}>
      <body>{children}</body>
    </html>
  );
}
