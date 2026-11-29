---
diagram_id: AD-0010
title: "1. Current state: the big picture"
owner_document: docs/architecture/system-architecture.md
---

# 1. Current state: the big picture

Authoritative source of diagram `AD-0010` (former catalog ID `system-architecture/1-current-state-the-big-picture`), owned by and shown in
[system-architecture.md](../system-architecture.md#1-current-state-the-big-picture). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

Legend ([conventions.md](../conventions.md#1-implementation-status-legend)): thick solid border = verified · thin solid border + "(unverified)" = built, no recorded verification · dashed border + "(planned)" = not built · grey, in an "External" group = not ours.

```mermaid
flowchart LR
  %% diagram-type: architecture
  subgraph EXT["External services (public internet)"]
    ARC["City of Orlando ArcGIS REST<br/>streets, wastewater lines, manholes"]
    OFM["OpenFreeMap<br/>basemap style and tiles"]
  end

  subgraph WRITE["WRITE PATH: run by hand, approval required"]
    ETL["Python loaders<br/>extractors/*.py<br/>(unverified)"]
    RAW[("data/raw/<br/>orlando_manholes.geojson<br/>(unverified)")]
  end

  subgraph DB["Neon PostgreSQL + PostGIS, schema public (real data)"]
    T1[("road_segments<br/>(unverified)")]
    T2[("utility_lines<br/>(unverified)")]
    T3[("manholes<br/>(unverified)")]
  end

  subgraph READ["READ PATH: Next.js app (web/), SELECT only"]
    POOL["pg Pool<br/>web/src/lib/db.ts<br/>(unverified)"]
    API["API routes<br/>/summary /features /stats<br/>(unverified)"]
    UI["React components<br/>/operations/map<br/>(unverified)"]
  end

  BROWSER(["Your browser"])

  ARC -->|"HTTP GET/POST"| ETL
  ETL <-->|"manholes only: cache file"| RAW
  ETL ==>|"UPSERT (overwrites rows)"| T1
  ETL ==>|"UPSERT"| T2
  ETL ==>|"UPSERT"| T3
  T1 --> POOL
  T2 --> POOL
  T3 --> POOL
  POOL --> API
  API -->|"JSON / GeoJSON"| UI
  UI --> BROWSER
  OFM -->|"style + vector tiles"| BROWSER

  classDef verified stroke:#111827,stroke-width:3px
  classDef unverified stroke:#6b7280,stroke-width:1px
  classDef planned stroke:#6b7280,stroke-width:1px,stroke-dasharray:6 4
  classDef external fill:#f3f4f6,stroke:#9ca3af,color:#374151
  class ETL,RAW,T1,T2,T3,POOL,API,UI unverified
  class ARC,OFM external
```
