---
diagram_id: AD-0011
title: "Credential boundary"
owner_document: docs/architecture/system-architecture.md
---

# Credential boundary

Authoritative source of diagram `AD-0011` (former catalog ID `system-architecture/credential-boundary`), owned by and shown in
[system-architecture.md](../system-architecture.md#credential-boundary). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

Legend ([conventions.md](../conventions.md#1-implementation-status-legend)): thick solid border = verified · thin solid border + "(unverified)" = built, no recorded verification · dashed border + "(planned)" = not built · grey, in an "External" group = not ours.

```mermaid
flowchart LR
  %% diagram-type: architecture
  subgraph SECRETS["Git-ignored env files: never print or commit"]
    E1[".env (repo root)<br/>(unverified)"]
    E2["web/.env.local<br/>(unverified)"]
  end
  ROLE{{"Role: neondb_owner (owner role, baseline)<br/>(unverified)"}}
  E1 -->|"DATABASE_URL"| ETL["Python loaders + database/test_connection.py<br/>(unverified)"]
  E2 -->|"DATABASE_URL"| APP["Next.js server (db.ts)<br/>(unverified)"]
  ETL --> ROLE
  APP --> ROLE
  ROLE --> NEON[("Neon database")]

  classDef verified stroke:#111827,stroke-width:3px
  classDef unverified stroke:#6b7280,stroke-width:1px
  classDef planned stroke:#6b7280,stroke-width:1px,stroke-dasharray:6 4
  classDef external fill:#f3f4f6,stroke:#9ca3af,color:#374151
  class E1,E2,ROLE,ETL,APP unverified
  class NEON external
```
