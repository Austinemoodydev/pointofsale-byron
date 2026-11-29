import {
    useEffect,
    useState,
    type FormEvent,
} from "react";
import {
    useNavigate,
} from "react-router";

import AppLayout from "../components/layout/AppLayout";

import {
    brandApi,
    categoryApi,
    productApi,
    unitApi,
    type Brand,
    type Category,
    type Unit,
} from "../lib/api";

type ProductFormState = {
    name: string;
    sku: string;
    barcode: string;
    category: string;
    brand: string;
    unit: string;
    description: string;
    cost_price: string;
    selling_price: string;
    wholesale_price: string;
    tax_rate: string;
    reorder_level: string;
    track_stock: boolean;
    is_active: boolean;
};

const initialForm: ProductFormState = {
    name: "",
    sku: "",
    barcode: "",
    category: "",
    brand: "",
    unit: "",
    description: "",
    cost_price: "0.00",
    selling_price: "",
    wholesale_price: "",
    tax_rate: "0.00",
    reorder_level: "0.00",
    track_stock: true,
    is_active: true,
};

export default function NewProduct() {
    const navigate = useNavigate();

    const [form, setForm] =
        useState<ProductFormState>(initialForm);

    const [categories, setCategories] =
        useState<Category[]>([]);

    const [brands, setBrands] =
        useState<Brand[]>([]);

    const [units, setUnits] =
        useState<Unit[]>([]);

    const [isLoadingOptions, setIsLoadingOptions] =
        useState(true);

    const [isSaving, setIsSaving] =
        useState(false);

    const [error, setError] =
        useState("");

    useEffect(() => {
        async function loadOptions() {
            try {
                setIsLoadingOptions(true);
                setError("");

                const [
                    categoryData,
                    brandData,
                    unitData,
                ] = await Promise.all([
                    categoryApi.list(),
                    brandApi.list(),
                    unitApi.list(),
                ]);

                setCategories(
                    categoryData.filter(
                        (item) => item.is_active,
                    ),
                );

                setBrands(
                    brandData.filter(
                        (item) => item.is_active,
                    ),
                );

                setUnits(
                    unitData.filter(
                        (item) => item.is_active,
                    ),
                );
            } catch (err) {
                console.error(err);

                setError(
                    "Unable to load categories, brands and units.",
                );
            } finally {
                setIsLoadingOptions(false);
            }
        }

        void loadOptions();
    }, []);

    function updateField(
        field: keyof ProductFormState,
        value: string | boolean,
    ) {
        setForm((current) => ({
            ...current,
            [field]: value,
        }));
    }

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        if (!form.name.trim()) {
            setError("Product name is required.");
            return;
        }

        if (!form.sku.trim()) {
            setError("SKU is required.");
            return;
        }

        if (!form.category) {
            setError("Category is required.");
            return;
        }

        if (!form.unit) {
            setError("Unit is required.");
            return;
        }

        if (!form.selling_price) {
            setError("Selling price is required.");
            return;
        }

        try {
            setIsSaving(true);
            setError("");

            await productApi.create({
                name: form.name.trim(),
                sku: form.sku.trim(),

                barcode:
                    form.barcode.trim() || null,

                category: Number(
                    form.category,
                ),

                brand:
                    form.brand
                        ? Number(form.brand)
                        : null,

                unit: Number(
                    form.unit,
                ),

                description:
                    form.description.trim() || null,

                cost_price:
                    form.cost_price || "0.00",

                selling_price:
                    form.selling_price,

                wholesale_price:
                    form.wholesale_price || null,

                tax_rate:
                    form.tax_rate || "0.00",

                reorder_level:
                    form.reorder_level || "0.00",

                track_stock:
                    form.track_stock,

                is_active:
                    form.is_active,
            });

            navigate("/products");
        } catch (err: any) {
            console.error(err);

            const data =
                err?.response?.data;

            if (data?.sku) {
                setError(
                    `SKU: ${data.sku.join(" ")}`,
                );
                return;
            }

            if (data?.barcode) {
                setError(
                    `Barcode: ${data.barcode.join(" ")}`,
                );
                return;
            }

            setError(
                "Unable to create product. Check the form and try again.",
            );
        } finally {
            setIsSaving(false);
        }
    }

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Add Product</h1>

                        <p>
                            Create a new product for your
                            business.
                        </p>
                    </div>

                    <button
                        type="button"
                        onClick={() =>
                            navigate("/products")
                        }
                        className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
                    >
                        Back to Products
                    </button>
                </div>

                <form
                    onSubmit={handleSubmit}
                    className="space-y-6"
                >
                    {error && (
                        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                            {error}
                        </div>
                    )}

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <h2 className="text-lg font-semibold text-slate-900">
                            Basic Information
                        </h2>

                        <div className="mt-5 grid gap-5 md:grid-cols-2">
                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Product Name *
                                </label>

                                <input
                                    value={form.name}
                                    onChange={(event) =>
                                        updateField(
                                            "name",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                    placeholder="e.g. Coca-Cola 500ml"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    SKU *
                                </label>

                                <input
                                    value={form.sku}
                                    onChange={(event) =>
                                        updateField(
                                            "sku",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                    placeholder="e.g. COKE-500"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Barcode
                                </label>

                                <input
                                    value={form.barcode}
                                    onChange={(event) =>
                                        updateField(
                                            "barcode",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                    placeholder="Optional barcode"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Category *
                                </label>

                                <select
                                    value={form.category}
                                    disabled={
                                        isLoadingOptions
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "category",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                >
                                    <option value="">
                                        Select category
                                    </option>

                                    {categories.map(
                                        (category) => (
                                            <option
                                                key={
                                                    category.id
                                                }
                                                value={
                                                    category.id
                                                }
                                            >
                                                {
                                                    category.name
                                                }
                                            </option>
                                        ),
                                    )}
                                </select>
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Brand
                                </label>

                                <select
                                    value={form.brand}
                                    disabled={
                                        isLoadingOptions
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "brand",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                >
                                    <option value="">
                                        No brand
                                    </option>

                                    {brands.map(
                                        (brand) => (
                                            <option
                                                key={
                                                    brand.id
                                                }
                                                value={
                                                    brand.id
                                                }
                                            >
                                                {
                                                    brand.name
                                                }
                                            </option>
                                        ),
                                    )}
                                </select>
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Unit *
                                </label>

                                <select
                                    value={form.unit}
                                    disabled={
                                        isLoadingOptions
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "unit",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                >
                                    <option value="">
                                        Select unit
                                    </option>

                                    {units.map(
                                        (unit) => (
                                            <option
                                                key={unit.id}
                                                value={unit.id}
                                            >
                                                {unit.name} (
                                                {
                                                    unit.abbreviation
                                                }
                                                )
                                            </option>
                                        ),
                                    )}
                                </select>
                            </div>
                        </div>

                        <div className="mt-5">
                            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                Description
                            </label>

                            <textarea
                                rows={4}
                                value={
                                    form.description
                                }
                                onChange={(event) =>
                                    updateField(
                                        "description",
                                        event.target.value,
                                    )
                                }
                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900 outline-none focus:border-slate-500"
                                placeholder="Optional product description"
                            />
                        </div>
                    </section>

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <h2 className="text-lg font-semibold text-slate-900">
                            Pricing
                        </h2>

                        <div className="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Cost Price
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={
                                        form.cost_price
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "cost_price",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Selling Price *
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={
                                        form.selling_price
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "selling_price",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Wholesale Price
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={
                                        form.wholesale_price
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "wholesale_price",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                />
                            </div>

                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Tax Rate %
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={form.tax_rate}
                                    onChange={(event) =>
                                        updateField(
                                            "tax_rate",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                />
                            </div>
                        </div>
                    </section>

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <h2 className="text-lg font-semibold text-slate-900">
                            Inventory Settings
                        </h2>

                        <div className="mt-5 grid gap-5 md:grid-cols-2">
                            <div>
                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                    Reorder Level
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={
                                        form.reorder_level
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "reorder_level",
                                            event.target.value,
                                        )
                                    }
                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                />
                            </div>
                        </div>

                        <div className="mt-5 space-y-4">
                            <label className="flex items-center gap-3">
                                <input
                                    type="checkbox"
                                    checked={
                                        form.track_stock
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "track_stock",
                                            event.target.checked,
                                        )
                                    }
                                    className="h-4 w-4"
                                />

                                <span className="text-sm font-medium text-slate-700">
                                    Track stock for this
                                    product
                                </span>
                            </label>

                            <label className="flex items-center gap-3">
                                <input
                                    type="checkbox"
                                    checked={
                                        form.is_active
                                    }
                                    onChange={(event) =>
                                        updateField(
                                            "is_active",
                                            event.target.checked,
                                        )
                                    }
                                    className="h-4 w-4"
                                />

                                <span className="text-sm font-medium text-slate-700">
                                    Product is active
                                </span>
                            </label>
                        </div>
                    </section>

                    <div className="flex justify-end gap-3">
                        <button
                            type="button"
                            disabled={isSaving}
                            onClick={() =>
                                navigate(
                                    "/products",
                                )
                            }
                            className="rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                        >
                            Cancel
                        </button>

                        <button
                            type="submit"
                            disabled={
                                isSaving ||
                                isLoadingOptions
                            }
                            className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                            {isSaving
                                ? "Saving..."
                                : "Save Product"}
                        </button>
                    </div>
                </form>
            </div>
        </AppLayout>
    );
}