---
diagram_id: AD-0002
title: "1. Current model (built): schema public, real data"
owner_document: docs/architecture/database-schema.md
---

# 1. Current model (built): schema public, real data

Authoritative source of diagram `AD-0002` (former catalog ID `database-schema/1-current-model-built-schema-public-real-data`), owned by and shown in
[database-schema.md](../database-schema.md#1-current-model-built-schema-public-real-data). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
erDiagram
  %% diagram-type: er
  road_segments {
    bigint id PK "serial"
    integer source_objectid UK "unique ON ITS OWN"
    text source_system "default orlando_street_centerline"
    text street_name
    geometry geom "MultiLineString 4326, GiST"
    jsonb source_properties "all source attributes"
    timestamptz imported_at "nullable"
  }
  utility_lines {
    bigint id PK "bigserial"
    text source_system UK "unique together with source_objectid"
    integer source_objectid UK "unique together with source_system"
    text utility_type "always wastewater today"
    text asset_subtype "always gravity_line today"
    text source_asset_id
    smallint diameter_raw "inches"
    text material_code "coded"
    text ownership_code "coded"
    geometry geom "MultiLineString 4326, GiST"
    jsonb source_properties
    timestamptz imported_at
  }
  manholes {
    bigint id PK "bigserial"
    text source_system UK "unique together with source_objectid"
    integer source_objectid UK "unique together with source_system"
    text structure_id
    text public_private_code "coded"
    geometry geom "Point 4326, GiST"
    jsonb source_properties
    timestamptz imported_at
  }
```
