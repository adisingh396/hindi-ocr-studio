import { Big_Shoulders_Display, Geist_Mono, Space_Grotesk } from "next/font/google";

import "./globals.css";

const big = Big_Shoulders_Display({ subsets: ["latin"], weight: "900", variable: "--font-big" });
const body = Space_Grotesk({ subsets: ["latin"], variable: "--font-body" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata = {
  title: "hindi ocr studio",
  description: "ocr + correct hindi documents",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={`${big.variable} ${body.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
