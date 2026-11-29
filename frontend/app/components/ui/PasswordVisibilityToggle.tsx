import { Eye, EyeOff } from "lucide-react";

export function PasswordVisibilityToggle({ visible, onToggle, disabled = false }: { visible: boolean; onToggle: () => void; disabled?: boolean }) {
    return <button type="button" onClick={onToggle} disabled={disabled} aria-label={visible ? "Hide password" : "Show password"} className="absolute right-1 top-1/2 grid size-11 -translate-y-1/2 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-50">{visible ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}</button>;
}
