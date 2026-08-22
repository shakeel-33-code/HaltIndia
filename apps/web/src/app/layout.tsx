import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NomadGrid — Road travel operating system",
  description: "Park, stay, refill, repair, connect and explore with location-aware trust.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
