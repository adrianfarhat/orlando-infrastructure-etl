---
diagram_id: AD-0001
title: "1. Implementation-status legend"
owner_document: docs/architecture/conventions.md
---

# 1. Implementation-status legend

Authoritative source of diagram `AD-0001` (former catalog ID `conventions/1-implementation-status-legend`), owned by and shown in
[conventions.md](../conventions.md#1-implementation-status-legend). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart LR
  %% diagram-type: example
  subgraph EXT["External services"]
    X["ArcGIS REST"]
  end
  V["component with recorded evidence"]
  U["built component<br/>(unverified)"]
  P["future component<br/>(planned)"]
  X --> U
  U --> V
  V --> P

  classDef verified stroke:#111827,stroke-width:3px
  classDef unverified stroke:#6b7280,stroke-width:1px
  classDef planned stroke:#6b7280,stroke-width:1px,stroke-dasharray:6 4
  classDef external fill:#f3f4f6,stroke:#9ca3af,color:#374151
  class V verified
  class U unverified
  class P planned
  class X external
```
