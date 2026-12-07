# core/net: pm_net mesh library

Portable C99 mesh layer used by the node app and the coordinator, car and UGV-link lanes.
Public header: `include/pm_net.h`. Time and I/O are injected; there is no dynamic allocation
(all tables are fixed-size members of `pm_net`, sized by `PM_NET_*` macros).

| Feature | Behaviour |
|---|---|
| Dedup | per origin `{epoch, highest seq, 64-bit window}`; new epoch resets; 64 behind is stale; entries expire after 30 s |
| Hop / expiry | forward only if `hop_count + 1 < hop_limit`; drop when `age_ms >= lifetime_ms`; residence time is added to `age_ms` when forwarding |
| Neighbours | HELLO (hop limit 1) every second; a neighbour is live for 3.5 s after any frame; RSSI, role, PDR over the last 16 periods |
| Flooding | broadcast frames are re-sent once per node after 0..6 ms jitter; `fwd_policy` callback can veto; `cfg.forward = 0` disables relaying |
| Unicast | the first copy of each origin's frames teaches a reverse-path next hop; unknown or dead routes fall back to flooding |
| Commands | `pm_net_send_cmd` sets E2E_ACK_REQ; retransmits (same seq, IS_RETX, flooded) at 150, 300, 600... ms until ACK or lifetime; the receiver delivers once and re-ACKs retransmissions |

Retransmitted duplicates are passed on at most once per 100 ms so a relay can repair a loss
downstream without a flood echo storm.

Host tests (`tests/test_net.c`) run on a seeded discrete-event simulator (`tests/pm_net_sim.h`):
dedup windows, header checks, hop limit, 4-node line relay, diamond duplicates, neighbour table,
command/ACK exactly-once under loss, expiry and backoff, and recovery after a node drops out.

    cmake -S . -B build/host && cmake --build build/host && ctest --test-dir build/host --output-on-failure
