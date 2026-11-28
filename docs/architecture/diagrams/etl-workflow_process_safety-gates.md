---
diagram_id: AD-0009
title: "Safety gates"
owner_document: docs/architecture/etl-workflow.md
---

# Safety gates

Authoritative source of diagram `AD-0009` (former catalog ID `etl-workflow/safety-gates`), owned by and shown in
[etl-workflow.md](../etl-workflow.md#safety-gates). Edit the diagram here. The copy in that
document is generated from this file and is never edited by hand (see
[conventions.md section 5](../conventions.md#5-branch-docs-workflow)).

```mermaid
flowchart TD
  %% diagram-type: process
  Q(["Someone wants to run a script"]) --> K{"Which script?"}
  K -->|"database/test_connection.py"| RO["Read-only session:<br/>conn.read_only = True (T-50).<br/>Live run still awaits user approval."]
  K -->|"wastewater, no --write"| DRY["Dry run: no DB connection.<br/>One public ArcGIS GET."]
  K -->|"wastewater --write,<br/>streets, manholes"| AP{"Explicit user approval?<br/>(CLAUDE.md rule 2)"}
  AP -->|"no"| STOP["Do not run"]
  AP -->|"yes"| RUN["Run: upserts overwrite<br/>real rows in public"]
```
