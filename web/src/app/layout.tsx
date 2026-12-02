import type { Metadata } from "next";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/plus-jakarta-sans";
import "katex/dist/katex.min.css";
import { TooltipProvider } from "@/components/ui/tooltip";
import "./globals.css";

export const metadata: Metadata = {
  title: "GE³S AI",
  description: "GE³S Sustainability Intelligence Assistant",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="dark h-full antialiased" suppressHydrationWarning>
      <body className="min-h-full bg-background font-sans text-foreground selection:bg-primary/20">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
