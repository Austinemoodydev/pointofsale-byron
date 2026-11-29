type SkeletonProps = {
    className?: string;
    count?: number;
    variant?: "text" | "circle" | "block";
};

export function Skeleton({ className = "", count = 1, variant = "text" }: SkeletonProps) {
    const shape = variant === "circle"
        ? "size-10 rounded-full"
        : variant === "block"
            ? "h-28 w-full rounded-xl"
            : "h-4 w-full rounded-md";

    return (
        <div className={`flex flex-col gap-2 ${className}`} role="status" aria-label="Loading">
            <span className="sr-only">Loading</span>
            {Array.from({ length: Math.max(1, count) }, (_, index) => <span
                key={index}
                className={`animate-pulse bg-slate-200 ${shape} ${variant === "text" && index === count - 1 && count > 1 ? "w-3/4" : ""}`}
                aria-hidden="true"
            />)}
        </div>
    );
}
