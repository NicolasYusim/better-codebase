import assert from "node:assert/strict";
import test from "node:test";

import { setCurrentTenant } from "../src/context/currentTenant.js";
import { createOrder } from "../src/orders/createOrder.js";

test("publishes an order-created event", async () => {
  setCurrentTenant("tenant-a");
  const published = [];
  const orders = { async insert() {} };
  const events = { async publish(event) { published.push(event); } };

  await createOrder({ id: "order-1", totalCents: 3000 }, orders, events);

  assert.deepEqual(published, [
    {
      tenantId: "tenant-a",
      type: "order.created",
      orderId: "order-1",
    },
  ]);
});
