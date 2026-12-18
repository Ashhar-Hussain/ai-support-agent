import type { Metadata, Viewport } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'AI support agent with tools (Next.js)',
  description:
    'A customer-support agent that looks up orders, starts returns, books appointments and opens tickets, with every tool call shown live. Next.js, React and TypeScript.',
};

export const viewport: Viewport = { themeColor: '#05100d', width: 'device-width', initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="bg" aria-hidden="true" />
        {children}
      </body>
    </html>
  );
}
