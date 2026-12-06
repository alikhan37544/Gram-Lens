import type { ReactNode } from "react";
import { AuthGate } from "@/components/AuthGate";
import { BottomNav } from "@/components/BottomNav";
import { OfflineBanner } from "@/components/OfflineBanner";
import { WellbeingGate } from "@/components/WellbeingGate";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGate>
      <div className="appShell">
        <OfflineBanner />
        <main id="main" className="appMain">
          <WellbeingGate>{children}</WellbeingGate>
        </main>
        <BottomNav />
      </div>
    </AuthGate>
  );
}
