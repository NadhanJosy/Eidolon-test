import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import "./globals.css";

const newsreader = localFont({
  src: "./fonts/newsreader-variable.woff2",
  display: "swap",
  variable: "--font-newsreader",
  weight: "200 800"
});

const manrope = localFont({
  src: [
    {
      path: "./fonts/manrope-regular.woff2",
      weight: "400",
      style: "normal"
    },
    {
      path: "./fonts/manrope-medium.woff2",
      weight: "500",
      style: "normal"
    },
    {
      path: "./fonts/manrope-semibold.woff2",
      weight: "600",
      style: "normal"
    }
  ],
  display: "swap",
  variable: "--font-manrope"
});

export const metadata: Metadata = {
  applicationName: "Eidolon",
  title: "Eidolon",
  description: "A private, text-only companion built around continuity.",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [{ url: "/eidolon-mark.svg", type: "image/svg+xml" }]
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "Eidolon"
  },
  formatDetection: {
    address: false,
    date: false,
    email: false,
    telephone: false,
    url: false
  },
  referrer: "no-referrer",
  robots: {
    index: false,
    follow: false,
    noarchive: true,
    noimageindex: true,
    nocache: true,
    nosnippet: true,
    googleBot: {
      index: false,
      follow: false,
      noarchive: true,
      noimageindex: true,
      nosnippet: true
    }
  }
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  colorScheme: "dark",
  themeColor: "#100e0c"
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${newsreader.variable} ${manrope.variable}`}>{children}</body>
    </html>
  );
}
