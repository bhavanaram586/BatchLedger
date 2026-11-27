import { describe, expect, it } from "vitest";
import { MemoryOutboxStore, NetworkUnavailableError, OutboxEngine } from "./outbox";

describe("Offline Order OutboxEngine", () => {
  it("queues orders with unique client_uuid and deduplicates identical UUID", async () => {
    const engine = new OutboxEngine(new MemoryOutboxStore());

    await engine.enqueue({
      client_uuid: "uuid-1",
      customer_id: 1,
      customer_name: "Retailer A",
      order_date: "2026-11-27",
      notes: "",
      lines: [{ sku_id: 1, ordered_qty: "150" }],
    });
    // Duplicate client_uuid overwrites instead of duplicating
    await engine.enqueue({
      client_uuid: "uuid-1",
      customer_id: 1,
      customer_name: "Retailer A",
      order_date: "2026-11-27",
      notes: "retried",
      lines: [{ sku_id: 1, ordered_qty: "150" }],
    });
    await engine.enqueue({
      customer_id: 2,
      customer_name: "Distributor B",
      order_date: "2026-11-27",
      notes: "",
      lines: [{ sku_id: 1, ordered_qty: "120" }],
    });

    const list = await engine.list();
    expect(list).toHaveLength(2);
    expect(list[0].client_uuid).toBe("uuid-1");
    expect(list[1].client_uuid).toBeTruthy();
  });

  it("syncs FIFO, stops safely on network drop, and finishes on reconnect", async () => {
    const engine = new OutboxEngine(new MemoryOutboxStore());
    await engine.enqueue({
      client_uuid: "ord-a",
      customer_id: 1,
      customer_name: "Retailer A",
      order_date: "2026-11-27",
      notes: "",
      lines: [{ sku_id: 1, ordered_qty: "50" }],
    });
    await engine.enqueue({
      client_uuid: "ord-b",
      customer_id: 1,
      customer_name: "Retailer A",
      order_date: "2026-11-27",
      notes: "",
      lines: [{ sku_id: 1, ordered_qty: "70" }],
    });

    const sent: string[] = [];
    // Simulate network drop on second order
    const firstAttempt = await engine.sync(async (item) => {
      if (item.client_uuid === "ord-b") {
        throw new NetworkUnavailableError();
      }
      sent.push(item.client_uuid);
    });

    expect(firstAttempt).toEqual({ synced: 1, remaining: 1, failed: 0 });
    expect(sent).toEqual(["ord-a"]);

    // Reconnect: remaining order syncs cleanly
    const secondAttempt = await engine.sync(async (item) => {
      sent.push(item.client_uuid);
    });

    expect(secondAttempt).toEqual({ synced: 1, remaining: 0, failed: 0 });
    expect(sent).toEqual(["ord-a", "ord-b"]);
    expect(await engine.list()).toHaveLength(0);
  });

  it("retains item with last_error on server 4xx validation error", async () => {
    const engine = new OutboxEngine(new MemoryOutboxStore());
    await engine.enqueue({
      client_uuid: "bad-ord",
      customer_id: 99,
      customer_name: "Unknown",
      order_date: "2026-11-27",
      notes: "",
      lines: [{ sku_id: 1, ordered_qty: "10" }],
    });

    const res = await engine.sync(async () => {
      throw new Error("Salesman can only place orders for own assigned customers");
    });

    expect(res).toEqual({ synced: 0, remaining: 1, failed: 1 });
    const queued = await engine.list();
    expect(queued[0].last_error).toContain("own assigned customers");
  });
});
