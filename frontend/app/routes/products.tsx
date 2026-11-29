import { useEffect, useState } from "react";
import { money } from "../lib/format";
import { useNavigate } from "react-router";
import AppLayout from "../components/layout/AppLayout";
import {
    productApi,
    type Product,
} from "../lib/api";
export default function Products() {
    const navigate = useNavigate();
    const [products, setProducts] = useState<Product[]>([]);
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState("all");

    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState("");

    const [selectedIds, setSelectedIds] = useState<number[]>([]);
    const [isUpdating, setIsUpdating] = useState(false);

    const [totalProducts, setTotalProducts] =
        useState(0);

    const [page, setPage] = useState(1);

    const [hasNextPage, setHasNextPage] =
        useState(false);

    const [hasPreviousPage, setHasPreviousPage] =
        useState(false);

    const pageSize = 20;

    useEffect(() => {
        const timer = window.setTimeout(
            async () => {
                try {
                    setIsLoading(true);
                    setError("");

                    const data =
                        await productApi.list({
                            search,
                            status:
                                statusFilter as
                                | "all"
                                | "active"
                                | "inactive",
                            page,
                            page_size: pageSize,
                        });

                    setProducts(data.results);
                    setTotalProducts(data.count);
                    setHasNextPage(
                        Boolean(data.next),
                    );
                    setHasPreviousPage(
                        Boolean(data.previous),
                    );
                } catch (err) {
                    console.error(err);

                    setError(
                        "Unable to load products.",
                    );
                } finally {
                    setIsLoading(false);
                }
            },
            300,
        );

        return () => {
            window.clearTimeout(timer);
        };
    }, [
        search,
        statusFilter,
        page,
    ]);

    function formatMoney(value: string | null) {
        return money(value);
    }

    function isSelected(id: number) {
        return selectedIds.includes(id);
    }

    function toggleSelection(id: number) {
        setSelectedIds((current) =>
            current.includes(id)
                ? current.filter((item) => item !== id)
                : [...current, id],
        );
    }

    function toggleAllVisible() {
        const visibleIds = products.map(
            (product) => product.id,
        );

        const allVisibleSelected =
            visibleIds.length > 0 &&
            visibleIds.every((id) =>
                selectedIds.includes(id),
            );

        if (allVisibleSelected) {
            setSelectedIds((current) =>
                current.filter(
                    (id) => !visibleIds.includes(id),
                ),
            );
        } else {
            setSelectedIds((current) => [
                ...new Set([
                    ...current,
                    ...visibleIds,
                ]),
            ]);
        }
    }

    async function updateSingleStatus(
        product: Product,
    ) {
        try {
            setIsUpdating(true);
            setError("");

            const updated = await productApi.setActive(
                product.id,
                !product.is_active,
            );

            setProducts((current) =>
                current.map((item) =>
                    item.id === updated.id
                        ? updated
                        : item,
                ),
            );
        } catch (err) {
            console.error(err);
            setError(
                "Unable to update product status.",
            );
        } finally {
            setIsUpdating(false);
        }
    }

    async function updateSelectedStatus(
        isActive: boolean,
    ) {
        if (selectedIds.length === 0) {
            return;
        }

        try {
            setIsUpdating(true);
            setError("");

            const updatedProducts =
                await Promise.all(
                    selectedIds.map((id) =>
                        productApi.setActive(
                            id,
                            isActive,
                        ),
                    ),
                );

            const updatedMap = new Map(
                updatedProducts.map(
                    (product) => [
                        product.id,
                        product,
                    ],
                ),
            );

            setProducts((current) =>
                current.map(
                    (product) =>
                        updatedMap.get(
                            product.id,
                        ) ?? product,
                ),
            );

            setSelectedIds([]);
        } catch (err) {
            console.error(err);
            setError(
                "Unable to update selected products.",
            );
        } finally {
            setIsUpdating(false);
        }
    }

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Products</h1>
                        <p>
                            Manage products, pricing, categories, brands,
                            units and stock settings.
                        </p>
                    </div>

                    <div className="flex gap-3">
                        <button
                            type="button"
                            onClick={() => navigate("/products/operations")}
                            className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
                        >
                            Advanced Tools
                        </button>

                        <button
                            type="button"
                            onClick={() => navigate("/products/settings")}
                            className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
                        >
                            Product Settings
                        </button>

                        <button
                            type="button"
                            onClick={() => navigate("/products/new")}
                            className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
                        >
                            + Add Product
                        </button>
                    </div>
                </div>

                <div className="mb-5 grid gap-4 md:grid-cols-3">
                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <p className="text-sm text-slate-500">
                            Total Products
                        </p>

                        <p className="mt-2 text-2xl font-bold text-slate-900">
                            {totalProducts}
                        </p>
                    </div>

                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <p className="text-sm text-slate-500">
                            Active
                        </p>

                        <p className="mt-2 text-2xl font-bold text-slate-900">
                            {
                                products.filter(
                                    (product) => product.is_active,
                                ).length
                            }
                        </p>
                    </div>

                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <p className="text-sm text-slate-500">
                            Stock Tracked
                        </p>

                        <p className="mt-2 text-2xl font-bold text-slate-900">
                            {
                                products.filter(
                                    (product) => product.track_stock,
                                ).length
                            }
                        </p>
                    </div>
                </div>

                <section className="rounded-xl border border-slate-200 bg-white">
                    <div className="flex flex-col gap-4 border-b border-slate-200 p-4 md:flex-row md:items-center md:justify-between">
                        <div className="w-full md:max-w-md">
                            <input
                                type="search"
                                value={search}
                                onChange={(event) => {
                                    setSearch(event.target.value);
                                    setPage(1);
                                }}
                                placeholder="Search name, SKU, barcode, category or brand..."
                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-500"
                            />
                        </div>

                        <select
                            value={statusFilter}
                            onChange={(event) => {
                                setStatusFilter(
                                    event.target.value,
                                );

                                setPage(1);
                            }}
                            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none"
                        >
                            <option value="all">
                                All Statuses
                            </option>

                            <option value="active">
                                Active
                            </option>

                            <option value="inactive">
                                Inactive
                            </option>
                        </select>
                    </div>

                    {selectedIds.length > 0 && (
                        <div className="flex flex-col gap-3 border-b border-slate-200 bg-slate-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                            <p className="text-sm font-medium text-slate-700">
                                {selectedIds.length} product
                                {selectedIds.length === 1
                                    ? ""
                                    : "s"}{" "}
                                selected
                            </p>

                            <div className="flex flex-wrap gap-2">
                                <button
                                    type="button"
                                    disabled={isUpdating}
                                    onClick={() =>
                                        void updateSelectedStatus(
                                            true,
                                        )
                                    }
                                    className="rounded-lg border border-emerald-300 bg-white px-3 py-2 text-sm font-semibold text-emerald-700 disabled:opacity-50"
                                >
                                    Activate
                                </button>

                                <button
                                    type="button"
                                    disabled={isUpdating}
                                    onClick={() =>
                                        void updateSelectedStatus(
                                            false,
                                        )
                                    }
                                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 disabled:opacity-50"
                                >
                                    Deactivate
                                </button>

                                <button
                                    type="button"
                                    disabled={isUpdating}
                                    onClick={() =>
                                        setSelectedIds([])
                                    }
                                    className="rounded-lg px-3 py-2 text-sm font-medium text-slate-500 hover:bg-slate-200"
                                >
                                    Clear
                                </button>
                            </div>
                        </div>
                    )}

                    {isLoading && (
                        <div className="p-10 text-center">
                            <div className="mx-auto mb-3 h-7 w-7 animate-spin rounded-full border-4 border-slate-200 border-t-slate-900" />

                            <p className="text-sm text-slate-500">
                                Loading products...
                            </p>
                        </div>
                    )}

                    {!isLoading && error && (
                        <div className="p-10 text-center">
                            <h3 className="font-semibold text-slate-900">
                                Products could not be loaded
                            </h3>

                            <p className="mt-1 text-sm text-red-600">
                                {error}
                            </p>
                        </div>
                    )}

                    {!isLoading &&
                        !error &&
                        products.length === 0 && (
                            <div className="p-12 text-center">
                                <h3 className="font-semibold text-slate-900">
                                    No products found
                                </h3>

                                <p className="mt-1 text-sm text-slate-500">
                                    {totalProducts === 0
                                        ? "Create your first product to get started."
                                        : "Try changing your search or filter."}
                                </p>
                            </div>
                        )}

                    {!isLoading &&
                        !error &&
                        products.length > 0 && (
                            <><div className="space-y-3 p-3 md:hidden">{products.map((product) => <article key={product.id} className="rounded-xl border border-slate-200 bg-white p-4"><div className="flex items-start gap-3">{product.images?.[0]?.image_url && <img src={product.images[0].image_url} alt="" className="size-14 rounded-lg object-cover" />}<div className="min-w-0 flex-1"><h3 className="font-semibold text-slate-900">{product.name}</h3><p className="text-sm text-slate-500">{product.sku || "No SKU"} · {product.category_name || "Uncategorized"}</p></div><input type="checkbox" aria-label={`Select ${product.name}`} checked={isSelected(product.id)} onChange={() => toggleSelection(product.id)} className="mt-1 size-4" /></div><div className="mt-3 grid grid-cols-2 gap-3 text-sm"><div><span className="text-slate-500">Cost</span><p className="font-medium">{money(product.cost_price)}</p></div><div><span className="text-slate-500">Selling</span><p className="font-semibold">{money(product.selling_price)}</p></div><div><span className="text-slate-500">Status</span><p>{product.is_active ? "Active" : "Inactive"}</p></div></div><div className="mt-3 flex flex-wrap gap-2"><button type="button" onClick={() => navigate(`/products/${product.id}`)} className="min-h-10 rounded-lg border px-3 text-sm">View</button><button type="button" onClick={() => navigate(`/products/${product.id}/edit`)} className="min-h-10 rounded-lg border px-3 text-sm">Edit</button><button type="button" disabled={isUpdating} onClick={() => void updateSingleStatus(product)} className="min-h-10 rounded-lg px-3 text-sm text-amber-700">{product.is_active ? "Deactivate" : "Activate"}</button></div></article>)}</div>
                            <div className="hidden overflow-x-auto md:block">
                                <table className="min-w-full divide-y divide-slate-200">
                                    <thead className="bg-slate-50">
                                        <tr>
                                            <th className="w-12 px-4 py-3 text-left">
                                                <input
                                                    type="checkbox"
                                                    aria-label="Select all visible products"
                                                    checked={
                                                        products.length > 0 &&
                                                        products.every(
                                                            (product) =>
                                                                selectedIds.includes(
                                                                    product.id,
                                                                ),
                                                        )
                                                    }
                                                    onChange={toggleAllVisible}
                                                    className="h-4 w-4 rounded border-slate-300"
                                                />
                                            </th>

                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Product
                                            </th>

                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                SKU / Barcode
                                            </th>

                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Category
                                            </th>

                                            <th className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Unit
                                            </th>

                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Cost
                                            </th>

                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Selling
                                            </th>

                                            <th className="px-4 py-3 text-center text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Status
                                            </th>

                                            <th className="px-4 py-3 text-right text-xs font-semibold uppercase tracking-wide text-slate-500">
                                                Actions
                                            </th>
                                        </tr>
                                    </thead>

                                    <tbody className="divide-y divide-slate-100 bg-white">
                                        {products.map(
                                            (product) => (
                                                <tr
                                                    key={product.id}
                                                    className="transition hover:bg-slate-50"
                                                >
                                                    <td className="px-4 py-4">
                                                        <input
                                                            type="checkbox"
                                                            aria-label={`Select ${product.name}`}
                                                            checked={isSelected(
                                                                product.id,
                                                            )}
                                                            onChange={() =>
                                                                toggleSelection(
                                                                    product.id,
                                                                )
                                                            }
                                                            className="h-4 w-4 rounded border-slate-300"
                                                        />
                                                    </td>

                                                    <td className="px-4 py-4">
                                                        <div className="flex min-w-[220px] items-center gap-3">
                                                            {product.images?.[0]?.image_url ? (
                                                                <img
                                                                    src={product.images[0].image_url}
                                                                    alt={product.name}
                                                                    onClick={() =>
                                                                        navigate(`/products/${product.id}`)
                                                                    }
                                                                    className="h-12 w-12 shrink-0 cursor-pointer rounded-lg border border-slate-200 bg-slate-50 object-cover transition hover:opacity-80"
                                                                />
                                                            ) : (
                                                                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-xs font-bold text-slate-500">
                                                                    {product.name
                                                                        .trim()
                                                                        .charAt(0)
                                                                        .toUpperCase() || "P"}
                                                                </div>
                                                            )}

                                                            <div className="min-w-0">
                                                                <p className="truncate font-semibold text-slate-900">
                                                                    {product.name}
                                                                </p>

                                                                <p className="mt-1 truncate text-xs text-slate-500">
                                                                    {product.brand_name || "No brand"}
                                                                </p>
                                                            </div>
                                                        </div>
                                                    </td>

                                                    <td className="px-4 py-4">
                                                        <p className="text-sm font-medium text-slate-700">
                                                            {product.sku}
                                                        </p>

                                                        <p className="mt-1 text-xs text-slate-500">
                                                            {product.barcode ||
                                                                "No barcode"}
                                                        </p>
                                                    </td>

                                                    <td className="px-4 py-4 text-sm text-slate-700">
                                                        {
                                                            product.category_name
                                                        }
                                                    </td>

                                                    <td className="px-4 py-4">
                                                        <p className="text-sm text-slate-700">
                                                            {
                                                                product.unit_name
                                                            }
                                                        </p>

                                                        <p className="text-xs text-slate-500">
                                                            {
                                                                product.unit_abbreviation
                                                            }
                                                        </p>
                                                    </td>

                                                    <td className="px-4 py-4 text-right text-sm text-slate-700">
                                                        {formatMoney(
                                                            product.cost_price,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-4 text-right text-sm font-semibold text-slate-900">
                                                        {formatMoney(
                                                            product.selling_price,
                                                        )}
                                                    </td>

                                                    <td className="px-4 py-4 text-center">
                                                        <span
                                                            className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${product.is_active
                                                                ? "bg-emerald-50 text-emerald-700"
                                                                : "bg-slate-100 text-slate-600"
                                                                }`}
                                                        >
                                                            {product.is_active
                                                                ? "Active"
                                                                : "Inactive"}
                                                        </span>
                                                    </td>

                                                    <td className="px-4 py-4 text-right">
                                                        <button
                                                            type="button"
                                                            onClick={() =>
                                                                navigate(
                                                                    `/products/${product.id}`,
                                                                )
                                                            }
                                                            className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
                                                        >
                                                            View
                                                        </button>

                                                        <button
                                                            type="button"
                                                            onClick={() =>
                                                                navigate(
                                                                    `/products/${product.id}/edit`,
                                                                )
                                                            }
                                                            className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
                                                        >
                                                            Edit
                                                        </button>

                                                        <button
                                                            type="button"
                                                            disabled={isUpdating}
                                                            onClick={() =>
                                                                void updateSingleStatus(
                                                                    product,
                                                                )
                                                            }
                                                            className={`rounded-md px-3 py-1.5 text-sm font-medium transition disabled:opacity-50 ${product.is_active
                                                                ? "text-amber-700 hover:bg-amber-50"
                                                                : "text-emerald-700 hover:bg-emerald-50"
                                                                }`}
                                                        >
                                                            {product.is_active
                                                                ? "Deactivate"
                                                                : "Activate"}
                                                        </button>
                                                    </td>
                                                </tr>
                                            ),
                                        )}
                                    </tbody>
                                </table>
                            </div></>
                        )}

                    {!isLoading && !error && (
                        <div className="flex flex-col gap-3 border-t border-slate-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                            <p className="text-sm text-slate-500">
                                Page {page} · Showing{" "}
                                {products.length} of{" "}
                                {totalProducts} products
                            </p>

                            <div className="flex gap-2">
                                <button
                                    type="button"
                                    disabled={
                                        !hasPreviousPage ||
                                        isLoading
                                    }
                                    onClick={() =>
                                        setPage((current) =>
                                            Math.max(
                                                1,
                                                current - 1,
                                            ),
                                        )
                                    }
                                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                                >
                                    Previous
                                </button>

                                <button
                                    type="button"
                                    disabled={
                                        !hasNextPage ||
                                        isLoading
                                    }
                                    onClick={() =>
                                        setPage(
                                            (current) =>
                                                current + 1,
                                        )
                                    }
                                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                                >
                                    Next
                                </button>
                            </div>
                        </div>
                    )}
                </section>
            </div>
        </AppLayout>
    );
}
