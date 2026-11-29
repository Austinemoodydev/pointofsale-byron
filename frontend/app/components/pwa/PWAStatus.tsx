import { RefreshCw, WifiOff } from "lucide-react";

import { usePWA } from "../../context/PWAContext";

export function PWAStatus() {
    const { applyUpdate, isOnline, updateAvailable } = usePWA();

    return (
        <>
            {!isOnline && (
                <div className="pwa-offline-banner" role="status">
                    <WifiOff size={15} aria-hidden="true" />
                    You’re offline. Live business data is temporarily unavailable.
                </div>
            )}

            {updateAvailable && (
                <div className="pwa-update-card" role="status">
                    <div>
                        <strong>DukaOS update ready</strong>
                        <span>Refresh to use the latest version.</span>
                    </div>
                    <button type="button" onClick={applyUpdate}>
                        <RefreshCw size={15} aria-hidden="true" />
                        Update
                    </button>
                </div>
            )}
        </>
    );
}
