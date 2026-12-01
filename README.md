# Orlando Infrastructure Integration & Decision Support Platform

An experimental infrastructure data integration and decision-support platform exploring how municipalities can coordinate infrastructure maintenance, reduce redundant construction, improve capital planning, and make better use of existing infrastructure data.

## Overview

Municipal infrastructure is managed across multiple departments, organizations, software platforms, and independent data systems.

Transportation departments manage road conditions. Utilities manage underground infrastructure. Maintenance teams track inspections and service requests. Capital planning departments manage budgets, schedules, and future investments.

Although these systems represent interconnected physical infrastructure, their data and operational workflows are often managed independently.

This project explores how these systems can be connected to support coordinated infrastructure management and more informed municipal decision-making.

Using Orlando, Florida, as a geographic case study, the platform investigates the technical, operational, and financial opportunities associated with integrating infrastructure data.

## The Problem

A municipality may resurface a road without knowing that underground wastewater infrastructure beneath that same road requires replacement in the near future.

This can result in:

- Redundant construction and excavation.
- Premature removal of newly constructed infrastructure.
- Increased maintenance and capital expenditures.
- Repeated traffic disruptions.
- Inefficient allocation of municipal resources.
- Missed opportunities for interdepartmental coordination.

These challenges are not exclusively engineering problems. They are also problems of data interoperability, organizational coordination, information accessibility, and decision-making.

## Project Objectives

The project is designed to explore how municipalities could:

- Integrate infrastructure data from independent source systems.
- Establish relationships between aboveground and underground assets.
- Identify infrastructure maintenance and replacement needs.
- Evaluate infrastructure condition, deterioration, and operational risk.
- Identify spatially and temporally overlapping maintenance activities.
- Evaluate opportunities for coordinated construction.
- Compare alternative intervention schedules.
- Estimate potential financial savings and operational consequences.
- Prioritize infrastructure investments using configurable municipal policies.
- Communicate recommendations through an accessible decision-support interface.

## Dig Once Strategy

The initial application of the platform focuses on a **Dig Once** approach to infrastructure maintenance.

Rather than evaluating road resurfacing and underground utility replacement independently, the platform investigates whether these activities can be coordinated into a single intervention.

Potential coordination opportunities are evaluated against engineering constraints, infrastructure condition, intervention urgency, scheduling compatibility, financial considerations, and public impact.

The objective is not simply to identify overlapping infrastructure, but to determine whether coordinating maintenance activities represents a technically feasible, financially beneficial, and operationally responsible decision.

## System Architecture

The platform is organized around several interconnected system layers.

| Layer | Responsibility |
|---|---|
| Source Systems | Municipal GIS, asset inventories, inspections, maintenance records, sensor data, and external datasets. |
| Data Integration | Data extraction, transformation, validation, normalization, and ingestion. |
| Infrastructure Data Model | Structured representation of physical assets, attributes, and relationships. |
| Spatial Analysis | Identification of geographic relationships between infrastructure assets. |
| Infrastructure Assessment | Evaluation of asset condition, maintenance needs, deterioration, and risk. |
| Decision Engine | Evaluation of coordination opportunities, constraints, costs, and prioritization criteria. |
| Application Interface | Visualization, scenario analysis, infrastructure exploration, and decision support. |
| Governance and Traceability | Documentation of data provenance, assumptions, system requirements, and decision logic. |

## Infrastructure Data

The project explores the integration of multiple infrastructure and operational datasets, including:

| Data Domain | Examples |
|---|---|
| Transportation | Road centerlines, pavement segments, road classifications. |
| Pavement Condition | Condition ratings, deterioration, potholes, surface defects. |
| Wastewater | Underground pipes, manholes, network connectivity, asset characteristics. |
| Asset Inspections | Inspection records, observed defects, maintenance recommendations. |
| IoT and Telemetry | Sensor measurements, operational conditions, historical observations. |
| Maintenance | Work orders, repair activities, intervention history. |
| Capital Planning | Proposed projects, construction schedules, budgets. |
| Financial | Construction costs, maintenance costs, potential coordination savings. |
| Environmental | Weather, rainfall, and other external operating conditions. |
| Public Impact | Traffic volumes, accessibility, and potential construction disruptions. |

Data availability varies across these domains.

The project distinguishes between three primary categories of data:

- **Real:** Data obtained from existing public or authorized source systems.
- **Synthetic:** Simulated data used to represent information that is unavailable or inaccessible.
- **Derived:** Data generated through spatial analysis, transformation, calculation, or relationships between existing datasets.

Synthetic information is identified explicitly and is not presented as actual municipal infrastructure conditions.

## Decision Support

The proposed decision-support workflow evaluates infrastructure coordination opportunities through the following stages:

1. Identify infrastructure maintenance needs.
2. Identify spatial and temporal relationships between proposed interventions.
3. Generate potential coordination opportunities.
4. Evaluate alternative intervention schedules.
5. Assess engineering and operational constraints.
6. Evaluate incremental risk associated with delaying or accelerating maintenance.
7. Estimate potential coordination savings.
8. Calculate prioritization scores.
9. Evaluate budget and resource constraints.
10. Present recommendations for human review.

The platform is intended to support professional decision-making rather than replace engineering judgment or municipal approval processes.

### Configurable Prioritization

Municipalities may have different operational priorities, financial constraints, and infrastructure management policies.

The proposed platform allows prioritization criteria to be configured according to organizational objectives.

An illustrative weighting model is:

| Criterion | Weight |
|---|---:|
| Potential cost savings | 30% |
| Wastewater infrastructure urgency | 25% |
| Pavement maintenance urgency | 20% |
| Schedule compatibility | 15% |
| Public impact | 10% |
| **Total** | **100%** |

These weights are illustrative and do not represent an official City of Orlando prioritization policy.

Engineering and safety constraints remain independent of adjustable prioritization preferences.

## Systems Engineering Approach

This project approaches infrastructure integration as a systems engineering problem rather than exclusively a software development exercise.

Development incorporates:

- Business and operational requirements analysis.
- Source system identification.
- Data dictionaries and data profiling.
- Conceptual and logical data modeling.
- Entity relationship modeling.
- Data interoperability and integration.
- Spatial relationship analysis.
- Business process modeling.
- Requirements traceability.
- System architecture.
- Feature specification.
- Automated testing and validation.
- Technical documentation.
- Change impact analysis.

The intention is to maintain traceability between the original infrastructure management problem, the information required to address it, and the software functionality developed to support it.

## Development Tooling

The repository includes supporting development tools created to manage the complexity of the platform's design and implementation.

### Feature Designer

A custom Visual Studio Code extension for designing, documenting, and managing software features.

Capabilities include:

- Structured feature documentation.
- Mermaid diagram creation and editing.
- Draw.io visual diagram editing.
- Centralized diagram registration.
- Stable diagram identifiers.
- Diagram reuse across documents.
- Source synchronization.
- Conflict detection.
- File rename and move integration.
- Transaction recovery.

### Impact Analysis Engine

A repository-level change impact analysis tool designed to identify relationships between system components, documentation, configuration, and implementation changes.

### Design Tooling

Supporting command-line tools for managing feature specifications, architecture diagrams, documentation indexes, registry validation, and design consistency.

These tools support a structured, traceable, and testable development process.

## Technology

The project uses technologies across several technical domains.

| Domain | Technologies |
|---|---|
| Data Engineering | Python, ETL pipelines, data validation |
| Geospatial | ArcGIS REST services, QGIS, GeoJSON |
| Database | PostgreSQL, PostGIS |
| Application Development | TypeScript, React, Next.js |
| Mapping | MapLibre GL |
| System Modeling | Mermaid, draw.io, entity relationship diagrams |
| Development Environment | Visual Studio Code, Git, GitHub |
| Development Tooling | Custom Python CLI tools and VS Code extensions |

## Project Status

**Active development — experimental research and engineering prototype.**

The project is being developed incrementally, beginning with foundational data integration, system architecture, development tooling, and infrastructure modeling.

The completed development tooling provides the foundation for subsequent implementation of infrastructure assessment, maintenance coordination, decision-support logic, and municipal-facing application features.

The repository contains a combination of implemented functionality, architectural specifications, proposed capabilities, experimental workflows, and supporting documentation.

## Long-Term Vision

Although the initial application focuses on coordinated road and wastewater infrastructure maintenance, the broader objective is to explore how interconnected physical infrastructure can be represented and managed through interoperable digital systems.

Potential future applications include:

- Water distribution infrastructure.
- Stormwater management.
- Electrical and telecommunications infrastructure.
- Transportation networks.
- Capital improvement planning.
- Construction coordination.
- Infrastructure asset management.
- Cross-departmental municipal workflows.
- Integrated urban infrastructure information models.

The long-term direction is toward a more connected representation of the built environment, where infrastructure assets, operational systems, organizational responsibilities, and decision-making processes can be understood in relation to one another.

## Documentation

- [System Architecture](docs/architecture/)
- [Feature Designs](designs/features/)
- [Diagram Library](designs/diagrams/)
- [Design Decisions](designs/DECISIONS.md)
- [Design Tooling](designs/README.md)
- [Feature Designer](tools/feature-designer/)
- [Development Task Board](docs/agents/task-board.md)

## About This Project

This is an independent research and development project exploring the intersection of:

- Built environment technology.
- Infrastructure management.
- Data engineering and interoperability.
- Systems architecture.
- Geospatial information systems.
- Municipal operations.
- Decision-support software.

The project is developed as part of a broader interest in connecting physical infrastructure, digital information, organizational workflows, and operational decision-making.

## Disclaimer

This project is an independent experimental initiative and is not affiliated with, commissioned by, or endorsed by the City of Orlando.

Public datasets are used for research and demonstration purposes. Synthetic datasets, financial estimates, engineering assumptions, and proposed decision-making models are illustrative unless explicitly identified otherwise.

The platform is not intended to provide certified engineering assessments or replace qualified infrastructure professionals.

## Author

**Adrian Farhat**

Independent research and development in built environment technology, systems integration, and infrastructure information systems.

[ATBE — Atlas Technologies for the Built Environment](https://atbe.io)
