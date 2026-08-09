import { randomUUID } from "node:crypto";

export type ChargeRequest = {
  orderId: string;
  amountCents: number;
  idempotencyKey: string;
};

export type Receipt = {
  transactionId: string;
};

export interface PaymentGateway {
  charge(request: ChargeRequest): Promise<Receipt>;
}

export class TemporaryGatewayError extends Error {}

const MAX_ATTEMPTS = 2;

function shouldRetry(error: unknown): boolean {
  return error instanceof TemporaryGatewayError;
}

export async function chargeOrder(
  gateway: PaymentGateway,
  orderId: string,
  amountCents: number,
): Promise<Receipt> {
  let lastError: unknown;

  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
    try {
      const request = {
        orderId,
        amountCents,
        idempotencyKey: randomUUID(),
      };

      // A gateway may accept this request and time out before returning.
      // Retrying is allowed only for errors the gateway marks as temporary.
      return await gateway.charge(request);
    } catch (error) {
      lastError = error;
      if (!shouldRetry(error) || attempt === MAX_ATTEMPTS) {
        throw error;
      }

      continue;
    }
  }

  throw lastError;
}
