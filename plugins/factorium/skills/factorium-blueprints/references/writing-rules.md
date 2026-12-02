# Blueprints Writing Rules

## 6 Blueprint Principles

1. **Code-grounded:** Components map to runtime code symbols; elements map to concrete schemas, types, models, and contracts.
2. **Composition-first:** Containers define deployment units; Components define reusable capabilities; Feature Blueprints compose them and add feature-specific glue only where needed.
3. **Structured and narrative:** `component` and `model` blocks provide anchor nodes; prose paragraphs explain interactions, direction, and intent.
4. **Implementable:** Clear enough for an engineer or agent to implement without material ambiguity.
5. **Markdown-native:** Plain markdown with lightweight structured conventions.
6. **Living artifacts:** Kept in sync with requirements and code via `code_links` and drift checks.

## When to Create vs. Don't Create a Component Blueprint

- **Create a Component Blueprint when:** 2+ features depend on a shared capability, it has meaningful internal structure (multiple components and relationships), or you need canonical contracts (`Element`s) referenced across features.
- **Do NOT create one for:** A single utility/helper with no internal structure, feature-specific logic used in only one context (belongs in a Feature Blueprint), or external infrastructure already documented elsewhere. *(Components often start in a Feature Blueprint and graduate into a Component Blueprint once reuse emerges.)*
- **Composition-First Rule for Feature Blueprints:** Never redefine shared Component Blueprint components inside a Feature Blueprint — describe *how* the feature wires and configures them, and define `component` blocks only for feature-specific glue or extensions.

## Mention Syntax (Strict Semantics)

- `` `#ComponentName` `` — Runtime component defined in a ```` ```component ```` block (e.g., `` `#NotificationDeliveryService` ``). Cross-blueprint `#` mentions create architectural dependency edges.
- `` `ElementName` `` — Data shapes & contracts: schemas, domain types, enums, request/response DTOs, exceptions, configs, models (e.g., `` `CustomerOrder` ``). Does not create a dependency edge.
- `@SystemEntity` — Documents or platform entities (e.g., `@Invoicing Requirements`, `@WO-001`).

## Canonical Blocks

### Component Block
````markdown
```component
name: PascalCaseComponentName
container: API Server
responsibilities:
	- Short responsibility referencing `ElementName` and `#OtherComponent`
```
````

### Model Block
````markdown
```model
name: ModelName
store: Postgres
description: Purpose of this persisted model.
fields:
	- id: UUID (required)
	- status: Draft | Active (required)
constraints:
	- Invariant rule enforced by domain logic
```
````

## Writing Component Relationship Paragraphs (6 Rules)

1. Mention both concrete `#Component`s early so the edge is explicit.
2. State direction (who depends on whom).
3. Use `#Component` and `` `Element` `` mentions to clarify what data/contracts cross the boundary.
4. Explain *why* the interaction exists, not just *what* it does.
5. Cover **one relationship per paragraph** in 2–4 sentences.
6. Do not restate the `component` block's responsibilities.

> *Example:* `#CheckoutApiController` (see `@Checkout Feature Blueprint`) validates `CheckoutRequest` and calls `#OrderLifecycleService` to create a `CustomerOrder`. The service sets `OrderStatus` to `Placed` and then calls `#NotificationDeliveryService` with a `NotificationTemplate` so the buyer receives immediate confirmation.

## Required Sections by Category

- **Container Blueprint:** `## Container Summary`, `## Architecture Diagram` (Mermaid), `## Infrastructure`, `## Entry Points and Boundaries`, `## System Contracts` (`### Key Contracts`, `### Integration Contracts`, `### Integration Boundaries`), `## Architecture Decision Records`.
- **Component Blueprint:** `## Capability Summary`, `## Architecture Diagram` (Mermaid), `## Core Components`, `## System Contracts`, `## Architecture Decision Records`.
- **Feature Blueprint:** `## Feature Summary`, `## Architecture Diagram` (Mermaid), `## Component Blueprint Composition`, `## Feature-Specific Components`, `## System Contracts`, `## Architecture Decision Records`.

## Architecture Decision Records (ADRs)
Number sequentially per blueprint:
```markdown
### ADR-001: Decision Title

**Context:** Why the decision was needed.
**Decision:** What was chosen and how it works.
**Consequences:** Trade-offs, benefits, and implications.
```

## Pre-Publish Authoring Checklist
- Correct category (`container` | `component` | `feature`) and all baseline sections present.
- All runtime nodes declared in ```` ```component ```` blocks; ```` ```model ```` blocks used only for canonical domain models.
- Mention syntax accurate (`#Component`, `` `Element` ``, `@Entity`) and relationship paragraphs state direction + why.
- `System Contracts` and sequential `ADR-NNN` sections complete; Feature Blueprint covers every major theme in its paired FRD.
