import {
    useEffect,
    useState,
    type FormEvent,
} from "react";

import {
    useNavigate,
    useParams,
} from "react-router";

import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";

import {
    brandApi,
    categoryApi,
    productApi,
    unitApi,
    type Brand,
    type Category,
    type Product,
    type Unit,
} from "../lib/api";

type FormState = {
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

export default function EditProduct() {
    const confirm = useConfirm();
    const navigate = useNavigate();
    const params = useParams();

    const productId = Number(params.id);

    const [form, setForm] =
        useState<FormState | null>(null);

    const [product, setProduct] =
        useState<Product | null>(null);

    const [isUploadingImage, setIsUploadingImage] =
        useState(false);

    const [imageError, setImageError] =
        useState("");

    const [categories, setCategories] =
        useState<Category[]>([]);

    const [brands, setBrands] =
        useState<Brand[]>([]);

    const [units, setUnits] =
        useState<Unit[]>([]);

    const [isLoading, setIsLoading] =
        useState(true);

    const [isSaving, setIsSaving] =
        useState(false);

    const [error, setError] =
        useState("");

    useEffect(() => {
        async function loadData() {
            try {
                setIsLoading(true);

                const [
                    product,
                    categoryData,
                    brandData,
                    unitData,
                ] = await Promise.all([
                    productApi.get(productId),
                    categoryApi.list(),
                    brandApi.list(),
                    unitApi.list(),
                ]);

                setProduct(product);
                setCategories(categoryData);
                setBrands(brandData);
                setUnits(unitData);

                setForm({
                    name: product.name,
                    sku: product.sku,
                    barcode:
                        product.barcode || "",
                    category:
                        String(product.category),
                    brand:
                        product.brand
                            ? String(product.brand)
                            : "",
                    unit:
                        String(product.unit),
                    description:
                        product.description || "",
                    cost_price:
                        product.cost_price,
                    selling_price:
                        product.selling_price,
                    wholesale_price:
                        product.wholesale_price ||
                        "",
                    tax_rate:
                        product.tax_rate,
                    reorder_level:
                        product.reorder_level,
                    track_stock:
                        product.track_stock,
                    is_active:
                        product.is_active,
                });
            } catch (err) {
                console.error(err);
                setError("Unable to load product.");
            } finally {
                setIsLoading(false);
            }
        }

        if (productId) {
            void loadData();
        }
    }, [productId]);

    function updateField(
        field: keyof FormState,
        value: string | boolean,
    ) {
        setForm((current) =>
            current
                ? {
                    ...current,
                    [field]: value,
                }
                : current,
        );
    }

    async function refreshProductImages() {
        const updated =
            await productApi.get(productId);

        setProduct(updated);
    }

    async function handleImageUpload(
        event: React.ChangeEvent<HTMLInputElement>,
    ) {
        const file = event.target.files?.[0];

        event.target.value = "";

        if (!file) {
            return;
        }

        try {
            setIsUploadingImage(true);
            setImageError("");

            await productApi.uploadImage(
                productId,
                file,
            );

            await refreshProductImages();
        } catch (err) {
            console.error(err);

            setImageError(
                "Unable to upload product image.",
            );
        } finally {
            setIsUploadingImage(false);
        }
    }

    async function handleSetPrimary(
        imageId: number,
    ) {
        try {
            setImageError("");

            await productApi.setPrimaryImage(
                productId,
                imageId,
            );

            await refreshProductImages();
        } catch (err) {
            console.error(err);

            setImageError(
                "Unable to change primary image.",
            );
        }
    }

    async function handleDeleteImage(
        imageId: number,
    ) {
        const confirmed = await confirm({ title: "Remove this product image?", message: "The image will be removed from this product. This action cannot be undone.", confirmLabel: "Remove image", variant: "danger" });

        if (!confirmed) {
            return;
        }

        try {
            setImageError("");

            await productApi.deleteImage(
                productId,
                imageId,
            );

            await refreshProductImages();
        } catch (err) {
            console.error(err);

            setImageError(
                "Unable to remove product image.",
            );
        }
    }

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        if (!form) {
            return;
        }

        try {
            setIsSaving(true);
            setError("");

            await productApi.update(
                productId,
                {
                    name: form.name.trim(),
                    sku: form.sku.trim(),
                    barcode:
                        form.barcode.trim() ||
                        null,
                    category:
                        Number(form.category),
                    brand:
                        form.brand
                            ? Number(form.brand)
                            : null,
                    unit:
                        Number(form.unit),
                    description:
                        form.description.trim() ||
                        null,
                    cost_price:
                        form.cost_price,
                    selling_price:
                        form.selling_price,
                    wholesale_price:
                        form.wholesale_price ||
                        null,
                    tax_rate:
                        form.tax_rate,
                    reorder_level:
                        form.reorder_level,
                    track_stock:
                        form.track_stock,
                    is_active:
                        form.is_active,
                },
            );

            navigate(
                `/products/${productId}`,
            );
        } catch (err) {
            console.error(err);

            setError(
                "Unable to update product.",
            );
        } finally {
            setIsSaving(false);
        }
    }

    if (isLoading) {
        return (
            <AppLayout>
                <div className="dashboard-page">
                    <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
                        Loading product...
                    </div>
                </div>
            </AppLayout>
        );
    }

    if (!form) {
        return (
            <AppLayout>
                <div className="dashboard-page">
                    <div className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-700">
                        {error ||
                            "Product not found."}
                    </div>
                </div>
            </AppLayout>
        );
    }

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Edit Product</h1>
                        <p>
                            Update product information
                            and pricing.
                        </p>
                    </div>

                    <button
                        type="button"
                        onClick={() =>
                            navigate(
                                `/products/${productId}`,
                            )
                        }
                        className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700"
                    >
                        Cancel
                    </button>
                </div>

                {product?.images?.[0] && (
                    <div className="mb-6 flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-4">
                        <img
                            src={
                                product.images[0].image_url
                            }
                            alt={product.name}
                            className="h-20 w-20 rounded-xl border border-slate-200 object-cover"
                        />

                        <div>
                            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                                Primary Image
                            </p>

                            <p className="mt-1 font-semibold text-slate-900">
                                {product.name}
                            </p>

                            <p className="mt-1 text-xs text-slate-500">
                                This image is used as the product thumbnail.
                            </p>
                        </div>
                    </div>
                )}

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
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                            <div>
                                <h2 className="text-lg font-semibold text-slate-900">
                                    Product Images
                                </h2>

                                <p className="mt-1 text-sm text-slate-500">
                                    Manage the images shown for this product.
                                </p>
                            </div>

                            <label
                                className={`inline-flex cursor-pointer items-center justify-center rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 ${
                                    isUploadingImage
                                        ? "pointer-events-none opacity-50"
                                        : ""
                                }`}
                            >
                                {isUploadingImage
                                    ? "Uploading..."
                                    : "+ Upload Image"}

                                <input
                                    type="file"
                                    accept="image/jpeg,image/png,image/webp"
                                    onChange={handleImageUpload}
                                    className="hidden"
                                />
                            </label>
                        </div>

                        {imageError && (
                            <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                {imageError}
                            </div>
                        )}

                        {!product ||
                        product.images.length === 0 ? (
                            <div className="mt-5 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-8 text-center">
                                <p className="text-sm font-medium text-slate-700">
                                    No images uploaded
                                </p>

                                <p className="mt-1 text-xs text-slate-500">
                                    Upload an image to help identify this product.
                                </p>
                            </div>
                        ) : (
                            <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                                {product.images.map((image) => (
                                    <div
                                        key={image.id}
                                        className="overflow-hidden rounded-xl border border-slate-200"
                                    >
                                        <div className="aspect-square bg-slate-100">
                                            <img
                                                src={image.image_url}
                                                alt={product.name}
                                                className="h-full w-full object-cover"
                                            />
                                        </div>

                                        <div className="flex flex-wrap items-center gap-2 p-3">
                                            {image.is_primary ? (
                                                <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                                                    Primary
                                                </span>
                                            ) : (
                                                <button
                                                    type="button"
                                                    onClick={() =>
                                                        void handleSetPrimary(
                                                            image.id,
                                                        )
                                                    }
                                                    className="rounded-md px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                                                >
                                                    Set Primary
                                                </button>
                                            )}

                                            <button
                                                type="button"
                                                onClick={() =>
                                                    void handleDeleteImage(
                                                        image.id,
                                                    )
                                                }
                                                className="rounded-md px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50"
                                            >
                                                Remove
                                            </button>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </section>

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <div className="grid gap-5 md:grid-cols-2">
                            <Field
                                label="Product Name"
                                value={form.name}
                                onChange={(value) =>
                                    updateField(
                                        "name",
                                        value,
                                    )
                                }
                            />

                            <Field
                                label="SKU"
                                value={form.sku}
                                onChange={(value) =>
                                    updateField(
                                        "sku",
                                        value,
                                    )
                                }
                            />

                            <Field
                                label="Barcode"
                                value={form.barcode}
                                onChange={(value) =>
                                    updateField(
                                        "barcode",
                                        value,
                                    )
                                }
                            />

                            <SelectField
                                label="Category"
                                value={form.category}
                                onChange={(value) =>
                                    updateField(
                                        "category",
                                        value,
                                    )
                                }
                                options={categories.map(
                                    (item) => ({
                                        value: String(
                                            item.id,
                                        ),
                                        label:
                                            item.name,
                                    }),
                                )}
                            />

                            <SelectField
                                label="Brand"
                                value={form.brand}
                                onChange={(value) =>
                                    updateField(
                                        "brand",
                                        value,
                                    )
                                }
                                allowEmpty
                                options={brands.map(
                                    (item) => ({
                                        value: String(
                                            item.id,
                                        ),
                                        label:
                                            item.name,
                                    }),
                                )}
                            />

                            <SelectField
                                label="Unit"
                                value={form.unit}
                                onChange={(value) =>
                                    updateField(
                                        "unit",
                                        value,
                                    )
                                }
                                options={units.map(
                                    (item) => ({
                                        value: String(
                                            item.id,
                                        ),
                                        label: `${item.name} (${item.abbreviation})`,
                                    }),
                                )}
                            />
                        </div>
                    </section>

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <h2 className="mb-5 text-lg font-semibold">
                            Pricing
                        </h2>

                        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-4">
                            <Field
                                label="Cost Price"
                                type="number"
                                value={
                                    form.cost_price
                                }
                                onChange={(value) =>
                                    updateField(
                                        "cost_price",
                                        value,
                                    )
                                }
                            />

                            <Field
                                label="Selling Price"
                                type="number"
                                value={
                                    form.selling_price
                                }
                                onChange={(value) =>
                                    updateField(
                                        "selling_price",
                                        value,
                                    )
                                }
                            />

                            <Field
                                label="Wholesale Price"
                                type="number"
                                value={
                                    form.wholesale_price
                                }
                                onChange={(value) =>
                                    updateField(
                                        "wholesale_price",
                                        value,
                                    )
                                }
                            />

                            <Field
                                label="Tax Rate %"
                                type="number"
                                value={
                                    form.tax_rate
                                }
                                onChange={(value) =>
                                    updateField(
                                        "tax_rate",
                                        value,
                                    )
                                }
                            />
                        </div>
                    </section>

                    <section className="rounded-xl border border-slate-200 bg-white p-5">
                        <Field
                            label="Reorder Level"
                            type="number"
                            value={
                                form.reorder_level
                            }
                            onChange={(value) =>
                                updateField(
                                    "reorder_level",
                                    value,
                                )
                            }
                        />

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
                                />

                                Track Stock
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
                                />

                                Active Product
                            </label>
                        </div>
                    </section>

                    <div className="flex justify-end">
                        <button
                            disabled={isSaving}
                            type="submit"
                            className="rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
                        >
                            {isSaving
                                ? "Saving..."
                                : "Update Product"}
                        </button>
                    </div>
                </form>
            </div>
        </AppLayout>
    );
}

function Field({
    label,
    value,
    onChange,
    type = "text",
}: {
    label: string;
    value: string;
    onChange: (value: string) => void;
    type?: string;
}) {
    return (
        <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                {label}
            </label>

            <input
                type={type}
                step={
                    type === "number"
                        ? "0.01"
                        : undefined
                }
                value={value}
                onChange={(event) =>
                    onChange(
                        event.target.value,
                    )
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
            />
        </div>
    );
}

function SelectField({
    label,
    value,
    options,
    onChange,
    allowEmpty = false,
}: {
    label: string;
    value: string;
    options: {
        value: string;
        label: string;
    }[];
    onChange: (value: string) => void;
    allowEmpty?: boolean;
}) {
    return (
        <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                {label}
            </label>

            <select
                value={value}
                onChange={(event) =>
                    onChange(
                        event.target.value,
                    )
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
            >
                {allowEmpty && (
                    <option value="">
                        No brand
                    </option>
                )}

                {options.map((option) => (
                    <option
                        key={option.value}
                        value={option.value}
                    >
                        {option.label}
                    </option>
                ))}
            </select>
        </div>
    );
}
