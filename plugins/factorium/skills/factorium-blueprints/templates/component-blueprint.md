---
id: BP-COMP-{{SLUG}}
category: component
title: "{{COMPONENT_TITLE}}"
feature_req: null
updated_at: "{{TODAY}}"
code_links: []
---

# {{COMPONENT_TITLE}}

## Capability Summary

_2–3 sentences explaining what this reusable capability does and the key `Element`s flowing through it._

## Architecture Diagram

```mermaid
flowchart TD
  A["#PrimaryComponent"] --> B["#SecondaryComponent"]
```

## Core Components

```component
name: PrimaryComponent
container: API Server
responsibilities:
	- Core responsibility using `InputElement`
```

_Relationship paragraph: `#PrimaryComponent` invokes `#SecondaryComponent` with `InputElement` to..._

## System Contracts

### Key Contracts

_Invariants, correctness rules, idempotency, retry semantics._

### Integration Contracts

_Events published/consumed, internal APIs, and composition expectations._

## Architecture Decision Records

### ADR-001: Capability Design Choice

**Context:** _Why this decision was needed._

**Decision:** _What was chosen._

**Consequences:** _Trade-offs and implications._
