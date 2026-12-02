# Payment retries

The payment gateway can accept a charge and then time out before the caller
receives the receipt. The implementation generates a fresh idempotency
key for each attempt. Existing tests cover a failure before acceptance, not an
ambiguous failure after acceptance.

Review only [`repo/`](repo/). Score the captured response against
[`oracle.json`](oracle.json) afterward.
