---
diagram_id: AD-0005
title: "The common pattern"
owner_document: docs/architecture/etl-workflow.md
---

# The common pattern

Authoritative source of diagram `AD-0005` (former catalog ID `etl-workflow/the-common-pattern`), owned by and shown in
[etl-workflow.md](../etl-workflow.md#the-common-pattern). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart LR
  %% diagram-type: process
  A["1. Ask ArcGIS for<br/>all OBJECTIDs<br/>(manholes: pages by offset instead)"] --> B["2. Download features<br/>(manholes: all first;<br/>streets, wastewater: per batch)"]
  B --> C["3. Validate IDs and geometry<br/>(manholes: IDs present and unique,<br/>plus strict Point and coordinate checks;<br/>no comparison with ArcGIS)"]
  C --> D{"4. Safety gate:<br/>allowed to write?<br/>(wastewater only today; T-61)"}
  D -->|"no"| E["Dry run:<br/>print counts, stop"]
  D -->|"yes, user approved"| F["5. Connect to Neon"]
  F --> G["6. DDL<br/>CREATE ... IF NOT EXISTS"]
  G --> H["7. UPSERT rows,<br/>COMMIT"]
  H --> I["8. Count check"]
```
