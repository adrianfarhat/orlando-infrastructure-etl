---
diagram_id: AD-0004
title: "(a) The team workflow"
owner_document: docs/architecture/database-schema.md
---

# (a) The team workflow

Authoritative source of diagram `AD-0004` (former catalog ID `database-schema/a-the-team-workflow`), owned by and shown in
[database-schema.md](../database-schema.md#a-the-team-workflow). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart LR
  %% diagram-type: process
  A["1. Explore<br/>read-only session"] --> B["2. Write the query<br/>small area, LIMIT"]
  B --> C["3. EXPLAIN<br/>(then EXPLAIN ANALYZE<br/>for SELECTs only)"]
  C --> D["4. Peer review<br/>(technical-lead / data-gis)"]
  D --> E["5. Test on a<br/>Neon branch"]
  E --> F{"Changes data<br/>or schema?"}
  F -->|"no"| G["Use it in an API route<br/>or a report"]
  F -->|"yes"| H["Versioned migration file:<br/>forward + rollback SQL"]
  H --> I["User approval,<br/>then apply"]
```
