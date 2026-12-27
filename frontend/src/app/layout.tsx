import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { Activity, LayoutDashboard, FileText, ShoppingCart, FileSpreadsheet } from "lucide-react";
import Link from "next/link";
import SplashScreen from "@/components/SplashScreen";
import ClientAuthProvider from "@/components/ClientAuthProvider";
import LogoutButton from "@/components/LogoutButton";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "PharmaSOUSSI",
  description: "Système Intelligent de Gestion Officinale",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fr">
      <body className={inter.className}>
        <SplashScreen />
        <ClientAuthProvider>
        <div className="flex min-h-screen bg-background text-foreground">
          {/* Sidebar */}
          <div className="hidden border-r border-border bg-muted/30 lg:block lg:w-64">
            <div className="flex h-full max-h-screen flex-col gap-2">
              <div className="flex h-[60px] items-center border-b border-border px-6">
                <Link href="/" className="flex items-center gap-2 font-semibold">
                  <Activity className="h-6 w-6 text-blue-600" />
                  <span className="text-xl font-bold tracking-tight">Pharma<span className="text-blue-600">SOUSSI</span></span>
                </Link>
              </div>
              <div className="flex-1 overflow-auto py-2">
                <nav className="grid items-start px-4 text-xl font-semibold">
                  <Link
                    href="/"
                    className="flex items-center gap-4 rounded-lg px-4 py-4 text-muted-foreground transition-all hover:text-foreground hover:bg-muted"
                  >
                    <LayoutDashboard className="h-6 w-6" />
                    Tableau de Bord
                  </Link>
                  <Link
                    href="/pos"
                    className="flex items-center gap-4 rounded-lg px-4 py-4 text-muted-foreground transition-all hover:text-foreground hover:bg-muted mt-3"
                  >
                    <ShoppingCart className="h-6 w-6" />
                    Point de Vente
                  </Link>
                  <Link
                    href="/ordonnance"
                    className="flex items-center gap-4 rounded-lg px-4 py-4 text-muted-foreground transition-all hover:text-foreground hover:bg-muted mt-3"
                  >
                    <FileText className="h-6 w-6" />
                    Scan Ordonnance <span className="text-[10px] bg-amber-500/20 text-amber-500 px-1.5 py-0.5 rounded ml-auto border border-amber-500/30">BÊTA</span>
                  </Link>
                  <Link
                    href="/bl"
                    className="flex items-center gap-4 rounded-lg px-4 py-4 text-muted-foreground transition-all hover:text-foreground hover:bg-muted mt-3"
                  >
                    <FileSpreadsheet className="h-6 w-6" />
                    Bons de Livraison
                  </Link>
                  
                  <LogoutButton />
                </nav>
              </div>
            </div>
          </div>
          {/* Main Content */}
          <div className="flex flex-col flex-1 w-full overflow-hidden">
            <main className="flex-1 overflow-y-auto">
              {children}
            </main>
          </div>
        </div>
        </ClientAuthProvider>
      </body>
    </html>
  );
}
