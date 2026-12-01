import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hawk-Dove DEX Arena | Base Sepolia Research DApp",
  description:
    "Mô phỏng không gian 3x3 chiến tranh giá Hawk-Dove trên thị trường DEX (dữ liệu DefiLlama Real USD, mUSDC 6 decimals) trên Base Sepolia",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
