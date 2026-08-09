import assert from "node:assert/strict";
import test from "node:test";

import {
  chargeOrder,
  TemporaryGatewayError,
  type PaymentGateway,
} from "../../src/payment/retry.ts";

test("retries a temporary rejection", async () => {
  let calls = 0;
  const gateway: PaymentGateway = {
    async charge() {
      calls += 1;
      if (calls === 1) {
        throw new TemporaryGatewayError("rejected before acceptance");
      }
      return { transactionId: "tx-2" };
    },
  };

  const receipt = await chargeOrder(gateway, "order-7", 2500);

  assert.deepEqual(receipt, { transactionId: "tx-2" });
  assert.equal(calls, 2);
});
