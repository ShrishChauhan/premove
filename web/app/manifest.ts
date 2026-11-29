import type { MetadataRoute } from "next";

/**
 * The web app manifest at `/manifest.webmanifest`.
 *
 * iOS sends web push only to an app installed on the home screen, and installing needs this.
 *
 * @returns The manifest.
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Premove",
    short_name: "Premove",
    description: "Daily chess training built from your Lichess games.",
    start_url: "/",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#171717",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
