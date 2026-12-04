export interface PosLabels {
    tagline: string;
    products: string;
    holdPlaceholder: string;
}

export const getLabels = (): PosLabels => ({
    tagline: "Scan products and process retail sales.",
    products: "Products",
    holdPlaceholder: "e.g. Customer, Counter 2",
});
