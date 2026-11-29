const kes = new Intl.NumberFormat("en-KE", {
    style: "currency",
    currency: "KES",
});

export function money(value: number | string) {
    return kes.format(Number(value) || 0);
}
