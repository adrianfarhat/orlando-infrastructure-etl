---
diagram_id: AD-0013
title: "3. One map pan, step by step"
owner_document: docs/architecture/system-architecture.md
---

# 3. One map pan, step by step

Authoritative source of diagram `AD-0013` (former catalog ID `system-architecture/3-one-map-pan-step-by-step`), owned by and shown in
[system-architecture.md](../system-architecture.md#3-one-map-pan-step-by-step). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
sequenceDiagram
  %% diagram-type: sequence
  autonumber
  actor U as You
  participant M as InfrastructureMap (browser)
  participant R as /api/infrastructure/features (server)
  participant P as pg Pool (db.ts)
  participant DB as Neon/PostGIS
  participant OV as OperationsView
  participant D as InfrastructureDashboard

  U->>M: drag and release (MapLibre fires moveend)
  M->>M: abort previous requests, sequence += 1
  M->>M: read visible bounds, build bbox=west,south,east,north
  par roads
    M->>R: GET ?layer=roads&bbox=...
  and pipes
    M->>R: GET ?layer=pipes&bbox=...
  and manholes
    M->>R: GET ?layer=manholes&bbox=...
  end
  R->>R: validate layer (allowlist) and bbox (4 finite numbers, ranges)
  R->>P: pool.query(sql, [w, s, e, n])
  P->>DB: SELECT ST_AsGeoJSON(geom) ... WHERE ST_Intersects(geom, envelope) LIMIT 2000
  DB-->>P: up to 2000 rows (GiST index finds candidates)
  P-->>R: rows
  R-->>M: FeatureCollection + truncated flag
  M->>M: if this is still the latest request, source.setData(geojson)
  M->>OV: onViewportChange(counts), only if all 3 layers succeeded
  OV->>D: re-render with viewport counts
```
