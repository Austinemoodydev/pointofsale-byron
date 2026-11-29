const DB_NAME = "dukaos-pos";
const DB_VERSION = 1;
const PRODUCT_STORE = "products";
const CART_STORE = "cart";
const SALE_QUEUE_STORE = "sale_queue";

export interface OfflineProductRecord { key: string; businessId: number; branchId: number; product: unknown; cachedAt: string; }
export interface OfflineCartRecord { key: string; businessId: number; branchId: number; cashierId: number; cart: unknown[]; customerId: number | null; salespersonId: number | null; updatedAt: string; }
export type OfflineSaleStatus = "pending" | "syncing" | "synced" | "failed" | "review" | "rejected";
export interface OfflineQueuedSale {
    offlineId: string; businessId: number; branchId: number; cashierId: number; shiftId: number; saleNumber: string;
    customerId: number | null; salespersonId: number | null;
    items: { productId: number; variantId: number | null; quantity: string; expectedUnitPrice: string }[];
    discounts: { productId: number; variantId: number | null; amount: string }[];
    payment: { paymentMethod: "cash"; amountReceived: string };
    loyaltyPointsToRedeem: number;
    expectedLoyaltyValue: string;
    expectedSubtotal: string; expectedDiscount: string; expectedTax: string; expectedTotal: string;
    createdAt: string; status: OfflineSaleStatus; attempts: number; lastError: string; serverSaleId: number | null; reviewId?: number | null;
}

function openDatabase(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
        const request = indexedDB.open(DB_NAME, DB_VERSION);
        request.onupgradeneeded = () => {
            const db = request.result;
            if (!db.objectStoreNames.contains(PRODUCT_STORE)) db.createObjectStore(PRODUCT_STORE, { keyPath: "key" });
            if (!db.objectStoreNames.contains(CART_STORE)) db.createObjectStore(CART_STORE, { keyPath: "key" });
            if (!db.objectStoreNames.contains(SALE_QUEUE_STORE)) {
                const store = db.createObjectStore(SALE_QUEUE_STORE, { keyPath: "offlineId" });
                store.createIndex("status", "status", { unique: false });
                store.createIndex("createdAt", "createdAt", { unique: false });
            }
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}

async function putRecord<T>(storeName: string, value: T): Promise<void> {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, "readwrite"); tx.objectStore(storeName).put(value);
        tx.oncomplete = () => { db.close(); resolve(); }; tx.onerror = () => { const error = tx.error; db.close(); reject(error); };
    });
}
async function getRecord<T>(storeName: string, key: IDBValidKey): Promise<T | null> {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, "readonly"); const request = tx.objectStore(storeName).get(key);
        request.onsuccess = () => { resolve((request.result as T) ?? null); db.close(); };
        request.onerror = () => { const error = request.error; db.close(); reject(error); };
    });
}
async function deleteRecord(storeName: string, key: IDBValidKey): Promise<void> {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
        const tx = db.transaction(storeName, "readwrite"); tx.objectStore(storeName).delete(key);
        tx.oncomplete = () => { db.close(); resolve(); }; tx.onerror = () => { const error = tx.error; db.close(); reject(error); };
    });
}
export const queueOfflineSale = (sale: OfflineQueuedSale) => putRecord(SALE_QUEUE_STORE, sale);
export const updateOfflineSale = (sale: OfflineQueuedSale) => putRecord(SALE_QUEUE_STORE, sale);
export const getOfflineSale = (offlineId: string) => getRecord<OfflineQueuedSale>(SALE_QUEUE_STORE, offlineId);
export async function getOfflineSales(): Promise<OfflineQueuedSale[]> {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
        const tx = db.transaction(SALE_QUEUE_STORE, "readonly"); const request = tx.objectStore(SALE_QUEUE_STORE).getAll();
        request.onsuccess = () => { resolve((request.result as OfflineQueuedSale[]).sort((a, b) => a.createdAt.localeCompare(b.createdAt))); db.close(); };
        request.onerror = () => { const error = request.error; db.close(); reject(error); };
    });
}
export const deleteOfflineSale = (offlineId: string) => deleteRecord(SALE_QUEUE_STORE, offlineId);
export async function cacheProducts({ businessId, branchId, products }: { businessId: number; branchId: number; products: unknown[] }) {
    await putRecord<OfflineProductRecord>(PRODUCT_STORE, { key: `${businessId}:${branchId}`, businessId, branchId, product: products, cachedAt: new Date().toISOString() });
}
export async function getCachedProducts(businessId: number, branchId: number): Promise<unknown[]> {
    const record = await getRecord<OfflineProductRecord>(PRODUCT_STORE, `${businessId}:${branchId}`); return record && Array.isArray(record.product) ? record.product : [];
}
export const saveOfflineCart = (cart: OfflineCartRecord) => putRecord(CART_STORE, cart);
export const getOfflineCart = (key: string) => getRecord<OfflineCartRecord>(CART_STORE, key);
export const clearOfflineCart = (key: string) => deleteRecord(CART_STORE, key);
