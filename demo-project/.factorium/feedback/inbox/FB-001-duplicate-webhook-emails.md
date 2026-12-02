---
id: FB-001
title: Customers receiving duplicate payment receipt emails
status: processed
end_user_email: finance@acme-corp.example
labels:
  - bug
themes:
  - THM-001
work_orders:
  - WO-002
attachments: []
created_at: "2026-11-18"
---

# FB-001: Customers receiving duplicate payment receipt emails

Whenever Stripe retries a webhook after a slow response, our client receives two or three identical payment confirmation emails.
