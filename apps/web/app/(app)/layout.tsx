import type { ReactNode } from "react";
import { AuthGate } from "@/components/AuthGate";
import { BottomNav } from "@/components/BottomNav";
import { OfflineBanner } from "@/components/OfflineBanner";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGate>
      <div className="appShell">
        <OfflineBanner />
        <main id="main" className="appMain">
          {children}
        </main>
        <BottomNav />
      </div>
    </AuthGate>
  );
}
