import "./globals.css";

export const metadata = {
  title: "hindi ocr studio",
  description: "ocr + correct hindi documents",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
