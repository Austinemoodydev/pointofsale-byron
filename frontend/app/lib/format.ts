export type MoneyOptions = {
    precision?: "whole" | "two";
    currency?: string;
};

const kesFormatters: Record<NonNullable<MoneyOptions["precision"]>, Intl.NumberFormat> = {
    whole: new Intl.NumberFormat("en-KE", {
        style: "currency",
        currency: "KES",
        minimumFractionDigits: 0,
        maximumFractionDigits: 0,
    }),
    two: new Intl.NumberFormat("en-KE", {
        style: "currency",
        currency: "KES",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }),
};

export function money(value: number | string | null | undefined, options: MoneyOptions = {}) {
    const amount = Number(value);
    if (options.currency && options.currency !== "KES") {
        return new Intl.NumberFormat("en-KE", {
            style: "currency",
            currency: options.currency,
            minimumFractionDigits: options.precision === "whole" ? 0 : 2,
            maximumFractionDigits: options.precision === "whole" ? 0 : 2,
        }).format(Number.isFinite(amount) ? amount : 0);
    }
    return kesFormatters[options.precision ?? "two"].format(Number.isFinite(amount) ? amount : 0);
}

export function humanRole(role?: string | null) {
    if (!role) return "User";
    return role
        .split("_")
        .filter(Boolean)
        .map((word, index) => index === 0
            ? word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
            : word.toLowerCase())
        .join(" ");
}

/** Return a Kenyan mobile number in +254 format, or null when it is invalid. */
export function normaliseKenyanPhone(value: string): string | null {
    const digits = value.replace(/\D/g, "");
    const national = digits.startsWith("254")
        ? digits.slice(3)
        : digits.startsWith("0")
          ? digits.slice(1)
          : digits;
    return /^(?:7|1)\d{8}$/.test(national) ? `+254${national}` : null;
}

export function percentChange(current: number, previous: number): number | null {
    if (!Number.isFinite(current) || !Number.isFinite(previous) || previous === 0) return null;
    return ((current - previous) / Math.abs(previous)) * 100;
}
