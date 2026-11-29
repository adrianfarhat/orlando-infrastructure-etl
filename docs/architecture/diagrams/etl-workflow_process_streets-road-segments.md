---
diagram_id: AD-0006
title: "Streets → road_segments"
owner_document: docs/architecture/etl-workflow.md
---

# Streets → road_segments

Authoritative source of diagram `AD-0006` (former catalog ID `etl-workflow/streets--road_segments`), owned by and shown in
[etl-workflow.md](../etl-workflow.md#streets--road_segments). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart TD
  %% diagram-type: process
  S0(["python extractors/load_orlando_streets.py<br/>WRITES: needs approval"]) --> S1["load_dotenv() at import"]
  S1 --> S2["get_all_ids(): POST returnIdsOnly"]
  S2 --> S3["Connect to Neon immediately"]
  S3 --> S4["For each batch of 200:<br/>download GeoJSON"]
  S4 --> S5{"Returned IDs ==<br/>requested IDs?"}
  S5 -->|"no"| SX["RuntimeError<br/>(earlier batches already committed)"]
  S5 -->|"yes"| S6["UPSERT each feature<br/>skip + count null geometry"]
  S6 --> S7["COMMIT this batch"]
  S7 --> S4
  S7 --> S8{"All IDs retrieved?"}
  S8 -->|"no"| SX
  S8 -->|"yes"| S9["Print summary<br/>(no database count check)"]
```
