import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "./Button";
import { Modal } from "./Modal";

export type ConfirmOptions = {
    title: string;
    message: string;
    confirmLabel?: string;
    variant?: "default" | "danger";
    input?: { label: string; placeholder?: string; required?: boolean };
    onConfirmInput?: (value: string) => void;
};

type ConfirmRequest = ConfirmOptions & { resolve: (confirmed: boolean) => void };
type ConfirmContextValue = { confirm: (options: ConfirmOptions) => Promise<boolean> };
const ConfirmContext = createContext<ConfirmContextValue | null>(null);

export function ConfirmProvider({ children }: { children: ReactNode }) {
    const [request, setRequest] = useState<ConfirmRequest | null>(null);
    const resolver = useRef<((confirmed: boolean) => void) | null>(null);

    const finish = useCallback((confirmed: boolean) => {
        const resolve = resolver.current;
        resolver.current = null;
        setRequest(null);
        resolve?.(confirmed);
    }, []);

    const confirm = useCallback((options: ConfirmOptions) => new Promise<boolean>((resolve) => {
        resolver.current?.(false);
        resolver.current = resolve;
        setRequest({ ...options, resolve });
    }), []);

    useEffect(() => () => {
        resolver.current?.(false);
        resolver.current = null;
    }, []);

    return (
        <ConfirmContext.Provider value={{ confirm }}>
            {children}
            {request && <ConfirmDialog
                open
                title={request.title}
                message={request.message}
                confirmLabel={request.confirmLabel ?? "Confirm"}
                variant={request.variant ?? "default"}
                input={request.input}
                onConfirmInput={request.onConfirmInput}
                onCancel={() => finish(false)}
                onConfirm={() => finish(true)}
            />}
        </ConfirmContext.Provider>
    );
}

export function useConfirm() {
    const context = useContext(ConfirmContext);
    if (!context) throw new Error("useConfirm must be used within ConfirmProvider");
    return context.confirm;
}

export function ConfirmDialog({ open, title, message, confirmLabel = "Confirm", variant = "default", input, onConfirmInput, onCancel, onConfirm }: ConfirmOptions & { open: boolean; onCancel: () => void; onConfirm: () => void }) {
    const [inputValue, setInputValue] = useState("");
    const [inputError, setInputError] = useState("");
    return (
        <Modal open={open} onClose={onCancel} title={title} description={message} closeOnOverlay={false}>
            {input && <div className="mb-5">
                <label htmlFor="confirm-dialog-input" className="mb-1.5 block text-sm font-medium text-slate-700">{input.label}{input.required && <span className="ml-1 text-red-700" aria-hidden="true">*</span>}</label>
                <input id="confirm-dialog-input" autoFocus value={inputValue} onChange={(event) => { setInputValue(event.target.value); setInputError(""); }} placeholder={input.placeholder} aria-invalid={Boolean(inputError)} aria-describedby={inputError ? "confirm-dialog-input-error" : undefined} className="min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-600/20" />
                {inputError && <p id="confirm-dialog-input-error" className="mt-1.5 text-sm text-red-700">{inputError}</p>}
            </div>}
            <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
                <Button variant="secondary" onClick={onCancel}>Cancel</Button>
                <Button variant={variant === "danger" ? "danger" : "primary"} onClick={() => {
                    if (input?.required && !inputValue.trim()) { setInputError("Enter a reason before continuing."); return; }
                    onConfirmInput?.(inputValue.trim());
                    onConfirm();
                }}>{confirmLabel}</Button>
            </div>
        </Modal>
    );
}
