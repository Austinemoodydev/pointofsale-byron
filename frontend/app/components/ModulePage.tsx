import type { ReactNode } from "react";

import AppLayout from "./layout/AppLayout";

type ModulePageProps = {
    title: string;
    description: string;
    actions?: ReactNode;
    children?: ReactNode;
};

export default function ModulePage({
    title,
    description,
    actions,
    children,
}: ModulePageProps) {
    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>{title}</h1>
                        <p>{description}</p>
                    </div>
                    {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
                </div>

                <section className="dashboard-panel">
                    {children ?? (
                        <div className="empty-state">
                            <h3>{title}</h3>
                            <p>This module is ready for implementation.</p>
                        </div>
                    )}
                </section>
            </div>
        </AppLayout>
    );
}
