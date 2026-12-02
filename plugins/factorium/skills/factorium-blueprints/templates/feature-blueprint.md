---
id: BP-FEAT-{{PREFIX}}
category: feature
title: "{{FEATURE_TITLE}}"
feature_req: FRD-{{PREFIX}}
updated_at: "{{TODAY}}"
code_links: []
---

# {{FEATURE_TITLE}}

## Feature Summary

_2–3 user-centered sentences referencing `@{{FEATURE_TITLE}} Requirements` (`FRD-{{PREFIX}}`)._

## Architecture Diagram

```mermaid
flowchart LR
  UI["Feature UI"] --> Comp["#SharedComponent"]
```

## Component Blueprint Composition

_Document which Component Blueprints this feature composes and how they are configured/scoped._

## Feature-Specific Components

```component
name: FeatureController
container: API Server
responsibilities:
	- Feature-specific orchestration delegating to `#SharedComponent`
```

## System Contracts

### Key Contracts

_Feature-specific invariants and reliability rules._

### Integration Contracts

_Feature APIs, events, or webhooks._

## Architecture Decision Records

### ADR-001: Feature Composition Choice

**Context:** _Why this decision was needed._

**Decision:** _What was chosen._

**Consequences:** _Trade-offs and implications._
