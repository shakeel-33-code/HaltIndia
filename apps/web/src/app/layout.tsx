import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "@fontsource-variable/space-grotesk";
import "./globals.css";
import "./experience.css";

export const metadata: Metadata = {
  title: {
    default: "NomadGrid | The road ahead, made knowable",
    template: "%s | NomadGrid",
  },
  description:
    "Plan trusted road journeys with compatible parking, inclusive stays, verified services and live corridor intelligence.",
  applicationName: "NomadGrid",
  category: "travel",
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#072f28",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
