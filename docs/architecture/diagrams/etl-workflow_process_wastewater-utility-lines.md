---
diagram_id: AD-0007
title: "Wastewater → utility_lines"
owner_document: docs/architecture/etl-workflow.md
---

# Wastewater → utility_lines

Authoritative source of diagram `AD-0007` (former catalog ID `etl-workflow/wastewater--utility_lines`), owned by and shown in
[etl-workflow.md](../etl-workflow.md#wastewater--utility_lines). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart TD
  %% diagram-type: process
  W0(["python extractors/load_orlando_wastewater.py<br/>[--full] [--write]"]) --> W1["Load root .env,<br/>require DATABASE_URL"]
  W1 --> W2["get_ids(): GET returnIdsOnly<br/>User-Agent set, 4 attempts"]
  W2 --> W3["Select 5 IDs, or all with --full"]
  W3 --> W4{"--write?"}
  W4 -->|"no (default)"| WD["DRY RUN: print, return<br/>no database connection (T-51)"]
  W4 -->|"yes, user approved"| W5["Connect to Neon"]
  W5 --> W6["CREATE EXTENSION / TABLE / INDEX<br/>IF NOT EXISTS"]
  W6 --> W7["For each batch of 200:<br/>get_features + ID check"]
  W7 --> W8["UPSERT, null geometry<br/>written as NULL geom"]
  W8 --> W9["COMMIT this batch"]
  W9 --> W7
  W9 --> W10["COUNT(*) for source_system"]
  W10 --> W11{"--full and count<br/>differs from API?"}
  W11 -->|"yes"| WW["Print WARNING<br/>(stale or deleted source rows?)"]
  W11 -->|"no"| WF["Finished"]
```
