---
id: FRD-INV
type: feature
prefix: INV
title: Invoicing
parent: null
blueprint: BP-FEAT-INV
status: active
updated_at: "2026-11-15"
---

# Invoicing

## Overview

Invoicing lets finance operators create, finalize, and deliver itemized invoices to clients and track payment status from draft through paid or voided.

## Terminology

- **Minor Units:** Integer currency subunit (e.g., cents for USD).
- **Finalized Invoice:** An immutable invoice assigned a sequential invoice number.

## Requirements

### REQ-INV-001: Create and Finalize Invoice

**User Story:** As a finance operator, I want to create draft invoices and finalize them, so that clients receive accurate, sequentially numbered bills.

**Acceptance Criteria:**

- **AC-INV-001.1:** When the operator saves a draft invoice with at least one line item, the system shall store line amounts in integer minor units and compute the total.
- **AC-INV-001.2:** When the operator finalizes a draft invoice, the system shall assign a unique sequential `invoice_number` and transition status to `open`.

### REQ-INV-002: Deliver Invoice PDF and Email

**User Story:** As a finance operator, I want finalized invoices emailed with a PDF attachment, so that clients can pay promptly.

**Acceptance Criteria:**

- **AC-INV-002.1:** When an invoice is finalized, the system shall render a PDF displaying line items formatted in the invoice's ISO-4217 currency.
- **AC-INV-002.2:** When PDF rendering succeeds, the system shall dispatch an email containing the PDF to the client's billing address.

## Feature Behavior & Rules

Finalized invoices cannot have line items edited; corrections require voiding or issuing a credit note.
