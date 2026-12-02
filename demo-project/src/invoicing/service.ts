export type InvoiceStatus = "draft" | "finalized" | "paid" | "void";

export interface InvoiceLineItem {
  description: string;
  quantity: number;
  unitCents: number;
}

export interface InvoiceRecord {
  id: string;
  number: string | null;
  customerId: string;
  currency: string;
  status: InvoiceStatus;
  lineItems: InvoiceLineItem[];
  totalCents: number;
}

export class InvoiceService {
  private readonly store = new Map<string, InvoiceRecord>();
  private sequence = 1000;

  createDraft(id: string, customerId: string, currency: string, lineItems: InvoiceLineItem[]): InvoiceRecord {
    const totalCents = lineItems.reduce((sum, item) => sum + item.quantity * item.unitCents, 0);
    const record: InvoiceRecord = {
      id,
      number: null,
      customerId,
      currency,
      status: "draft",
      lineItems,
      totalCents,
    };
    this.store.set(id, record);
    return record;
  }

  finalizeInvoice(id: string): InvoiceRecord {
    const existing = this.store.get(id);
    if (!existing) {
      throw new Error(`Invoice ${id} not found`);
    }
    if (existing.status !== "draft") {
      throw new Error(`Invoice ${id} is already ${existing.status}`);
    }
    this.sequence += 1;
    const finalized: InvoiceRecord = {
      ...existing,
      number: `INV-${this.sequence}`,
      status: "finalized",
    };
    this.store.set(id, finalized);
    return finalized;
  }

  markPaid(id: string): InvoiceRecord {
    const existing = this.store.get(id);
    if (!existing) {
      throw new Error(`Invoice ${id} not found`);
    }
    const updated: InvoiceRecord = { ...existing, status: "paid" };
    this.store.set(id, updated);
    return updated;
  }
}
