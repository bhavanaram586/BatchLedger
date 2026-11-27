/**
 * IndexedDB Offline Order Outbox & Idempotent Sync Engine.
 *
 * Why this is designed this way:
 * Salesmen visit rural shops with intermittent 3G coverage. Orders are persisted
 * in IndexedDB with a client-generated `client_uuid` before hitting the network;
 * on reconnect (or manual sync), `syncOutbox` replays them FIFO against the
 * idempotent `/api/sales/orders` endpoint so retries never create duplicates.
 */

export interface QueuedOrderPayload {
  client_uuid: string;
  customer_id: number;
  customer_name: string;
  order_date: string;
  notes: string;
  lines: { sku_id: number; ordered_qty: string }[];
  queued_at: string;
  last_error?: string;
}

export interface OutboxStore {
  getAll(): Promise<QueuedOrderPayload[]>;
  put(item: QueuedOrderPayload): Promise<void>;
  remove(clientUuid: string): Promise<void>;
}

const DB_NAME = "batchledger_offline";
const DB_VERSION = 1;
const STORE_NAME = "order_outbox";

export class IndexedDBOutboxStore implements OutboxStore {
  private openDb(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
      const req = window.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: "client_uuid" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  async getAll(): Promise<QueuedOrderPayload[]> {
    const db = await this.openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readonly");
      const req = tx.objectStore(STORE_NAME).getAll();
      req.onsuccess = () => {
        const rows = (req.result as QueuedOrderPayload[]).sort((a, b) =>
          a.queued_at.localeCompare(b.queued_at)
        );
        resolve(rows);
      };
      req.onerror = () => reject(req.error);
    });
  }

  async put(item: QueuedOrderPayload): Promise<void> {
    const db = await this.openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).put(item);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  async remove(clientUuid: string): Promise<void> {
    const db = await this.openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, "readwrite");
      tx.objectStore(STORE_NAME).delete(clientUuid);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }
}

export class MemoryOutboxStore implements OutboxStore {
  private items = new Map<string, QueuedOrderPayload>();

  async getAll(): Promise<QueuedOrderPayload[]> {
    return Array.from(this.items.values()).sort((a, b) =>
      a.queued_at.localeCompare(b.queued_at)
    );
  }

  async put(item: QueuedOrderPayload): Promise<void> {
    this.items.set(item.client_uuid, { ...item });
  }

  async remove(clientUuid: string): Promise<void> {
    this.items.delete(clientUuid);
  }
}

export class NetworkUnavailableError extends Error {
  constructor(message = "Network unavailable") {
    super(message);
    this.name = "NetworkUnavailableError";
  }
}

export function createClientUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `ord-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export interface SyncResult {
  synced: number;
  remaining: number;
  failed: number;
}

export class OutboxEngine {
  constructor(private readonly store: OutboxStore) {}

  async enqueue(
    draft: Omit<QueuedOrderPayload, "client_uuid" | "queued_at"> & { client_uuid?: string }
  ): Promise<QueuedOrderPayload[]> {
    const item: QueuedOrderPayload = {
      ...draft,
      client_uuid: draft.client_uuid || createClientUuid(),
      queued_at: new Date().toISOString(),
    };
    await this.store.put(item);
    return this.store.getAll();
  }

  async list(): Promise<QueuedOrderPayload[]> {
    return this.store.getAll();
  }

  async sync(postOrder: (order: QueuedOrderPayload) => Promise<void>): Promise<SyncResult> {
    const pending = await this.store.getAll();
    let synced = 0;
    let failed = 0;

    for (const item of pending) {
      try {
        await postOrder(item);
        await this.store.remove(item.client_uuid);
        synced += 1;
      } catch (err) {
        if (err instanceof NetworkUnavailableError) {
          break;
        }
        failed += 1;
        await this.store.put({
          ...item,
          last_error: err instanceof Error ? err.message : "Sync failed",
        });
      }
    }

    const remaining = (await this.store.getAll()).length;
    return { synced, remaining, failed };
  }
}

export const defaultOutbox = new OutboxEngine(new IndexedDBOutboxStore());
