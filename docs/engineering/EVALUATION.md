# Research directions and evidence methodology

Current engineering context derived from the reviewed archive, 2026-12-06. Baseline `e768de90d778c6c234ebf7894ed15da9180b4a33`. Source IDs in PROVENANCE.md. Existing implementation facts refer to that baseline, not future code.

No comprehensive ProxiMesh prior-art review has been performed. Defer academic novelty review and paper preparation until course core stable. Engineering investigation of SDK, radio interoperability, interfaces, estimation and networking is necessary; not the same as a comprehensive literature review. Earlier vendor references and suggestions retained in S06; not reverified bibliography. No novelty, publication or patent claim.

Historical central questions: map physical proximity to embedded network behavior under mobility, RF loss, memory, timing and energy. v0.4 physical gate accuracy and interruption responsiveness. Final spec (S02 §8) asks whether measurement selection and update forwarding improve coordination under fixed sensing and communication budgets. Compare fixed vs nearest-k and geometry/quality-aware reference selection; proximity vs delivery/hop/energy-aware forwarding; latest position vs age/uncertainty-aware coordination; equivalent budgets where applicable. Local k-NN depends on fresh available observations; nearest references may not give best geometry. Additional historical RSSI vs UWB, minimum hop/distance/link/energy cost, adaptive ranging and duty cycling, coordinator replacement, UWB/SLAM fusion, all-UWB architecture, consolidation onto UWB controllers. Research hypotheses not results. Heterogeneous Jetson/ESP32 resource-sharing evaluation a later suggestion, not mandatory course research.

| Measurement family | Historical proposed metrics |
|---|---|
| Ranging | Error distribution, RMSE, orientation/distance, availability, LOS/NLOS, interoperability role reversal |
| Localization | Median/p95 error, update rate, valid/degraded/lost, independent ground truth, reference geometry |
| Gate | Admission/rejection, cutoff uncertainty, interruption latency, stale observation behavior |
| Communication | End-to-end latency, delivery ratio, hops, forwarding overhead, retries, throughput, duplicate suppression, convergence/recovery |
| Embedded | CPU/task timing, queue drops, missed updates, memory/heap/stack, UI responsiveness, flash write effects |
| Power | Current/power, battery runtime, sensing/communication costs; energy/MB only if file app tested |
| Coordination | Crossing outcomes, waiting, conflicting grants, clearance, timeouts, failure recovery |

Retain original test procedure and reported results separately. Ground truth from surveyed points and independent dynamic reference; no assumption that raw UWB itself is ground truth. Obstructed and unobstructed tests separate; induced failures clearly identified. Record acquisition time/consumer age with clock uncertainty. Quantitative performance targets in [03](SPECIFICATION.md) not achieved evidence. Define acceptance and exclusions before run, freeze experiment configuration, retain failures and retries, exact versioned hardware/firmware/geometry/environment, immutable run ID, raw traces/analysis source and reproducible commands. Compare equivalent resource budgets and distinguish measured from derived and simulated. Human maintains ownership of methodology and conclusion; independent evidence auditor verifies claim-to-result. No new experiments selected in export.

## Resource pointers (historical references; verify versions before use)
- Espressif ESP-NOW programming guide: https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32/api-reference/network/esp_now.html
- FreeRTOS ESP-IDF guide: https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/system/freertos_idf.html
- Ai-Thinker BU03 documentation: https://docs.ai-thinker.com/en/uwb_1/index.html
- Glyph overview: https://learn.pcbcupid.com/documentation/modules/glyph/glyph-esp32s3/glyph-s3-overview
- Qorvo DWM3001CDK SDK and hardware documentation: locate exact release during engineering investigation; not pinned here.
- External refs S09/S10/S11/S14 in source registry. Original conversation citation tokens are historical UI references and may no longer resolve; do not treat them as stable bibliographic links.
