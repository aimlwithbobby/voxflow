import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VoxFlow | Voice Support",
  description: "Real-time voice support, built around you."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
