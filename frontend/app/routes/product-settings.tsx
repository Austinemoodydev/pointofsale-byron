import {
    useEffect,
    useState,
    type FormEvent,
} from "react";

import AppLayout from "../components/layout/AppLayout";

import {
    brandApi,
    categoryApi,
    unitApi,
    variantTypeApi,
    variantValueApi,
    type Brand,
    type Category,
    type Unit,
    type VariantType,
    type VariantValue,
} from "../lib/api";

type Tab =
    | "categories"
    | "brands"
    | "units"
    | "variants";

export default function ProductSettings() {
    const [tab, setTab] = useState<Tab>("categories");

    const [categories, setCategories] = useState<Category[]>([]);
    const [brands, setBrands] = useState<Brand[]>([]);
    const [units, setUnits] = useState<Unit[]>([]);
    const [variantTypes, setVariantTypes] =
        useState<VariantType[]>([]);
    const [variantValues, setVariantValues] =
        useState<VariantValue[]>([]);

    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");

    async function loadData() {
        try {
            setIsLoading(true);
            setError("");

            const [
                categoryData,
                brandData,
                unitData,
                variantTypeData,
                variantValueData,
            ] = await Promise.all([
                categoryApi.list(),
                brandApi.list(),
                unitApi.list(),
                variantTypeApi.list(),
                variantValueApi.list(),
            ]);

            setCategories(categoryData);
            setBrands(brandData);
            setUnits(unitData);
            setVariantTypes(variantTypeData);
            setVariantValues(variantValueData);
        } catch (err) {
            console.error(err);
            setError("Unable to load product settings.");
        } finally {
            setIsLoading(false);
        }
    }

    useEffect(() => {
        void loadData();
    }, []);

    return (
        <AppLayout>
            <div className="dashboard-page">
                <div className="dashboard-header">
                    <div>
                        <h1>Product Settings</h1>
                        <p>
                            Manage categories, brands, units and product variants.
                        </p>
                    </div>
                </div>

                {error && (
                    <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                        {error}
                    </div>
                )}

                {success && (
                    <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                        {success}
                    </div>
                )}

                <div className="mb-5 flex flex-wrap gap-2">
                    <TabButton
                        active={tab === "categories"}
                        onClick={() => setTab("categories")}
                    >
                        Categories
                    </TabButton>

                    <TabButton
                        active={tab === "brands"}
                        onClick={() => setTab("brands")}
                    >
                        Brands
                    </TabButton>

                    <TabButton
                        active={tab === "units"}
                        onClick={() => setTab("units")}
                    >
                        Units
                    </TabButton>

                    <TabButton
                        active={tab === "variants"}
                        onClick={() => setTab("variants")}
                    >
                        Variants
                    </TabButton>
                </div>

                {isLoading ? (
                    <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
                        Loading...
                    </div>
                ) : (
                    <>
                        {tab === "categories" && (
                            <CategorySection
                                items={categories}
                                onRefresh={loadData}
                                onSuccess={setSuccess}
                                onError={setError}
                            />
                        )}

                        {tab === "brands" && (
                            <BrandSection
                                items={brands}
                                onRefresh={loadData}
                                onSuccess={setSuccess}
                                onError={setError}
                            />
                        )}

                        {tab === "units" && (
                            <UnitSection
                                items={units}
                                onRefresh={loadData}
                                onSuccess={setSuccess}
                                onError={setError}
                            />
                        )}

                        {tab === "variants" && (
                            <VariantSection
                                types={variantTypes}
                                values={variantValues}
                                onRefresh={loadData}
                                onSuccess={setSuccess}
                                onError={setError}
                            />
                        )}
                    </>
                )}
            </div>
        </AppLayout>
    );
}

function TabButton({
    active,
    children,
    onClick,
}: {
    active: boolean;
    children: React.ReactNode;
    onClick: () => void;
}) {
    return (
        <button
            type="button"
            onClick={onClick}
            className={`rounded-lg px-4 py-2 text-sm font-semibold ${active
                ? "bg-slate-900 text-white"
                : "border border-slate-300 bg-white text-slate-700"
                }`}
        >
            {children}
        </button>
    );
}

function CategorySection({
    items,
    onRefresh,
    onSuccess,
    onError,
}: {
    items: Category[];
    onRefresh: () => Promise<void>;
    onSuccess: (message: string) => void;
    onError: (message: string) => void;
}) {
    const [editing, setEditing] = useState<Category | null>(null);
    const [name, setName] = useState("");
    const [description, setDescription] = useState("");
    const [isActive, setIsActive] = useState(true);
    const [saving, setSaving] = useState(false);

    function reset() {
        setEditing(null);
        setName("");
        setDescription("");
        setIsActive(true);
    }

    function startEdit(item: Category) {
        setEditing(item);
        setName(item.name);
        setDescription(item.description || "");
        setIsActive(item.is_active);
    }

    async function submit(event: FormEvent) {
        event.preventDefault();

        if (!name.trim()) {
            onError("Category name is required.");
            return;
        }

        try {
            setSaving(true);
            onError("");
            onSuccess("");

            const payload = {
                name: name.trim(),
                description: description.trim() || null,
                is_active: isActive,
            };

            if (editing) {
                await categoryApi.update(editing.id, payload);
                onSuccess("Category updated successfully.");
            } else {
                await categoryApi.create(payload);
                onSuccess("Category created successfully.");
            }

            reset();
            await onRefresh();
        } catch (err) {
            console.error(err);
            onError("Unable to save category.");
        } finally {
            setSaving(false);
        }
    }

    return (
        <ManagerLayout
            title="Categories"
            form={
                <form onSubmit={submit} className="space-y-4">
                    <TextField
                        label="Category Name"
                        value={name}
                        onChange={setName}
                    />

                    <TextArea
                        label="Description"
                        value={description}
                        onChange={setDescription}
                    />

                    <ActiveCheckbox
                        checked={isActive}
                        onChange={setIsActive}
                    />

                    <FormActions
                        editing={Boolean(editing)}
                        saving={saving}
                        onCancel={reset}
                    />
                </form>
            }
            table={
                <SimpleTable
                    headers={["Name", "Status", "Actions"]}
                    rows={items.map((item) => [
                        item.name,
                        item.is_active ? "Active" : "Inactive",
                        <EditButton
                            key={item.id}
                            onClick={() => startEdit(item)}
                        />,
                    ])}
                />
            }
        />
    );
}

function BrandSection({
    items,
    onRefresh,
    onSuccess,
    onError,
}: {
    items: Brand[];
    onRefresh: () => Promise<void>;
    onSuccess: (message: string) => void;
    onError: (message: string) => void;
}) {
    const [editing, setEditing] = useState<Brand | null>(null);
    const [name, setName] = useState("");
    const [description, setDescription] = useState("");
    const [isActive, setIsActive] = useState(true);
    const [saving, setSaving] = useState(false);

    function reset() {
        setEditing(null);
        setName("");
        setDescription("");
        setIsActive(true);
    }

    function startEdit(item: Brand) {
        setEditing(item);
        setName(item.name);
        setDescription(item.description || "");
        setIsActive(item.is_active);
    }

    async function submit(event: FormEvent) {
        event.preventDefault();

        if (!name.trim()) {
            onError("Brand name is required.");
            return;
        }

        try {
            setSaving(true);
            onError("");
            onSuccess("");

            const payload = {
                name: name.trim(),
                description: description.trim() || null,
                is_active: isActive,
            };

            if (editing) {
                await brandApi.update(editing.id, payload);
                onSuccess("Brand updated successfully.");
            } else {
                await brandApi.create(payload);
                onSuccess("Brand created successfully.");
            }

            reset();
            await onRefresh();
        } catch (err) {
            console.error(err);
            onError("Unable to save brand.");
        } finally {
            setSaving(false);
        }
    }

    return (
        <ManagerLayout
            title="Brands"
            form={
                <form onSubmit={submit} className="space-y-4">
                    <TextField
                        label="Brand Name"
                        value={name}
                        onChange={setName}
                    />

                    <TextArea
                        label="Description"
                        value={description}
                        onChange={setDescription}
                    />

                    <ActiveCheckbox
                        checked={isActive}
                        onChange={setIsActive}
                    />

                    <FormActions
                        editing={Boolean(editing)}
                        saving={saving}
                        onCancel={reset}
                    />
                </form>
            }
            table={
                <SimpleTable
                    headers={["Name", "Status", "Actions"]}
                    rows={items.map((item) => [
                        item.name,
                        item.is_active ? "Active" : "Inactive",
                        <EditButton
                            key={item.id}
                            onClick={() => startEdit(item)}
                        />,
                    ])}
                />
            }
        />
    );
}

function UnitSection({
    items,
    onRefresh,
    onSuccess,
    onError,
}: {
    items: Unit[];
    onRefresh: () => Promise<void>;
    onSuccess: (message: string) => void;
    onError: (message: string) => void;
}) {
    const [editing, setEditing] = useState<Unit | null>(null);
    const [name, setName] = useState("");
    const [abbreviation, setAbbreviation] = useState("");
    const [isActive, setIsActive] = useState(true);
    const [saving, setSaving] = useState(false);

    function reset() {
        setEditing(null);
        setName("");
        setAbbreviation("");
        setIsActive(true);
    }

    function startEdit(item: Unit) {
        setEditing(item);
        setName(item.name);
        setAbbreviation(item.abbreviation);
        setIsActive(item.is_active);
    }

    async function submit(event: FormEvent) {
        event.preventDefault();

        if (!name.trim()) {
            onError("Unit name is required.");
            return;
        }

        if (!abbreviation.trim()) {
            onError("Unit abbreviation is required.");
            return;
        }

        try {
            setSaving(true);
            onError("");
            onSuccess("");

            const payload = {
                name: name.trim(),
                abbreviation: abbreviation.trim(),
                is_active: isActive,
            };

            if (editing) {
                await unitApi.update(editing.id, payload);
                onSuccess("Unit updated successfully.");
            } else {
                await unitApi.create(payload);
                onSuccess("Unit created successfully.");
            }

            reset();
            await onRefresh();
        } catch (err) {
            console.error(err);
            onError("Unable to save unit.");
        } finally {
            setSaving(false);
        }
    }

    return (
        <ManagerLayout
            title="Units"
            form={
                <form onSubmit={submit} className="space-y-4">
                    <TextField
                        label="Unit Name"
                        value={name}
                        onChange={setName}
                    />

                    <TextField
                        label="Abbreviation"
                        value={abbreviation}
                        onChange={setAbbreviation}
                    />

                    <ActiveCheckbox
                        checked={isActive}
                        onChange={setIsActive}
                    />

                    <FormActions
                        editing={Boolean(editing)}
                        saving={saving}
                        onCancel={reset}
                    />
                </form>
            }
            table={
                <SimpleTable
                    headers={[
                        "Name",
                        "Abbreviation",
                        "Status",
                        "Actions",
                    ]}
                    rows={items.map((item) => [
                        item.name,
                        item.abbreviation,
                        item.is_active ? "Active" : "Inactive",
                        <EditButton
                            key={item.id}
                            onClick={() => startEdit(item)}
                        />,
                    ])}
                />
            }
        />
    );
}

function VariantSection({
    types,
    values,
    onRefresh,
    onSuccess,
    onError,
}: {
    types: VariantType[];
    values: VariantValue[];
    onRefresh: () => Promise<void>;
    onSuccess: (message: string) => void;
    onError: (message: string) => void;
}) {
    const [editingType, setEditingType] =
        useState<VariantType | null>(null);
    const [typeName, setTypeName] = useState("");
    const [typeActive, setTypeActive] = useState(true);
    const [savingType, setSavingType] = useState(false);

    const [editingValue, setEditingValue] =
        useState<VariantValue | null>(null);
    const [valueType, setValueType] = useState("");
    const [valueName, setValueName] = useState("");
    const [valueActive, setValueActive] = useState(true);
    const [savingValue, setSavingValue] = useState(false);

    function resetType() {
        setEditingType(null);
        setTypeName("");
        setTypeActive(true);
    }

    function resetValue() {
        setEditingValue(null);
        setValueType("");
        setValueName("");
        setValueActive(true);
    }

    function startEditType(item: VariantType) {
        setEditingType(item);
        setTypeName(item.name);
        setTypeActive(item.is_active);
    }

    function startEditValue(item: VariantValue) {
        setEditingValue(item);
        setValueType(String(item.variant_type));
        setValueName(item.name);
        setValueActive(item.is_active);
    }

    async function submitType(event: FormEvent) {
        event.preventDefault();

        if (!typeName.trim()) {
            onError("Variant type name is required.");
            return;
        }

        try {
            setSavingType(true);
            onError("");
            onSuccess("");

            const payload = {
                name: typeName.trim(),
                is_active: typeActive,
            };

            if (editingType) {
                await variantTypeApi.update(editingType.id, payload);
                onSuccess("Variant type updated successfully.");
            } else {
                await variantTypeApi.create(payload);
                onSuccess("Variant type created successfully.");
            }

            resetType();
            await onRefresh();
        } catch (err) {
            console.error(err);
            onError("Unable to save variant type.");
        } finally {
            setSavingType(false);
        }
    }

    async function submitValue(event: FormEvent) {
        event.preventDefault();

        if (!valueType) {
            onError("Select a variant type.");
            return;
        }

        if (!valueName.trim()) {
            onError("Variant value name is required.");
            return;
        }

        try {
            setSavingValue(true);
            onError("");
            onSuccess("");

            const payload = {
                variant_type: Number(valueType),
                name: valueName.trim(),
                is_active: valueActive,
            };

            if (editingValue) {
                await variantValueApi.update(editingValue.id, payload);
                onSuccess("Variant value updated successfully.");
            } else {
                await variantValueApi.create(payload);
                onSuccess("Variant value created successfully.");
            }

            resetValue();
            await onRefresh();
        } catch (err) {
            console.error(err);
            onError("Unable to save variant value.");
        } finally {
            setSavingValue(false);
        }
    }

    return (
        <div className="space-y-6">
            <div className="grid gap-6 lg:grid-cols-2">
                <section className="rounded-xl border border-slate-200 bg-white p-5">
                    <h2 className="text-lg font-semibold text-slate-900">
                        Variant Types
                    </h2>

                    <p className="mt-1 text-sm text-slate-500">
                        Create groups such as Size, Color, Pack Size or Flavour.
                    </p>

                    <form onSubmit={submitType} className="mt-5 space-y-4">
                        <TextField
                            label="Variant Type"
                            value={typeName}
                            onChange={setTypeName}
                        />

                        <ActiveCheckbox
                            checked={typeActive}
                            onChange={setTypeActive}
                        />

                        <FormActions
                            editing={Boolean(editingType)}
                            saving={savingType}
                            onCancel={resetType}
                        />
                    </form>
                </section>

                <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                    <SimpleTable
                        headers={["Type", "Status", "Actions"]}
                        rows={types.map((item) => [
                            item.name,
                            item.is_active ? "Active" : "Inactive",
                            <EditButton
                                key={item.id}
                                onClick={() => startEditType(item)}
                            />,
                        ])}
                    />
                </section>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
                <section className="rounded-xl border border-slate-200 bg-white p-5">
                    <h2 className="text-lg font-semibold text-slate-900">
                        Variant Values
                    </h2>

                    <p className="mt-1 text-sm text-slate-500">
                        Add values under each variant type.
                    </p>

                    <form onSubmit={submitValue} className="mt-5 space-y-4">
                        <div>
                            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                                Variant Type
                            </label>

                            <select
                                value={valueType}
                                onChange={(event) =>
                                    setValueType(event.target.value)
                                }
                                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
                            >
                                <option value="">Select type</option>

                                {types
                                    .filter(
                                        (item) =>
                                            item.is_active ||
                                            item.id === editingValue?.variant_type,
                                    )
                                    .map((item) => (
                                        <option key={item.id} value={item.id}>
                                            {item.name}
                                        </option>
                                    ))}
                            </select>
                        </div>

                        <TextField
                            label="Value"
                            value={valueName}
                            onChange={setValueName}
                        />

                        <ActiveCheckbox
                            checked={valueActive}
                            onChange={setValueActive}
                        />

                        <FormActions
                            editing={Boolean(editingValue)}
                            saving={savingValue}
                            onCancel={resetValue}
                        />
                    </form>
                </section>

                <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                    <SimpleTable
                        headers={["Type", "Value", "Status", "Actions"]}
                        rows={values.map((item) => [
                            item.variant_type_name,
                            item.name,
                            item.is_active ? "Active" : "Inactive",
                            <EditButton
                                key={item.id}
                                onClick={() => startEditValue(item)}
                            />,
                        ])}
                    />
                </section>
            </div>
        </div>
    );
}

function ManagerLayout({
    title,
    form,
    table,
}: {
    title: string;
    form: React.ReactNode;
    table: React.ReactNode;
}) {
    return (
        <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
            <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="mb-5 text-lg font-semibold text-slate-900">
                    {title}
                </h2>

                {form}
            </section>

            <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                {table}
            </section>
        </div>
    );
}

function TextField({
    label,
    value,
    onChange,
}: {
    label: string;
    value: string;
    onChange: (value: string) => void;
}) {
    return (
        <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                {label}
            </label>

            <input
                value={value}
                onChange={(event) => onChange(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
            />
        </div>
    );
}

function TextArea({
    label,
    value,
    onChange,
}: {
    label: string;
    value: string;
    onChange: (value: string) => void;
}) {
    return (
        <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
                {label}
            </label>

            <textarea
                rows={3}
                value={value}
                onChange={(event) => onChange(event.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-slate-900"
            />
        </div>
    );
}

function ActiveCheckbox({
    checked,
    onChange,
}: {
    checked: boolean;
    onChange: (value: boolean) => void;
}) {
    return (
        <label className="flex items-center gap-3 text-sm text-slate-700">
            <input
                type="checkbox"
                checked={checked}
                onChange={(event) => onChange(event.target.checked)}
            />

            Active
        </label>
    );
}

function FormActions({
    editing,
    saving,
    onCancel,
}: {
    editing: boolean;
    saving: boolean;
    onCancel: () => void;
}) {
    return (
        <div className="flex gap-2">
            <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
            >
                {saving
                    ? "Saving..."
                    : editing
                        ? "Update"
                        : "Create"}
            </button>

            {editing && (
                <button
                    type="button"
                    onClick={onCancel}
                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700"
                >
                    Cancel
                </button>
            )}
        </div>
    );
}

function EditButton({
    onClick,
}: {
    onClick: () => void;
}) {
    return (
        <button
            type="button"
            onClick={onClick}
            className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
        >
            Edit
        </button>
    );
}

function SimpleTable({
    headers,
    rows,
}: {
    headers: string[];
    rows: React.ReactNode[][];
}) {
    return (
        <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
                <thead className="bg-slate-50">
                    <tr>
                        {headers.map((header) => (
                            <th
                                key={header}
                                className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-slate-500"
                            >
                                {header}
                            </th>
                        ))}
                    </tr>
                </thead>

                <tbody className="divide-y divide-slate-100">
                    {rows.map((row, rowIndex) => (
                        <tr key={rowIndex}>
                            {row.map((cell, cellIndex) => (
                                <td
                                    key={cellIndex}
                                    className="px-4 py-3 text-sm text-slate-700"
                                >
                                    {cell}
                                </td>
                            ))}
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
