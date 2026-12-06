"use client";

import { useEffect, useState } from "react";
import { WifiOffIcon } from "./Icons";

export function OfflineBanner() {
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  if (!offline) return null;

  return (
    <div style={{ padding: "12px 18px 0" }} role="status">
      <div className="notice noticeWarning">
        <WifiOffIcon size={18} />
        <span>
          You&apos;re offline — analysis needs a connection. Saved meals will load when
          you reconnect.
        </span>
      </div>
    </div>
  );
}
