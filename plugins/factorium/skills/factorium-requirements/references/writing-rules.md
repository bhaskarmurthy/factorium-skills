# Requirements Writing Rules

## Product Overview vs. Feature Requirements

| Type | Scope | Focus |
|---|---|---|
| **Product Overview (`OVR-NN`)** | Whole product | Business motivation, status quo, personas, KPIs, non-functional constraints |
| **Feature Requirements (`FRD-*`)** | One cohesive feature or sub-feature | User outcomes and independently testable system behavior |

**Overview Writing Guidance:** Write in plain language understandable by anyone in the company. Focus on motivation — `Business Problem` should make the reader feel why the problem matters, and `Personas` should make users feel real.

## Canonical FRD Structure (4 Sections)

1. **Overview** — 1–2 narrative paragraphs explaining what the feature does and why users need it, understandable in under a minute. Focus on problem and value, not mechanisms.
   > *Example:* The Checkout module handles the purchase flow from cart review through payment confirmation. Customers need a clear path from deciding to buy to completing their purchase, with immediate feedback if something goes wrong.
2. **Terminology** — Brief, precise definitions of terms specific to this feature. Omit obvious industry terms.
   > *Example:* **Cart:** Working collection of items a customer intends to purchase. **Fulfillment Hold:** Temporary block on order processing pending manual review.
3. **Requirements** — Each requirement has:
   - Heading: `### REQ-[PREFIX]-NNN: Requirement Name` (sub-features append a suffix, e.g. `REQ-AUTH-PR-001`)
   - User Story: `**User Story:** As a [role], I want to [action], so that I can [outcome].`
   - Acceptance Criteria: `**Acceptance Criteria:**` with bullets:
     `* **AC-[PREFIX]-NNN.N:** When [condition], the system shall [behavior].`
   - Modal verbs: **shall** (mandatory), **should** (recommended), **may** (optional).
4. **Feature Behavior & Rules** — Clarify cross-requirement interactions, defaults, constraints, and edge conditions without prescribing UI layouts.
   > *Example:* Payment confirmation (`REQ-CHK-003`) happens only after inventory validation passes. An order failing fraud screening enters a Fulfillment Hold instead of confirming.

## Quality Rubric (Review Agent)
Every requirement must be:
- **User-centered:** Describes user/external outcome, not internal classes or DB tables.
- **Testable:** Observable enough to write an automated test.
- **Atomic:** One behavior per `AC-*` bullet; split compound behaviors.
- **Non-duplicative:** Check existing FRDs before creating a new `REQ-*`.

### Strong vs. Weak Requirement

- **Strong (Specific, Outcome-Focused, Testable):**
  - `REQ-CHK-003: Payment Confirmation` — *"As a customer, I want to receive confirmation after my payment is processed, so that I know my order was placed successfully."*
  - `AC-CHK-003.1:` When payment processing succeeds, the system shall display a confirmation page with the order number and estimated delivery date.
  - `AC-CHK-003.2:` When payment processing fails, the system shall return the user to the payment form with an error message describing the failure reason.
- **Weak (Generic, Unverifiable):**
  - *"As a user, I want payment to work."* / *"The system should show a message."* / *"Errors should be handled appropriately."* — Fails because a reviewer cannot tell which message to show or what "appropriately" means.

## Split / Merge / Nest Decision Rules

| Action | When to Use |
|---|---|
| **Split** | Each capability delivers independent value, or different roles own the work. |
| **Merge** | Requirements break without each other or complete one single task together. |
| **Nest** | Parent delivers standalone value; child extends it and is meaningless without parent. |

> *Parent/Sub-Feature Example:* **User Management** (parent) lets admins create, edit, and deactivate accounts. **User Roles**, **User Groups**, and **User Audit Log** (sub-features) extend it — User Management works without them, while roles/groups/audit logs are meaningless without users.
