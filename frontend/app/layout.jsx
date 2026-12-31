import "./globals.css";

export const metadata = {
  title: "PrabhavAI Editorial Dashboard",
  description: "Autonomous YouTube editorial team",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <div className="layout">
          <nav className="sidebar">
            <div className="brand">🎬 PrabhavAI</div>
            <a href="/">Dashboard</a>
            <a href="/chat">Copilot</a>
          </nav>
          <main className="main">{children}</main>
        </div>
      </body>
    </html>
  );
}
