import { cloneElement, type ReactElement } from "react";

type FieldProps = {
    id: string;
    label: string;
    hint?: string;
    error?: string;
    required?: boolean;
    className?: string;
    children: ReactElement<Record<string, unknown>>;
};

export function Field({ id, label, hint, error, required = false, className = "", children }: FieldProps) {
    const hintId = hint ? `${id}-hint` : undefined;
    const errorId = error ? `${id}-error` : undefined;
    const describedBy = [children.props["aria-describedby"], hintId, errorId].filter(Boolean).join(" ") || undefined;
    const control = cloneElement(children, {
        id,
        required,
        "aria-describedby": describedBy,
        "aria-invalid": error ? true : undefined,
    });

    return (
        <div className={className}>
            <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-slate-700">
                {label}{required && <span className="ml-1 text-red-700" aria-hidden="true">*</span>}
            </label>
            {control}
            {hint && <p id={hintId} className="mt-1.5 text-xs text-slate-500">{hint}</p>}
            {error && <p id={errorId} className="mt-1.5 text-xs font-medium text-red-700" role="alert">{error}</p>}
        </div>
    );
}
