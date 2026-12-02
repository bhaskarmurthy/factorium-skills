---
id: FRD-INV-REC
type: feature
prefix: INV-REC
title: Recurring Invoices
parent: FRD-INV
blueprint: BP-FEAT-INV-REC
status: active
updated_at: "2026-11-18"
---

# Recurring Invoices

## Overview

Recurring Invoices automates periodic invoice generation on a configured cadence (monthly or quarterly) from an approved template.

## Terminology

- **Billing Schedule:** A recurring rule defining interval, next run date, and target client.

## Requirements

### REQ-INV-REC-001: Scheduled Invoice Generation

**User Story:** As a finance operator, I want recurring schedules to generate and send invoices automatically, so that retainer billing requires no manual work.

**Acceptance Criteria:**

- **AC-INV-REC-001.1:** When a billing schedule's `next_run_at` is reached, the system shall generate a new finalized invoice using the schedule's line items and advance `next_run_at` by one interval.

## Feature Behavior & Rules

Recurring generation reuses `@Invoicing Requirements` (`FRD-INV`) finalization and PDF/email delivery rules.
