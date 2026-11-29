import { useState } from "react";
import { Download, MoreVertical, Share, X } from "lucide-react";

import { usePWA } from "../../context/PWAContext";

type PWAInstallButtonProps = {
    compact?: boolean;
    className?: string;
};

export function PWAInstallButton({
    compact = false,
    className = "",
}: PWAInstallButtonProps) {
    const { canInstall, install, isInstalled } = usePWA();
    const [showGuide, setShowGuide] = useState(false);

    if (isInstalled) return null;

    async function handleInstall() {
        if (canInstall) {
            await install();
            return;
        }

        setShowGuide(true);
    }

    const isAppleMobile =
        typeof navigator !== "undefined" &&
        /iPad|iPhone|iPod/.test(navigator.userAgent);

    return (
        <>
            <button
                type="button"
                onClick={() => void handleInstall()}
                className={`pwa-install-button ${compact ? "compact" : ""} ${className}`}
                aria-label="Install DukaOS"
            >
                <Download size={16} aria-hidden="true" />
                {!compact && <span>Install app</span>}
            </button>

            {showGuide && (
                <div
                    className="pwa-install-overlay"
                    role="presentation"
                    onMouseDown={(event) => {
                        if (event.target === event.currentTarget) setShowGuide(false);
                    }}
                >
                    <section
                        className="pwa-install-guide"
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="pwa-install-title"
                    >
                        <button
                            type="button"
                            className="pwa-install-close"
                            onClick={() => setShowGuide(false)}
                            aria-label="Close installation instructions"
                        >
                            <X size={18} aria-hidden="true" />
                        </button>

                        <div className="pwa-install-icon">
                            <Download size={22} aria-hidden="true" />
                        </div>
                        <h2 id="pwa-install-title">Install DukaOS</h2>
                        <p>
                            Add DukaOS to your home screen for quicker access and an
                            app-like experience.
                        </p>

                        {isAppleMobile ? (
                            <ol>
                                <li><Share size={17} /> Tap the Share button in Safari.</li>
                                <li><Download size={17} /> Choose “Add to Home Screen”.</li>
                                <li>Tap “Add” to finish.</li>
                            </ol>
                        ) : (
                            <ol>
                                <li><MoreVertical size={17} /> Open your browser menu.</li>
                                <li><Download size={17} /> Choose “Install app” or “Add to Home screen”.</li>
                                <li>Confirm the installation.</li>
                            </ol>
                        )}

                        <button
                            type="button"
                            className="pwa-install-done"
                            onClick={() => setShowGuide(false)}
                        >
                            Got it
                        </button>
                    </section>
                </div>
            )}
        </>
    );
}
