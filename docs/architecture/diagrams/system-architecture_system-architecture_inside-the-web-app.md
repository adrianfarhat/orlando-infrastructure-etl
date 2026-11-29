---
diagram_id: AD-0012
title: "2. Current state: inside the web app"
owner_document: docs/architecture/system-architecture.md
---

# 2. Current state: inside the web app

Authoritative source of diagram `AD-0012` (former catalog ID `system-architecture/2-current-state-inside-the-web-app`), owned by and shown in
[system-architecture.md](../system-architecture.md#2-current-state-inside-the-web-app). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

Legend ([conventions.md](../conventions.md#1-implementation-status-legend)): thick solid border = verified · thin solid border + "(unverified)" = built, no recorded verification · dashed border + "(planned)" = not built · grey, in an "External" group = not ours.

```mermaid
flowchart TB
  %% diagram-type: architecture
  PAGE["app/operations/map/page.tsx<br/>server component: page shell<br/>(unverified)"]
  OV["components/OperationsView.tsx<br/>client: holds viewport counts state<br/>(unverified)"]
  MAP["components/InfrastructureMap.tsx<br/>client: MapLibre map + layer toggles<br/>(unverified)"]
  DASH["components/InfrastructureDashboard.tsx<br/>client: tiles + bar charts<br/>(unverified)"]
  R1["api/infrastructure/summary/route.ts<br/>not called by the UI today<br/>(unverified)"]
  R2["api/infrastructure/features/route.ts<br/>(unverified)"]
  R3["api/infrastructure/stats/route.ts<br/>(unverified)"]
  POOL["lib/db.ts (pg Pool)<br/>(unverified)"]
  DB[("Neon: 3 public tables<br/>(unverified)")]
  OFM["OpenFreeMap style"]

  PAGE --> OV
  OV --> MAP
  OV --> DASH
  MAP -->|"onViewportChange(counts)"| OV
  OV -->|"viewport prop"| DASH
  MAP -->|"fetch x3 per pan"| R2
  MAP -->|"style URL"| OFM
  DASH -->|"fetch once on mount"| R3
  R1 --> POOL
  R2 --> POOL
  R3 --> POOL
  POOL --> DB

  classDef verified stroke:#111827,stroke-width:3px
  classDef unverified stroke:#6b7280,stroke-width:1px
  classDef planned stroke:#6b7280,stroke-width:1px,stroke-dasharray:6 4
  classDef external fill:#f3f4f6,stroke:#9ca3af,color:#374151
  class PAGE,OV,MAP,DASH,R1,R2,R3,POOL,DB unverified
  class OFM external
```
