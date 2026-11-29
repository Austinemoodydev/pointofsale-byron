import { PackageOpen, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

type EmptyStateProps = {
    icon?: LucideIcon;
    title: string;
    hint: string;
    action?: ReactNode;
};

export function EmptyState({
    icon: Icon = PackageOpen,
    title,
    hint,
    action,
}: EmptyStateProps) {
    return (
        <div className="empty-state">
            <div className="empty-icon">
                <Icon size={18} aria-hidden="true" />
            </div>
            <h3>{title}</h3>
            <p>{hint}</p>
            {action && <div className="mt-4">{action}</div>}
        </div>
    );
}
