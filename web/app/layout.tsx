import "@fontsource-variable/manrope";
import type {Metadata, Viewport} from "next";
import type {ReactNode} from "react";

import {PilotVitals} from "@/components/PilotVitals";
import {AppShell} from "@/components/AppShell";
import "./globals.css";

export const viewport: Viewport = {viewportFit: "cover"};

export const metadata: Metadata = {
  title: {default: "JobRadar VN", template: "%s | JobRadar VN"},
  description: "Dữ liệu thị trường việc làm công nghệ Việt Nam",
};

export default function RootLayout({children}: Readonly<{children: ReactNode}>) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{__html: `try {
        const theme = localStorage.getItem("jobradar.theme");
        if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme;
      } catch {}`}} /></head>
      <body>
        <AppShell>{children}</AppShell>
        {process.env.REPORTS_SUPABASE_URL && <PilotVitals/>}
      </body>
    </html>
  );
}
