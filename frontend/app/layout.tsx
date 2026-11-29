// Root layout: shared HTML shell and global styles for every page.
import "./globals.css";

export const metadata = {
  title: "KaamSaathi",
  description: "Voice-first copilot for AC repair technicians",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
