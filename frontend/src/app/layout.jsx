import { Big_Shoulders, Geist_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";

const shoulders = Big_Shoulders({
  weight: "900",
  subsets: ["latin"],
  variable: "--font-shoulders",
  display: "swap",
});

const grotesk = Space_Grotesk({
  weight: ["400", "500"],
  subsets: ["latin"],
  variable: "--font-grotesk",
  display: "swap",
});

const geist = Geist_Mono({
  weight: ["400", "500"],
  subsets: ["latin"],
  variable: "--font-geist",
  display: "swap",
});

export const metadata = {
  title: "Hindi OCR Studio",
  description:
    "Real-time Hindi + English PDF OCR: PaddleOCR, SymSpell fixer and mT5 post-correction.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className={`${shoulders.variable} ${grotesk.variable} ${geist.variable}`}>
        {children}
      </body>
    </html>
  );
}
