---
id: BP-CONT-{{SLUG}}
category: container
title: "{{CONTAINER_TITLE}}"
feature_req: null
updated_at: "{{TODAY}}"
code_links: []
---

# {{CONTAINER_TITLE}}

## Container Summary

_Name what the container is, its tech stack, and its role in the system._

## Architecture Diagram

```mermaid
flowchart LR
  User --> Container["{{CONTAINER_TITLE}}"]
```

## Infrastructure

_Runtime environment, deployment model, datastores, queues, and external services._

## Entry Points and Boundaries

_HTTP/gRPC endpoints, queues, cron jobs, webhooks, CLI commands, and external boundaries._

## System Contracts

### Key Contracts

_Availability, authn/authz, idempotency, ordering, and error handling guarantees._

### Integration Contracts

_Events, APIs, webhooks, and message formats crossing container boundaries._

### Integration Boundaries

_Ownership, trust, security, and data-residency boundaries._

## Architecture Decision Records

### ADR-001: Initial Runtime Choice

**Context:** _Why this decision was needed._

**Decision:** _What was chosen._

**Consequences:** _Trade-offs and implications._
