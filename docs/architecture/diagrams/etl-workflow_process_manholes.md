---
diagram_id: AD-0008
title: "Manholes → manholes"
owner_document: docs/architecture/etl-workflow.md
---

# Manholes → manholes

Authoritative source of diagram `AD-0008` (former catalog ID `etl-workflow/manholes--manholes`), owned by and shown in
[etl-workflow.md](../etl-workflow.md#manholes--manholes). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart TD
  %% diagram-type: process
  M0(["python extractors/load_orlando_manholes.py<br/>[--download]  WRITES: needs approval"]) --> M1{"--download?"}
  M1 -->|"yes"| M2["Page through ArcGIS<br/>resultOffset, 1000 per page, no retries"]
  M2 --> M3["Check no missing or<br/>duplicate OBJECTIDs"]
  M3 --> M4[("Save data/raw/<br/>orlando_manholes.geojson")]
  M1 -->|"no"| M5
  M4 --> M5["Load root .env, read the local file"]
  M5 --> M6["Validate every feature:<br/>OBJECTID, Point, coordinate ranges<br/>raise on null or bad geometry"]
  M6 --> M7["Connect to Neon"]
  M7 --> M8["CREATE EXTENSION / TABLE / INDEX<br/>IF NOT EXISTS"]
  M8 --> M9["UPSERT in batches of 500<br/>(one transaction, no per-batch commit)"]
  M9 --> M10{"COUNT(*) for source_system<br/>== features in file?"}
  M10 -->|"no"| MR["RuntimeError, whole run<br/>ROLLED BACK"]
  M10 -->|"yes"| MC["COMMIT on leaving<br/>the connection block"]
```
