import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  referrer: "no-referrer",
  title: "Ronda | Estancos y Resto-bares",
  description: "Panel de administración en tiempo real para tu Estanco o Resto-bar. Monitorea ventas, inventario y cierres desde cualquier dispositivo.",
  icons: { icon: `${process.env.NEXT_PUBLIC_BASE_PATH ?? "/invent"}/logo.png` },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es" >
      <body>{children}</body>
    </html>
  );
}
