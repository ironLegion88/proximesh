# Architecture and subsystem boundaries

Current engineering context derived from the reviewed archive, 2026-12-06. Baseline `e768de90d778c6c234ebf7894ed15da9180b4a33`. Source IDs in PROVENANCE.md. Existing implementation facts refer to that baseline, not future code.

## Responsibilities
Physical measurement firmware on UWB module produces observation data. ESP32 (or Linux runtime on supported external node) maintains neighbor state, estimation where configured, network communication and application policy. Raw ranges must retain origin, acquisition time, units, reference identity, quality and clock domain; estimates distinguish validity, age and uncertainty; missing observations explicit. Separate radio reachability, ranging coverage, spatial validity and service topology; policy graph restricts eligible interactions. Reference coordinates and antenna heights surveyed; relocation invalidates registration. No assumptions of all-pairs ranges or direct BU03/Qorvo compatibility.

```mermaid
flowchart TB
  U[UWB measurement modules] --> H[Platform adapters]
  H --> C[Portable protocol and spatial logic]
  C --> N[Distributed communication and neighbor state]
  C --> S[Spatial estimation and contextual services]
  N --> S
  S --> A[Application services and coordination]
  S --> API[Documented raw and derived service API]
  A --> API
  API --> R[External robot navigation]
  API --> D[Monitoring and presentation dashboard]
```
Reconstructed responsibility diagram; exact component and build boundaries open. Shared code candidate, no final language/stack mandated. ESP32 constrained runtime remains standalone; Jetson can host an additional native participant. Qorvo board includes its own nRF52833 and DW3110; timing-critical UWB stays there. BU03 existing factory-firmware UART interface differs. Preserve adapter variants, not assumptions of interchangeability. Laptop is observability/operational interface, not sole router, localization or coordination engine. One designated embedded coordinator may provide shared-zone service without centralizing all networking. New conflicting permissions require verified clearance; loss of coordinator prevents new grants, uncertain occupancy remains unresolved; local vehicle watchdog stops when permission expires. No safety-grade guarantee.

## Original visual assets
`assets/original/midterm/01_hardware.png` through `10_stop_and_wait.png` depict prototype hardware, discovery, UWB policy, range gate, transfer, sender/receiver state, concurrency and GUI threading. `assets/original/report/` retains Graphviz source and PNGs. `assets/original/final-architecture.png` depicts planned final architecture; original counts superseded. Existing repo source paths in S01. Original images are not updated in place; reconstructed diagrams are labeled. No native editable source for all PNGs was found; Mermaid renderings here are new conceptual diagrams, not exact historical reproductions.
