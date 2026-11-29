import {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
    type ReactNode,
} from "react";

interface BeforeInstallPromptEvent extends Event {
    prompt: () => Promise<void>;
    userChoice: Promise<{
        outcome: "accepted" | "dismissed";
        platform: string;
    }>;
}

interface PWAContextValue {
    canInstall: boolean;
    isInstalled: boolean;
    isOnline: boolean;
    updateAvailable: boolean;
    install: () => Promise<boolean>;
    applyUpdate: () => void;
}

const PWAContext = createContext<PWAContextValue | undefined>(undefined);

function isStandalone() {
    if (typeof window === "undefined") return false;

    return (
        window.matchMedia("(display-mode: standalone)").matches ||
        (window.navigator as Navigator & { standalone?: boolean }).standalone === true
    );
}

export function PWAProvider({ children }: { children: ReactNode }) {
    const [installPrompt, setInstallPrompt] =
        useState<BeforeInstallPromptEvent | null>(null);
    const [isInstalled, setIsInstalled] = useState(isStandalone);
    const [isOnline, setIsOnline] = useState(true);
    const [updateAvailable, setUpdateAvailable] = useState(false);
    const registrationRef = useRef<ServiceWorkerRegistration | null>(null);
    const refreshingRef = useRef(false);

    useEffect(() => {
        setIsOnline(navigator.onLine);

        const handleInstallPrompt = (event: Event) => {
            event.preventDefault();
            setInstallPrompt(event as BeforeInstallPromptEvent);
        };
        const handleInstalled = () => {
            setInstallPrompt(null);
            setIsInstalled(true);
        };
        const handleOnline = () => setIsOnline(true);
        const handleOffline = () => setIsOnline(false);

        window.addEventListener("beforeinstallprompt", handleInstallPrompt);
        window.addEventListener("appinstalled", handleInstalled);
        window.addEventListener("online", handleOnline);
        window.addEventListener("offline", handleOffline);

        return () => {
            window.removeEventListener("beforeinstallprompt", handleInstallPrompt);
            window.removeEventListener("appinstalled", handleInstalled);
            window.removeEventListener("online", handleOnline);
            window.removeEventListener("offline", handleOffline);
        };
    }, []);

    useEffect(() => {
        if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;

        let cancelled = false;
        let updateTimer: number | undefined;

        const watchRegistration = (registration: ServiceWorkerRegistration) => {
            registrationRef.current = registration;

            if (registration.waiting) setUpdateAvailable(true);

            registration.addEventListener("updatefound", () => {
                const worker = registration.installing;
                if (!worker) return;

                worker.addEventListener("statechange", () => {
                    if (worker.state === "installed" && navigator.serviceWorker.controller) {
                        setUpdateAvailable(true);
                    }
                });
            });
        };

        const register = async () => {
            try {
                const registration = await navigator.serviceWorker.register("/sw.js", {
                    scope: "/",
                });
                if (cancelled) return;

                watchRegistration(registration);
                updateTimer = window.setInterval(
                    () => void registration.update(),
                    60 * 60 * 1000,
                );
            } catch (error) {
                if (import.meta.env.DEV) {
                    console.error("DukaOS service worker registration failed", error);
                }
            }
        };

        const handleControllerChange = () => {
            if (refreshingRef.current) return;
            refreshingRef.current = true;
            window.location.reload();
        };

        navigator.serviceWorker.addEventListener(
            "controllerchange",
            handleControllerChange,
        );
        window.addEventListener("load", register, { once: true });

        if (document.readyState === "complete") void register();

        return () => {
            cancelled = true;
            if (updateTimer) window.clearInterval(updateTimer);
            window.removeEventListener("load", register);
            navigator.serviceWorker.removeEventListener(
                "controllerchange",
                handleControllerChange,
            );
        };
    }, []);

    const install = useCallback(async () => {
        if (!installPrompt) return false;

        await installPrompt.prompt();
        const choice = await installPrompt.userChoice;
        setInstallPrompt(null);

        return choice.outcome === "accepted";
    }, [installPrompt]);

    const applyUpdate = useCallback(() => {
        registrationRef.current?.waiting?.postMessage({ type: "SKIP_WAITING" });
    }, []);

    const value = useMemo<PWAContextValue>(
        () => ({
            canInstall: Boolean(installPrompt) && !isInstalled,
            isInstalled,
            isOnline,
            updateAvailable,
            install,
            applyUpdate,
        }),
        [applyUpdate, install, installPrompt, isInstalled, isOnline, updateAvailable],
    );

    return <PWAContext.Provider value={value}>{children}</PWAContext.Provider>;
}

export function usePWA() {
    const context = useContext(PWAContext);
    if (!context) throw new Error("usePWA must be used inside PWAProvider");
    return context;
}
