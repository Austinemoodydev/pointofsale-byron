import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { CircleCheck, Info, TriangleAlert, X } from "lucide-react";
import { Button } from "./Button";

type ToastTone = "success" | "error" | "info";
type ToastAction = { label: string; onClick: () => void };
export type ToastOptions = { duration?: number; action?: ToastAction };
type ToastEntry = { id: number; tone: ToastTone; message: string; duration: number; action?: ToastAction };
type ToastApi = { success: (message: string, options?: ToastOptions) => void; error: (message: string, options?: ToastOptions) => void; info: (message: string, options?: ToastOptions) => void };

const ToastContext = createContext<ToastApi | null>(null);
const toneStyles: Record<ToastTone, { icon: typeof Info; container: string; iconColor: string }> = {
    success: { icon: CircleCheck, container: "border-emerald-200", iconColor: "text-emerald-700" },
    error: { icon: TriangleAlert, container: "border-red-200", iconColor: "text-red-700" },
    info: { icon: Info, container: "border-brand-200", iconColor: "text-brand-700" },
};

export function ToastProvider({ children }: { children: ReactNode }) {
    const [toasts, setToasts] = useState<ToastEntry[]>([]);
    const nextId = useRef(0);

    const dismiss = useCallback((id: number) => {
        setToasts((current) => current.filter((toast) => toast.id !== id));
    }, []);

    const addToast = useCallback((tone: ToastTone, message: string, options: ToastOptions = {}) => {
        const id = ++nextId.current;
        setToasts((current) => [...current, { id, tone, message, duration: options.duration ?? 5000, action: options.action }]);
    }, []);

    const api: ToastApi = {
        success: (message, options) => addToast("success", message, options),
        error: (message, options) => addToast("error", message, options),
        info: (message, options) => addToast("info", message, options),
    };

    return (
        <ToastContext.Provider value={api}>
            {children}
            <div className="pointer-events-none fixed right-4 top-4 z-[1400] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-3" aria-live="polite" aria-relevant="additions text">
                {toasts.map((toast) => <ToastItem key={toast.id} toast={toast} onDismiss={() => dismiss(toast.id)} />)}
            </div>
        </ToastContext.Provider>
    );
}

export function useToast() {
    const context = useContext(ToastContext);
    if (!context) throw new Error("useToast must be used within ToastProvider");
    return context;
}

function ToastItem({ toast, onDismiss }: { toast: ToastEntry; onDismiss: () => void }) {
    const { icon: Icon, container, iconColor } = toneStyles[toast.tone];
    useEffect(() => {
        if (toast.duration <= 0) return;
        const timer = window.setTimeout(onDismiss, toast.duration);
        return () => window.clearTimeout(timer);
    }, [toast.duration, onDismiss]);

    return (
        <div className={`pointer-events-auto flex items-start gap-3 rounded-xl border bg-white p-4 shadow-lg ${container}`} role="status">
            <Icon className={`mt-0.5 size-5 shrink-0 ${iconColor}`} aria-hidden="true" />
            <p className="min-w-0 flex-1 text-sm text-slate-700">{toast.message}</p>
            {toast.action && <Button variant="ghost" size="sm" onClick={() => { toast.action?.onClick(); onDismiss(); }}>{toast.action.label}</Button>}
            <button type="button" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100" onClick={onDismiss} aria-label="Dismiss notification">
                <X className="size-4" aria-hidden="true" />
            </button>
        </div>
    );
}
