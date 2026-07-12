import "./globals.css";

export const metadata = {
  title: "Dépôt de documents",
  description: "Espace de dépôt et de reporting documentaire",
};

export default function RootLayout({ children }) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
