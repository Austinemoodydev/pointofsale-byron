import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

type ModalProps = {
    open: boolean;
    onClose: () => void;
    title: ReactNode;
    description?: string;
    children: ReactNode;
    className?: string;
    closeOnOverlay?: boolean;
    showCloseButton?: boolean;
};

const focusableSelector = "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
const openModalStack: symbol[] = [];

export function hasOpenModal() {
    return openModalStack.length > 0;
}

export function Modal({ open, onClose, title, description, children, className = "", closeOnOverlay = true, showCloseButton = true }: ModalProps) {
    const dialogRef = useRef<HTMLDivElement>(null);
    const onCloseRef = useRef(onClose);
    onCloseRef.current = onClose;
    const titleId = useId();
    const descriptionId = useId();
    const modalId = useRef(Symbol("dukaos-modal"));

    useEffect(() => {
        if (!open) return;
        const id = modalId.current;
        openModalStack.push(id);
        const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        const previousOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        const dialog = dialogRef.current;
        const initialFocus = dialog?.querySelector<HTMLElement>(focusableSelector);
        (initialFocus ?? dialog)?.focus();

        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                if (openModalStack.at(-1) !== id) return;
                event.preventDefault();
                onCloseRef.current();
                return;
            }
            if (event.key !== "Tab" || !dialog) return;
            const focusable = Array.from(dialog.querySelectorAll<HTMLElement>(focusableSelector))
                .filter((element) => element.offsetParent !== null);
            if (focusable.length === 0) {
                event.preventDefault();
                dialog.focus();
                return;
            }
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
                event.preventDefault();
                first.focus();
            }
        };
        document.addEventListener("keydown", onKeyDown);
        return () => {
            document.removeEventListener("keydown", onKeyDown);
            const index = openModalStack.lastIndexOf(id);
            if (index >= 0) openModalStack.splice(index, 1);
            document.body.style.overflow = previousOverflow;
            previousFocus?.focus();
        };
    }, [open]);

    if (!open) return null;

    return (
        <div
            className="fixed inset-0 z-[1300] grid place-items-center overflow-y-auto bg-slate-950/50 p-4 backdrop-blur-sm"
            onMouseDown={(event) => {
                if (closeOnOverlay && event.target === event.currentTarget) onClose();
            }}
        >
            <div
                ref={dialogRef}
                role="dialog"
                aria-modal="true"
                aria-labelledby={titleId}
                aria-describedby={description ? descriptionId : undefined}
                tabIndex={-1}
                className={`relative w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl outline-none ${className}`}
            >
                <div className="flex items-start justify-between gap-4">
                    <div>
                        <h2 id={titleId} className="text-lg font-semibold text-slate-900">{title}</h2>
                        {description && <p id={descriptionId} className="mt-2 text-sm text-slate-600">{description}</p>}
                    </div>
                    {showCloseButton && <button type="button" className="grid size-10 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100" onClick={onClose} aria-label="Close dialog">
                        <X className="size-5" aria-hidden="true" />
                    </button>}
                </div>
                <div className="mt-5">{children}</div>
            </div>
        </div>
    );
}
