import { handleStripeWebhook } from "../src/webhooks/stripe";

export function runWebhookTests(): void {
  const invalid = handleStripeWebhook({ body: "{}", headers: {} });
  if (invalid.status !== 401) throw new Error("Expected 401 for invalid signature");

  const first = handleStripeWebhook({
    body: JSON.stringify({ id: "evt_1", type: "payment_intent.succeeded", invoiceId: "inv_1" }),
    headers: { "stripe-signature": "sig_valid" },
  });
  if (first.status !== 200 || first.duplicate) throw new Error("Expected first delivery");

  const replay = handleStripeWebhook({
    body: JSON.stringify({ id: "evt_1", type: "payment_intent.succeeded", invoiceId: "inv_1" }),
    headers: { "stripe-signature": "sig_valid" },
  });
  if (replay.status !== 200 || !replay.duplicate) throw new Error("Expected idempotent replay");
}
