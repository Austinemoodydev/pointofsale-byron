

import { useEffect, useState } from "react";
import {
    useNavigate,
    useParams,
} from "react-router";

import Barcode from "react-barcode";
import { QRCodeSVG } from "qrcode.react";

import AppLayout from "../components/layout/AppLayout";
import { useConfirm } from "../components/ui/ConfirmDialog";
import {
    productApi,
    productVariantApi,
    variantTypeApi,
    variantValueApi,
    type Product,
    type ProductVariant,
    type VariantType,
    type VariantValue,
} from "../lib/api";

export default function ProductView() {
    const confirm = useConfirm();
    const navigate = useNavigate();
    const params = useParams();

    const productId = Number(params.id);

    const [product, setProduct] =
        useState<Product | null>(null);

    const [isLoading, setIsLoading] =
        useState(true);

    const [error, setError] =
        useState("");

    const [isUploadingImage, setIsUploadingImage] =
        useState(false);

    const [imageError, setImageError] =
        useState("");

    const [variantTypes, setVariantTypes] =
        useState<VariantType[]>([]);
    const [variantValues, setVariantValues] =
        useState<VariantValue[]>([]);
    const [variants, setVariants] =
        useState<ProductVariant[]>([]);
    const [selectedValues, setSelectedValues] =
        useState<Record<number, string>>({});
    const [variantSku, setVariantSku] = useState("");
    const [variantBarcode, setVariantBarcode] = useState("");
    const [variantCostPrice, setVariantCostPrice] = useState("");
    const [variantSellingPrice, setVariantSellingPrice] = useState("");
    const [variantWholesalePrice, setVariantWholesalePrice] =
        useState("");
    const [variantActive, setVariantActive] = useState(true);
    const [editingVariant, setEditingVariant] =
        useState<ProductVariant | null>(null);
    const [isSavingVariant, setIsSavingVariant] = useState(false);
    const [variantError, setVariantError] = useState("");
    const [isPrintingBarcodeLabel, setIsPrintingBarcodeLabel] = useState(false);
    const [barcodePrintError, setBarcodePrintError] = useState("");

    useEffect(() => {
        async function loadProduct() {
            if (!productId) {
                setError("Invalid product ID.");
                setIsLoading(false);
                return;
            }

            try {
                setIsLoading(true);
                setError("");

                const [
                    data,
                    typeData,
                    valueData,
                    variantData,
                ] = await Promise.all([
                    productApi.get(productId),
                    variantTypeApi.list(),
                    variantValueApi.list(),
                    productVariantApi.list(productId),
                ]);

                setProduct(data);
                setVariantTypes(typeData);
                setVariantValues(valueData);
                setVariants(variantData);
            } catch (err) {
                console.error(err);
                setError("Unable to load product.");
            } finally {
                setIsLoading(false);
            }
        }

        void loadProduct();
    }, [productId]);

    async function printBarcodeLabel() {
        if (!product) return;
        try {
            setIsPrintingBarcodeLabel(true);
            setBarcodePrintError("");
            await productApi.printLabels([product.id]);
        } catch (printError) {
            console.error(printError);
            setBarcodePrintError("Unable to prepare the barcode label. Please try again.");
        } finally {
            setIsPrintingBarcodeLabel(false);
        }
    }

    async function refreshProduct() {
        const data = await productApi.get(productId);
        setProduct(data);
    }

    async function refreshVariants() {
        const data = await productVariantApi.list(productId);
        setVariants(data);
    }

    async function handleImageUpload(
        event: React.ChangeEvent<HTMLInputElement>,
    ) {
        const file = event.target.files?.[0];
        event.target.value = "";

        if (!file || !product) {
            return;
        }

        try {
            setIsUploadingImage(true);
            setImageError("");
            await productApi.uploadImage(product.id, file);
            await refreshProduct();
        } catch (err) {
            console.error(err);
            setImageError("Unable to upload product image.");
        } finally {
            setIsUploadingImage(false);
        }
    }

    async function handleSetPrimary(imageId: number) {
        if (!product) {
            return;
        }

        try {
            setImageError("");
            await productApi.setPrimaryImage(product.id, imageId);
            await refreshProduct();
        } catch (err) {
            console.error(err);
            setImageError("Unable to change primary image.");
        }
    }

    async function handleDeleteImage(imageId: number) {
        if (!product) {
            return;
        }

        if (!await confirm({ title: "Remove this product image?", message: "The image will be removed from this product. This action cannot be undone.", confirmLabel: "Remove image", variant: "danger" })) {
            return;
        }

        try {
            setImageError("");
            await productApi.deleteImage(product.id, imageId);
            await refreshProduct();
        } catch (err) {
            console.error(err);
            setImageError("Unable to remove product image.");
        }
    }

    function resetVariantForm() {
        setEditingVariant(null);
        setSelectedValues({});
        setVariantSku("");
        setVariantBarcode("");
        setVariantCostPrice("");
        setVariantSellingPrice("");
        setVariantWholesalePrice("");
        setVariantActive(true);
        setVariantError("");
    }

    function handleVariantValueChange(
        typeId: number,
        valueId: string,
    ) {
        setSelectedValues((current) => ({
            ...current,
            [typeId]: valueId,
        }));
    }

    function startEditVariant(variant: ProductVariant) {
        setEditingVariant(variant);
        const values: Record<number, string> = {};

        variant.value_details.forEach((item) => {
            values[item.type_id] = String(item.id);
        });

        setSelectedValues(values);
        setVariantSku(variant.sku);
        setVariantBarcode(variant.barcode || "");
        setVariantCostPrice(variant.cost_price || "");
        setVariantSellingPrice(variant.selling_price || "");
        setVariantWholesalePrice(variant.wholesale_price || "");
        setVariantActive(variant.is_active);
        setVariantError("");
    }

    async function handleSaveVariant(event: React.FormEvent) {
        event.preventDefault();

        if (!product) {
            return;
        }

        const valueIds = Object.values(selectedValues)
            .filter(Boolean)
            .map(Number);

        if (valueIds.length === 0) {
            setVariantError("Select at least one variant value.");
            return;
        }

        if (!variantSku.trim()) {
            setVariantError("Variant SKU is required.");
            return;
        }

        try {
            setIsSavingVariant(true);
            setVariantError("");

            const payload = {
                product: product.id,
                values: valueIds,
                sku: variantSku.trim(),
                barcode: variantBarcode.trim() || null,
                cost_price: variantCostPrice.trim() || null,
                selling_price: variantSellingPrice.trim() || null,
                wholesale_price: variantWholesalePrice.trim() || null,
                is_active: variantActive,
            };

            if (editingVariant) {
                await productVariantApi.update(editingVariant.id, payload);
            } else {
                await productVariantApi.create(payload);
            }

            resetVariantForm();
            await refreshVariants();
        } catch (err) {
            console.error(err);
            setVariantError(
                "Unable to save product variant. Check the SKU, barcode and selected combination.",
            );
        } finally {
            setIsSavingVariant(false);
        }
    }

    async function handleToggleVariant(variant: ProductVariant) {
        try {
            setVariantError("");
            await productVariantApi.setActive(
                variant.id,
                !variant.is_active,
            );
            await refreshVariants();
        } catch (err) {
            console.error(err);
            setVariantError("Unable to update variant status.");
        }
    }

    async function handleDeleteVariant(variant: ProductVariant) {
        const confirmed = await confirm({ title: `Delete variant ${variant.sku}?`, message: "This product variant will be permanently removed.", confirmLabel: "Delete variant", variant: "danger" });

        if (!confirmed) {
            return;
        }

        try {
            setVariantError("");
            await productVariantApi.remove(variant.id);

            if (editingVariant?.id === variant.id) {
                resetVariantForm();
            }

            await refreshVariants();
        } catch (err) {
            console.error(err);
            setVariantError("Unable to delete product variant.");
        }
    }

    function formatMoney(value: string | null) {
        if (!value) {
            return "KSh 0.00";
        }

        return new Intl.NumberFormat("en-KE", {
            style: "currency",
            currency: "KES",
            minimumFractionDigits: 2,
        }).format(Number(value));
    }

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Product Details</h1>
                        <p>
                            View complete product information.
                        </p>
                    </div>

                    <div className="flex gap-3">
                        <button
                            type="button"
                            onClick={() =>
                                navigate("/products")
                            }
                            className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                        >
                            Back
                        </button>

                        {product && (
                            <button
                                type="button"
                                onClick={() =>
                                    navigate(
                                        `/products/${product.id}/edit`,
                                    )
                                }
                                className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
                            >
                                Edit Product
                            </button>
                        )}
                    </div>
                </div>

                {isLoading && (
                    <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
                        Loading product...
                    </div>
                )}

                {!isLoading && error && (
                    <div className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-700">
                        {error}
                    </div>
                )}

                {!isLoading && product && (
                    <div className="grid gap-6">
                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <h2 className="text-lg font-semibold text-slate-900">
                                Basic Information
                            </h2>

                            <div className="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                                <Detail
                                    label="Product Name"
                                    value={product.name}
                                />

                                <Detail
                                    label="SKU"
                                    value={product.sku}
                                />

                                <Detail
                                    label="Barcode"
                                    value={
                                        product.barcode ||
                                        "Not set"
                                    }
                                />

                                <Detail
                                    label="Category"
                                    value={
                                        product.category_name
                                    }
                                />

                                <Detail
                                    label="Brand"
                                    value={
                                        product.brand_name ||
                                        "No brand"
                                    }
                                />

                                <Detail
                                    label="Unit"
                                    value={`${product.unit_name} (${product.unit_abbreviation})`}
                                />
                            </div>
                        </section>

                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                                <div>
                                    <h2 className="text-lg font-semibold text-slate-900">
                                        Product Images
                                    </h2>

                                    <p className="mt-1 text-sm text-slate-500">
                                        Upload product photos and choose the primary image.
                                    </p>
                                </div>

                                <label
                                    className={`inline-flex cursor-pointer items-center justify-center rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700 ${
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

                            {product.images.length === 0 ? (
                                <div className="mt-5 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-10 text-center">
                                    <p className="font-medium text-slate-700">
                                        No product images
                                    </p>

                                    <p className="mt-1 text-sm text-slate-500">
                                        Upload the first image for this product.
                                    </p>
                                </div>
                            ) : (
                                <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                                    {product.images.map((image) => (
                                        <div
                                            key={image.id}
                                            className="overflow-hidden rounded-xl border border-slate-200 bg-white"
                                        >
                                            <div className="aspect-square bg-slate-100">
                                                <img
                                                    src={image.image_url}
                                                    alt={product.name}
                                                    className="h-full w-full object-cover"
                                                />
                                            </div>

                                            <div className="p-3">
                                                {image.is_primary ? (
                                                    <span className="inline-flex rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                                                        Primary
                                                    </span>
                                                ) : (
                                                    <button
                                                        type="button"
                                                        onClick={() => void handleSetPrimary(image.id)}
                                                        className="rounded-md px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                                                    >
                                                        Set Primary
                                                    </button>
                                                )}

                                                <button
                                                    type="button"
                                                    onClick={() => void handleDeleteImage(image.id)}
                                                    className="ml-2 rounded-md px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50"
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
                            <div>
                                <h2 className="text-lg font-semibold text-slate-900">
                                    Product Variants
                                </h2>

                                <p className="mt-1 text-sm text-slate-500">
                                    Create combinations such as Black + Medium or 500ml + Lemon.
                                </p>
                            </div>

                            {variantError && (
                                <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                                    {variantError}
                                </div>
                            )}

                            {variantTypes.length === 0 ? (
                                <div className="mt-5 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-8 text-center">
                                    <p className="font-medium text-slate-700">
                                        No variant types configured
                                    </p>

                                    <p className="mt-1 text-sm text-slate-500">
                                        Open Product Settings and create variant types such as Size or Color.
                                    </p>
                                </div>
                            ) : (
                                <div className="mt-6 grid gap-6 xl:grid-cols-[360px_1fr]">
                                    <form
                                        onSubmit={handleSaveVariant}
                                        className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4"
                                    >
                                        <div>
                                            <h3 className="font-semibold text-slate-900">
                                                {editingVariant
                                                    ? "Edit Variant"
                                                    : "Add Variant"}
                                            </h3>

                                            <p className="mt-1 text-xs text-slate-500">
                                                Select one value from each variant type you need.
                                            </p>
                                        </div>

                                        {variantTypes
                                            .filter(
                                                (type) =>
                                                    type.is_active ||
                                                    variantValues.some(
                                                        (value) =>
                                                            value.variant_type === type.id &&
                                                            editingVariant?.values.includes(value.id),
                                                    ),
                                            )
                                            .map((type) => {
                                                const values = variantValues.filter(
                                                    (value) =>
                                                        value.variant_type === type.id &&
                                                        (value.is_active ||
                                                            editingVariant?.values.includes(value.id)),
                                                );

                                                if (values.length === 0) {
                                                    return null;
                                                }

                                                return (
                                                    <div key={type.id}>
                                                        <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                            {type.name}
                                                        </label>

                                                        <select
                                                            value={selectedValues[type.id] || ""}
                                                            onChange={(event) =>
                                                                handleVariantValueChange(
                                                                    type.id,
                                                                    event.target.value,
                                                                )
                                                            }
                                                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                                        >
                                                            <option value="">Not selected</option>

                                                            {values.map((value) => (
                                                                <option key={value.id} value={value.id}>
                                                                    {value.name}
                                                                </option>
                                                            ))}
                                                        </select>
                                                    </div>
                                                );
                                            })}

                                        <div>
                                            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                Variant SKU
                                            </label>

                                            <input
                                                value={variantSku}
                                                onChange={(event) => setVariantSku(event.target.value)}
                                                placeholder={`${product.sku}-VAR`}
                                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                            />
                                        </div>

                                        <div>
                                            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                Barcode
                                            </label>

                                            <input
                                                value={variantBarcode}
                                                onChange={(event) => setVariantBarcode(event.target.value)}
                                                placeholder="Optional"
                                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                            />
                                        </div>

                                        <div className="grid gap-3 sm:grid-cols-2">
                                            <div>
                                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                    Cost Price
                                                </label>

                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="0.01"
                                                    value={variantCostPrice}
                                                    onChange={(event) => setVariantCostPrice(event.target.value)}
                                                    placeholder={product.cost_price}
                                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                                />
                                            </div>

                                            <div>
                                                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                    Selling Price
                                                </label>

                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="0.01"
                                                    value={variantSellingPrice}
                                                    onChange={(event) => setVariantSellingPrice(event.target.value)}
                                                    placeholder={product.selling_price}
                                                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                                />
                                            </div>
                                        </div>

                                        <div>
                                            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                                Wholesale Price
                                            </label>

                                            <input
                                                type="number"
                                                min="0"
                                                step="0.01"
                                                value={variantWholesalePrice}
                                                onChange={(event) => setVariantWholesalePrice(event.target.value)}
                                                placeholder="Optional"
                                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                                            />
                                        </div>

                                        <label className="flex items-center gap-3 text-sm text-slate-700">
                                            <input
                                                type="checkbox"
                                                checked={variantActive}
                                                onChange={(event) => setVariantActive(event.target.checked)}
                                            />
                                            Active
                                        </label>

                                        <div className="flex gap-2">
                                            <button
                                                type="submit"
                                                disabled={isSavingVariant}
                                                className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
                                            >
                                                {isSavingVariant
                                                    ? "Saving..."
                                                    : editingVariant
                                                        ? "Update Variant"
                                                        : "Add Variant"}
                                            </button>

                                            {editingVariant && (
                                                <button
                                                    type="button"
                                                    onClick={resetVariantForm}
                                                    className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700"
                                                >
                                                    Cancel
                                                </button>
                                            )}
                                        </div>
                                    </form>

                                    <div className="overflow-hidden rounded-xl border border-slate-200">
                                        {variants.length === 0 ? (
                                            <div className="bg-white p-10 text-center">
                                                <p className="font-medium text-slate-700">
                                                    No variants created
                                                </p>
                                                <p className="mt-1 text-sm text-slate-500">
                                                    Create the first variant combination for this product.
                                                </p>
                                            </div>
                                        ) : (
                                            <div className="overflow-x-auto">
                                                <table className="min-w-full divide-y divide-slate-200">
                                                    <thead className="bg-slate-50">
                                                        <tr>
                                                            {[
                                                                "Variant",
                                                                "SKU",
                                                                "Selling",
                                                                "Status",
                                                                "Actions",
                                                            ].map((header) => (
                                                                <th
                                                                    key={header}
                                                                    className={`px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500 ${
                                                                        header === "Actions"
                                                                            ? "text-right"
                                                                            : "text-left"
                                                                    }`}
                                                                >
                                                                    {header}
                                                                </th>
                                                            ))}
                                                        </tr>
                                                    </thead>

                                                    <tbody className="divide-y divide-slate-100 bg-white">
                                                        {variants.map((variant) => (
                                                            <tr key={variant.id}>
                                                                <td className="px-4 py-4">
                                                                    <div className="flex flex-wrap gap-1.5">
                                                                        {variant.value_details.map((value) => (
                                                                            <span
                                                                                key={value.id}
                                                                                className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700"
                                                                            >
                                                                                {value.type}: {value.value}
                                                                            </span>
                                                                        ))}
                                                                    </div>
                                                                </td>

                                                                <td className="px-4 py-4 text-sm font-medium text-slate-900">
                                                                    {variant.sku}
                                                                </td>
                                                                <td className="px-4 py-4 text-sm text-slate-700">
                                                                    {formatMoney(variant.effective_selling_price)}
                                                                </td>
                                                                <td className="px-4 py-4">
                                                                    <span
                                                                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                                                                            variant.is_active
                                                                                ? "bg-emerald-50 text-emerald-700"
                                                                                : "bg-slate-100 text-slate-600"
                                                                        }`}
                                                                    >
                                                                        {variant.is_active ? "Active" : "Inactive"}
                                                                    </span>
                                                                </td>
                                                                <td className="px-4 py-4">
                                                                    <div className="flex justify-end gap-1">
                                                                        <button
                                                                            type="button"
                                                                            onClick={() => startEditVariant(variant)}
                                                                            className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                                                                        >
                                                                            Edit
                                                                        </button>
                                                                        <button
                                                                            type="button"
                                                                            onClick={() => void handleToggleVariant(variant)}
                                                                            className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-amber-700 hover:bg-amber-50"
                                                                        >
                                                                            {variant.is_active ? "Disable" : "Enable"}
                                                                        </button>
                                                                        <button
                                                                            type="button"
                                                                            onClick={() => void handleDeleteVariant(variant)}
                                                                            className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-red-600 hover:bg-red-50"
                                                                        >
                                                                            Delete
                                                                        </button>
                                                                    </div>
                                                                </td>
                                                            </tr>
                                                        ))}
                                                    </tbody>
                                                </table>
                                            </div>
                                        )}
                                    </div>
                                </div>
                            )}
                        </section>

                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                                <div>
                                    <h2 className="text-lg font-semibold text-slate-900">
                                        Barcode & QR Code
                                    </h2>

                                    <p className="mt-1 text-sm text-slate-500">
                                        Product identification for POS scanning,
                                        labels and stock operations.
                                    </p>
                                </div>

                                <button
                                    type="button"
                                    onClick={() => window.print()}
                                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                                >
                                    Print Codes
                                </button>
                                <button
                                    type="button"
                                    onClick={() => void printBarcodeLabel()}
                                    disabled={isPrintingBarcodeLabel}
                                    className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
                                >
                                    {isPrintingBarcodeLabel ? "Preparing label..." : "Print Barcode Label"}
                                </button>
                            </div>

                            {barcodePrintError && (
                                <p className="mt-3 text-sm text-red-700" role="alert">
                                    {barcodePrintError}
                                </p>
                            )}

                            <div className="mt-6 grid gap-6 lg:grid-cols-2">
                                <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
                                    <p className="mb-4 text-sm font-semibold text-slate-700">
                                        Barcode
                                    </p>

                                    {product.barcode ? (
                                        <div className="overflow-x-auto rounded-lg bg-white p-4">
                                            <Barcode
                                                value={product.barcode}
                                                format="CODE128"
                                                displayValue
                                                height={70}
                                                width={2}
                                                margin={10}
                                            />
                                        </div>
                                    ) : (
                                        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center">
                                            <p className="text-sm font-medium text-slate-700">
                                                No barcode assigned
                                            </p>

                                            <p className="mt-1 text-xs text-slate-500">
                                                The printed label will use this product's SKU.
                                            </p>
                                        </div>
                                    )}
                                </div>

                                <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
                                    <p className="mb-4 text-sm font-semibold text-slate-700">
                                        QR Code
                                    </p>

                                    <div className="inline-flex rounded-lg bg-white p-4">
                                        <QRCodeSVG
                                            value={JSON.stringify({
                                                product_id: product.id,
                                                sku: product.sku,
                                                barcode: product.barcode,
                                            })}
                                            size={150}
                                            level="M"
                                        />
                                    </div>

                                    <div className="mt-4">
                                        <p className="text-sm font-semibold text-slate-900">
                                            {product.name}
                                        </p>

                                        <p className="mt-1 text-xs text-slate-500">
                                            SKU: {product.sku}
                                        </p>
                                    </div>
                                </div>
                            </div>
                        </section>

                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <h2 className="text-lg font-semibold text-slate-900">
                                Pricing
                            </h2>

                            <div className="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
                                <Detail
                                    label="Cost Price"
                                    value={formatMoney(
                                        product.cost_price,
                                    )}
                                />

                                <Detail
                                    label="Selling Price"
                                    value={formatMoney(
                                        product.selling_price,
                                    )}
                                />

                                <Detail
                                    label="Wholesale Price"
                                    value={
                                        product.wholesale_price
                                            ? formatMoney(
                                                product.wholesale_price,
                                            )
                                            : "Not set"
                                    }
                                />

                                <Detail
                                    label="Tax Rate"
                                    value={`${product.tax_rate}%`}
                                />
                            </div>
                        </section>

                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <h2 className="text-lg font-semibold text-slate-900">
                                Inventory
                            </h2>

                            <div className="mt-5 grid gap-5 md:grid-cols-3">
                                <Detail
                                    label="Track Stock"
                                    value={
                                        product.track_stock
                                            ? "Yes"
                                            : "No"
                                    }
                                />

                                <Detail
                                    label="Reorder Level"
                                    value={
                                        product.reorder_level
                                    }
                                />

                                <Detail
                                    label="Status"
                                    value={
                                        product.is_active
                                            ? "Active"
                                            : "Inactive"
                                    }
                                />
                            </div>
                        </section>

                        <section className="rounded-xl border border-slate-200 bg-white p-5">
                            <h2 className="text-lg font-semibold text-slate-900">
                                Description
                            </h2>

                            <p className="mt-3 text-sm leading-6 text-slate-600">
                                {product.description ||
                                    "No description provided."}
                            </p>
                        </section>
                    </div>
                )}
            </div>
        </AppLayout>
    );
}

function Detail({
    label,
    value,
}: {
    label: string;
    value: string;
}) {
    return (
        <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {label}
            </p>

            <p className="mt-1 text-sm font-medium text-slate-900">
                {value}
            </p>
        </div>
    );
}
