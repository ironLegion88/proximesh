# Event envelope, provenance rules, command envelope, run manifest, claim ledger and recording layout

Status: **PROPOSED — not approved.** Interface index IDs: IF-08, IF-09. Defining tasks: DASH-01, EVAL-02.

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4. PROPOSED contracts

Status of every contract here: PROPOSED, unapproved. They must be reconciled with the protocol workstream's wire format and with Q06.

### 4.1 Event envelope `proximesh.event/1`

Principles:
1. One envelope for live, recorded, simulated, mock and ground-truth data.
2. The host adds metadata and never rewrites source fields.
3. Every timestamp names its clock domain.
4. Provenance is explicit data, not inferred from the source name (unlike the FleetMesh dashboard prototype, source S10 in PROVENANCE.md, which inferred it from a `mock-` name prefix).
5. Unknown fields are preserved.
6. The envelope is a host-side representation. Embedded nodes never need to produce JSON.

```jsonc
{
  "schema": "proximesh.event/1",          // name + MAJOR; breaking change => /2
  "schema_minor": 0,                       // additive changes only
  "event_id": "R-EXP06-20261215T101530Z-865d11e-a1:000123456", // <session or run>:<host_seq>
  "session_id": "L-20261215T101500Z",      // host session (live/mock/sim/replay)
  "run_id": "R-EXP06-20261215T101530Z-865d11e-a1",   // null when not recording
  "host_seq": 123456,                      // strictly increasing per session, assigned at ingest
  "type": "range.obs",                     // catalogue below
  "source": {
    "node_id": 3, "role": "reference",     // as reported by the node; null for host/sim
    "fw_build": "sha256:…", "hw": "glyph-s3+dwm3001cdk",
    "via": {"gateway": 7, "adapter": "pm-wire-v1", "hops": 2}  // path into the host
  },
  "provenance": {
    "origin": "LIVE_HARDWARE",             // LIVE_HARDWARE | INSTRUMENT | SIMULATED | MOCK
    "derivation": "RAW",                   // RAW | NODE_DERIVED | HOST_DERIVED
    "derived_by": null,                    // e.g. "host.gdop@<sha>" when HOST_DERIVED
    "derived_from": null,                  // event_ids or run_id the derivation used
    "sim": null,                           // {"tier":"ILLUSTRATIVE|ENGINEERING|CALIBRATED","model":"…@sha","seed":1,"assumptions_ref":"…"}
    "replay": null                         // {"run_id":"…","speed":2.0} when re-published from a recording => display RECORDED
  },
  "time": {
    "acq":    {"t": 81234567, "unit": "us", "domain": "node3.mono"},   // acquisition (null if not applicable)
    "src_tx": {"t": 81234890, "unit": "us", "domain": "node3.mono"},   // optional
    "gw_rx":  {"t": 99887766, "unit": "us", "domain": "node7.mono"},   // optional
    "host_rx_mono_ns": 523456789012,       // host monotonic
    "host_rx_wall": "2026-12-15T10:15:30.123456Z",
    "age_reported_ms": 37, "age_basis": "ACQUISITION",   // ACQUISITION | LOCAL_RECEIPT | UNKNOWN
    "sync": {"offset_ms": null, "uncertainty_ms": null, "method": null}
  },
  "seq": {"node_seq": 991, "msg_id": "3:991"},
  "quality": {"status": "VALID"},          // VALID | DEGRADED | LOST | INVALID (+ type-specific fields)
  "payload": { }                           // type-specific, units in field names (_mm, _ms, _mv)
}
```

**Event type catalogue (v1)**: `node.boot` (build hash, reset reason), `node.status` (FR-01, FR-06), `link.neighbor` (FR-06: peer, RSSI, last-seen age, loss), `range.obs` (FR-05: pair, raw_mm, quality, reference identity, rejected-with-reason), `pose.est` (FR-04/05: mobile, x/y mm, uncertainty, VALID/DEGRADED/LOST, references used, oldest/newest acquisition), `msg.tx|fwd|rx|drop` (FR-07: msg_id, src, dst, hop, ttl; drop reason DUPLICATE / EXPIRED / QUEUE_FULL / NO_ROUTE / GATE_DENIED), `route.update`, `gate.decision` (X02: threshold, distance, age, decision, reason), `zone.request|grant|deny|release|state` and `vehicle.watchdog` (FR-08 to FR-10), `diag.timing|resources` (NFR: queue high-water, drops, heap minimum, loop period, missed updates), `power.sample`, `fault.injected` (operator) and `fault.detected` (system), `cmd.request|ack|reject`, `exp.marker` (phase markers, sync flashes), `gt.sample` (INSTRUMENT), `gw.status`, `session.state`, `ingest.invalid` (raw bytes retained), `sim.meta`.

**Mapping from embedded telemetry without creating a dependency:**
- The node emits compact frames in the protocol workstream's wire format, at a bounded rate, in the lowest-priority monitoring class (ED-39).
- The gateway wraps each frame verbatim with `gw_rx` and forwards it without interpretation. If the serial TX buffer is full, it drops the oldest frame and counts the drop in `gw.status`.
- The host adapter decodes it with the versioned decoder (shared protocol test vectors), builds the envelope, validates it, and publishes.
- No reply is required for any frame. Commands (ED-39) flow on a separate logical channel.
- Legacy adapter (`legacy-v04-text`): maps `SERIAL_STATUS` to `node.status` + `range.obs` (`age_basis` LOCAL_RECEIPT on Node 2, ACQUISITION-unknown on Node 1, `quality.status` from FRESH) and `SERIAL_INFO` to `node.status`. This allows dashboard development against existing v0.4 hardware without new firmware.

**Versioning and validation:**
- Pydantic v2 models are the source of truth. `model_json_schema()` generates `schemas/proximesh.event.v1.json` (JSON Schema 2020-12), committed and hash-referenced in run manifests.
- `jsonschema` 4.26 validates in tests (strict: failure fails the test) and at ingest in live mode (warn: invalid input becomes `ingest.invalid` with the raw bytes, never silently dropped).
- The minor version adds optional fields only. Readers ignore unknown fields, and a major bump requires a recorded migration script for existing evidence.
- Payload schemas per `type` are versioned with the envelope minor.

### 4.2 Provenance display rules

| Envelope state | Display class (badge text) | Encoding (not colour alone) |
|---|---|---|
| origin LIVE_HARDWARE, derivation RAW or NODE_DERIVED, no replay | LIVE_HARDWARE ("LIVE" / "LIVE · node-computed") | solid border |
| derivation HOST_DERIVED | DERIVED ("DERIVED · <derived_by> · from <origin>") | dashed border |
| replay set | RECORDED ("RECORDED <run_id> <date>"); DERIVED from recorded shows "DERIVED · from RECORDED <run_id>" | band colour plus a "RECORDED" word on every panel |
| origin SIMULATED, sim.tier ENGINEERING / CALIBRATED | SIMULATED-ENGINEERING / SIMULATED-CALIBRATED | permanent banner, model@sha and seed in footer |
| origin SIMULATED, sim.tier ILLUSTRATIVE | ILLUSTRATIVE ("ILLUSTRATIVE — not evidence") | diagonal hatch, permanent banner |
| origin MOCK | MOCK ("MOCK DATA — interface test only") | heavy hatch, session band |
| origin INSTRUMENT | GROUND_TRUTH ("GROUND TRUTH · camera/survey · σ≈…") | distinct marker shape |

The panel class is the weakest of its inputs, in the order LIVE > DERIVED > RECORDED > SIM-CALIBRATED > SIM-ENGINEERING > ILLUSTRATIVE > MOCK. A panel never shows a numeric zero for MISSING. Stale values show their age and are dimmed and hatched. A DISCONNECTED session overlays every live panel.

### 4.3 Command envelope (ED-39, P1 only)

`{cmd_id, class: C0|C1|C2, issuer_session, target_node, action, params, issued_host_wall, expiry_ms, seq, requires_ack: true, arm_token?}`. The node replies `cmd.ack` or `cmd.reject` with a reason (EXPIRED, NOT_ARMED, UNKNOWN_ACTION, RATE_LIMITED, DUPLICATE). C2 actions carry `duration_ms` and revert node-side when it elapses. C3 is not representable in the dashboard command schema, by design.

### 4.4 Run manifest `proximesh.run/1` (JSON; generated, frozen, appended)

| Group | Fields |
|---|---|
| Identity | run_id, class (R/P/H/D/S/V), experiment_id, attempt, status (PLANNED/RUNNING/COMPLETED/ABORTED/INVALID/EXCLUDED), exclusion_rule_id, superseded_by |
| Predeclaration | definition_path, definition_sha256 (committed before run), acceptance_ids, exclusion_rules_version, frozen_at (UTC) |
| Time | start_utc, end_utc, timezone note, host clock source |
| Roles | operator_role, observer_role, reviewer_role (roles or pseudonyms only, no names in public artifacts) |
| Software | proximesh_sha + dirty flag (must be false), ugv_sha + dirty (if used), host/dashboard version, analysis_sha (filled at analysis), python_version, package lock hash, schema ids and hashes |
| Firmware | per node: build artifact sha256, source sha, toolchain and SDK versions (Arduino-ESP32/IDF, Qorvo SDK, BU03 AT config dump hash), config/NVS hash, node_id, role |
| Hardware allocation | per node: board label/serial, board revision, UWB module vendor/serial, antenna orientation, mount/height, power source (battery ID, start voltage, or USB-tethered), display variant |
| Geometry | frame definition, registration_id, reference coordinates (x, y, z antenna) with survey method and σ, test-point list, routes, zones |
| Environment | venue ID (no addresses), indoor/outdoor, LOS class (UNOBSTRUCTED/OBSTRUCTED + description), people present, obstacles, ESP-NOW channel, observed Wi-Fi channels (scan summary), temperature if measured |
| Ground truth | method (survey/camera/known-path), instrument ID, calibration run ID, sync method, estimated σ |
| Clock sync | method, offsets per node, uncertainty |
| Workload and config | rates, scheduler config, expiry (500 ms), gate threshold, routing parameters, monitoring budget, fault schedule (planned) |
| Data files | list of {role (raw-serial / events / camera / logic / power / notes), relative path or release-asset name, bytes, sha256, storage tier, privacy flag} |
| As-run | deviations, incidents, injected faults (actual), operator notes, appended entries with UTC |
| Publication | contains_personal_data, publication_allowed, licence |

### 4.5 Claim ledger `proximesh.claims/1` (extends `templates/claim.md`)

| Field | Content |
|---|---|
| claim_id | `C-###`, stable |
| wording | exact sentence as published; `wording_constraints` (for example "must state unobstructed, venue V, single session") |
| locations | report section/anchor, slide number, figure ID, dashboard caption |
| class | IMPLEMENTED / OBSERVED / MEASURED / DERIVED / SIMULATED / PROPOSED / TARGET |
| requirements | FR/NFR/scope IDs |
| evidence | evidence register IDs (E-##) |
| runs | run IDs, including failed/excluded ones relevant to the claim |
| artifacts | file hashes (manifest, summary JSON, figure) |
| conditions | geometry, LOS class, configuration, firmware build |
| metric | name, estimator, n (valid/attempted/excluded), value, unit, CI method and interval |
| target_comparison | MET / NOT_MET / NOT_EVALUATED (+ reason) |
| limitations | uncertainty sources, threats to validity |
| review | reviewer role, reviewed revision, disposition APPROVED / REVISE / REJECTED, date; history |

### 4.6 Recording layout (proposal; paths subject to the plan)

`evidence/runs/<run_id>/{manifest.json, SHA256SUMS, events-000.jsonl.gz, raw/serial-<port-role>-000.log.gz, notes.md, assets.json}`; `evaluation/experiments/EXP-xx/{definition.md, analysis/}`; `evidence/claims/claims.json`; `evaluation/qa-register.json`; simulation outputs under `sim/out/<scenario>/<model_sha>/seed<k>/` (not committed except curated, hashed summaries).

---
