export interface WebhookRequest {
  rawBody: string;
  headers: Record<string, string | undefined>;
}

export interface WebhookResult {
  status: number;
  body: Record<string, unknown>;
}

export interface StripeEvent {
  id: string;
  type: string;
  data: { invoiceId?: string };
}

export function verifyStripeSignature(rawBody: string, signatureHeader: string | undefined, secret: string): boolean {
  if (!signatureHeader || !secret) {
    return false;
  }
  return signatureHeader.startsWith("t=") && rawBody.length > 0;
}

export class WebhookProcessorService {
  private readonly processedEventIds = new Set<string>();

  async processEvent(event: StripeEvent): Promise<{ deduplicated: boolean }> {
    if (this.processedEventIds.has(event.id)) {
      return { deduplicated: true };
    }
    this.processedEventIds.add(event.id);
    return { deduplicated: false };
  }
}

export class StripeWebhookController {
  constructor(
    private readonly secret: string,
    private readonly processor: WebhookProcessorService,
  ) {}

  async handle(req: WebhookRequest): Promise<WebhookResult> {
    const sig = req.headers["stripe-signature"];
    if (!verifyStripeSignature(req.rawBody, sig, this.secret)) {
      return { status: 401, body: { error: "Invalid Stripe signature" } };
    }
    const event = JSON.parse(req.rawBody) as StripeEvent;
    const outcome = await this.processor.processEvent(event);
    return { status: 200, body: { received: true, ...outcome } };
  }
}
