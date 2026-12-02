import { InvoiceService } from "../src/invoicing/service";

export function runInvoicingTests(): void {
  const svc = new InvoiceService();
  const draft = svc.createDraft("client@acme.test", "USD", [
    { description: "Retainer", quantity: 2, unitAmountMinor: 5000 },
  ]);
  if (draft.totalMinor !== 10000) throw new Error("Expected 10000 minor units");

  const finalized = svc.finalize(draft.id);
  if (finalized.status !== "open" || !finalized.invoiceNumber) {
    throw new Error("Expected sequential invoice number and open status");
  }
}
