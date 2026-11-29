---
diagram_id: AD-0003
title: "2. Target model: PROPOSED, NOT BUILT"
owner_document: docs/architecture/database-schema.md
---

# 2. Target model: PROPOSED, NOT BUILT

Authoritative source of diagram `AD-0003` (former catalog ID `database-schema/2-target-model-proposed-not-built`), owned by and shown in
[database-schema.md](../database-schema.md#2-target-model-proposed-not-built). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
erDiagram
  %% diagram-type: er
  road_segments ||..o{ analysis_road_pipe_overlap : "computed: buffer overlap (road side)"
  utility_lines ||..o{ analysis_road_pipe_overlap : "computed: buffer overlap (pipe side)"
  road_segments ||..o{ analysis_manhole_road : "computed: nearest road (KNN)"
  manholes ||..o| analysis_manhole_road : "computed: nearest road (KNN)"
  road_segments ||..o{ demo_potholes : "computed or assigned: method undecided"
  road_segments ||--o{ demo_road_condition : "scored per segment"
  road_segments ||--o{ demo_maintenance_jobs : "job on"
  demo_maintenance_jobs ||--o{ demo_coordination_opportunities : "road job"
  utility_lines ||..o{ demo_coordination_opportunities : "computed: pipe within road buffer"
  demo_sensors ||--o{ demo_sensor_readings : "records"
  utility_lines |o..o{ demo_sensors : "conceptual, not implemented: no column or assignment method defined"
  manholes |o..o{ demo_sensors : "conceptual, not implemented: no column or assignment method defined"

  analysis_road_pipe_overlap {
    bigint road_segment_id "ref public.road_segments"
    bigint utility_line_id "ref public.utility_lines"
    numeric overlap_m "pipe length inside road buffer"
    numeric buffer_m "parameter used; value undecided (10 is an example)"
    text run_id
  }
  analysis_manhole_road {
    bigint manhole_id "ref public.manholes"
    bigint road_segment_id "ref public.road_segments"
    numeric distance_m
    text run_id
  }
  demo_potholes {
    bigint id PK
    text source_system "synthetic_potholes"
    bigint road_segment_id "ref public.road_segments"
    smallint severity
    geometry geom "Point"
  }
  demo_road_condition {
    bigint road_segment_id "ref public.road_segments"
    smallint score "0-100, PCI-like"
    date as_of
    text source_system "synthetic_..."
  }
  demo_maintenance_jobs {
    bigint id PK
    bigint road_segment_id "ref public.road_segments"
    text job_type
    numeric priority
    text rule_version
    text run_id
  }
  demo_coordination_opportunities {
    bigint id PK
    bigint job_id FK
    bigint utility_line_id "ref public.utility_lines"
    numeric overlap_m
    text reason "why it was flagged"
  }
  demo_sensors {
    bigint id PK
    text source_system "synthetic_iot_sensor"
    text sensor_type
    geometry geom "Point"
  }
  demo_sensor_readings {
    bigint sensor_id FK
    timestamptz observed_at
    numeric value
  }
```
