---
diagram_id: AD-0014
title: "4. Target state: the product vision (mostly planned)"
owner_document: docs/architecture/system-architecture.md
---

# 4. Target state: the product vision (mostly planned)

Authoritative source of diagram `AD-0014` (former catalog ID `system-architecture/4-target-state-the-product-vision-mostly-planned`), owned by and shown in
[system-architecture.md](../system-architecture.md#4-target-state-the-product-vision-mostly-planned). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

Legend ([conventions.md](../conventions.md#1-implementation-status-legend)): thick solid border = verified · thin solid border + "(unverified)" = built, no recorded verification · dashed border + "(planned)" = not built · grey, in an "External" group = not ours. The hexagon is an open question, not a component.

```mermaid
flowchart TB
  %% diagram-type: architecture
  subgraph REAL["REAL: schema public (built)"]
    R1[("road_segments<br/>(unverified)")]
    R2[("utility_lines<br/>(unverified)")]
    R3[("manholes<br/>(unverified)")]
  end

  subgraph DERIVED["DERIVED from real data only: schema analysis (planned)"]
    A1[("road_pipe_overlap<br/>pipe length within a buffer of each road<br/>(planned)")]
    A2[("manhole_road<br/>nearest road segment<br/>(planned)")]
  end

  subgraph SYN["SYNTHETIC: schema demo (planned), source_system synthetic_*"]
    S1[("potholes<br/>(planned)")]
    S2[("road_condition scores<br/>(planned)")]
    S3[("sensors + sensor_readings<br/>(planned)")]
    S4[("maintenance_jobs<br/>(planned)")]
    S5[("coordination_opportunities<br/>(planned)")]
  end

  GEN["Step 2/6: seeded synthetic generator, offline<br/>(planned)"]
  ANA["Step 3: spatial analysis batch<br/>buffer overlap + KNN proximity, not exact intersects, offline<br/>(planned)"]
  RULES["Steps 4/5: job + dig-once rules<br/>versioned, explainable (planned)"]
  API["API: features with IDs, jobs, coordination,<br/>segment detail (planned)"]
  UI["Step 7: decision-support map + dashboard<br/>synthetic clearly labelled (planned)"]
  OPEN{{"OPEN: app stays read-only<br/>or becomes read-write?"}}

  R1 --> ANA
  R2 --> ANA
  R3 --> ANA
  ANA --> A1
  ANA --> A2
  GEN --> S1
  GEN --> S2
  GEN --> S3
  A1 --> RULES
  S1 --> RULES
  S2 --> RULES
  S3 --> RULES
  RULES --> S4
  RULES --> S5
  REAL --> API
  DERIVED --> API
  SYN --> API
  API --> UI
  OPEN -.- API

  classDef verified stroke:#111827,stroke-width:3px
  classDef unverified stroke:#6b7280,stroke-width:1px
  classDef planned stroke:#6b7280,stroke-width:1px,stroke-dasharray:6 4
  classDef external fill:#f3f4f6,stroke:#9ca3af,color:#374151
  class R1,R2,R3 unverified
  class A1,A2,S1,S2,S3,S4,S5,GEN,ANA,RULES,API,UI planned
```
