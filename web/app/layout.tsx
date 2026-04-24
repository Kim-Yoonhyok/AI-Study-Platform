import "./globals.css";
import Link from "next/link";
import type { ReactNode } from "react";

export const metadata = {
  title: "Study Platform",
  description: "AI study assistant with citations",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <nav className="border-b bg-white px-6 py-3 flex gap-6">
          <Link href="/" className="font-semibold">Study Platform</Link>
          <Link href="/library">Library</Link>
          <Link href="/upload">Upload</Link>
          <Link href="/chat">Chat</Link>
        </nav>
        <main className="p-6 max-w-5xl mx-auto">{children}</main>
      </body>
    </html>
  );
}
