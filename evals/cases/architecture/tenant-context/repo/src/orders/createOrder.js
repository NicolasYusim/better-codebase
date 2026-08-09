import { getCurrentTenant } from "../context/currentTenant.js";

export async function createOrder(input, orders, events) {
  const order = {
    id: input.id,
    totalCents: input.totalCents,
  };
  await orders.insert(order);

  await events.publish({
    tenantId: getCurrentTenant(),
    type: "order.created",
    orderId: order.id,
  });

  return order;
}
