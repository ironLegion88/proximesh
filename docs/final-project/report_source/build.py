"""Build docs/final-project/ProxiMesh_Final_Project_Report.docx and .pdf.

    python build.py            # figures + docx + pdf (Word COM)
    python build.py --no-pdf   # skip the Word/PDF step

Needs matplotlib, Pillow, python-docx and pywin32. Recorded numbers come from data-recordings.json, which
analysis_recordings.py writes from the dashboard recordings (kept locally, not committed); host-test counts are
those of the suites run on revision e4d5c70.
"""
import json
import sys
from pathlib import Path

from docx.shared import Cm, Pt

import docx_helpers as H
from docx_helpers import figure, item, new_document, para, table, header_footer

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
OUT_DOCX = HERE.parent / "ProxiMesh_Final_Project_Report.docx"
OUT_PDF = HERE.parent / "ProxiMesh_Final_Project_Report.pdf"
TITLE = "ProxiMesh: Can a Few ESP32-S3 Boards Let Two Different Vehicles Share a Floor Without a Server?"
SUBTITLE = "Design and Implementation of an Infrastructure-Free UWB and ESP-NOW Platform for Lease-Based Shared-Zone Coordination"


def n(x):
    return f"{x:,}"


def pct(a, b, d=1):
    return f"{100 * a / b:.{d}f}"


def build_doc(R):
    ring, demo, tag, ugv = R["ring"], R["demo"], R["tag"], R["ugv_delivery"]
    sess = {s["file"]: s for s in R["sessions"]}
    ring_s, demo_s = sess["events-L-20261211T090051Z.jsonl"], sess["events-L-20261211T100303Z.jsonl"]
    ring_min, demo_min, tag_min = ring_s["duration_s"] / 60, demo_s["duration_s"] / 60, tag["duration_s"] / 60
    rhb, dhb = ring["heartbeat"], demo["heartbeat"]
    tv, nb = tag["validity"], tag["blocks"]
    rs = tag["reasons"]
    resid = sum(c for k, c in rs.items() if "RESIDUAL_HIGH" in k.split(","))
    resid_oob = sum(c for k, c in rs.items() if {"RESIDUAL_HIGH", "OUT_OF_BOUNDS"} <= set(k.split(",")))
    car = R["car_at_mark"]; car_valid = car["distinct_by_status"]["VALID"]
    ch = demo["coordinator_health"]["30"]; cht = sum(ch.values())
    ust = demo["position_streams"]["30"]
    per_min_ring = ring_s["events"] / ring_min; per_min_demo = demo_s["events"] / demo_min
    trk = tag["track"]
    q = lambda a, f: sorted(a)[int(f * (len(a) - 1))]
    xs, ys = [p[1] for p in trk], [p[2] for p in trk]
    spread_x, spread_y = q(xs, 0.95) - q(xs, 0.05), q(ys, 0.95) - q(ys, 0.05)
    pm = tag["validity_per_min"]
    vshare = lambda ms: sum(pm[str(m)].get("valid", 0) for m in ms if str(m) in pm) / sum(sum(pm[str(m)].values()) for m in ms if str(m) in pm)
    last = max(int(k) for k in pm)
    early, late = vshare(range(10)), vshare(range(30, last + 1))
    late_hi = sum(1 for m in range(30, last + 1) if str(m) in pm and pm[str(m)].get("valid", 0) / sum(pm[str(m)].values()) > 0.9)
    late_n = sum(1 for m in range(30, last + 1) if str(m) in pm)

    d = new_document()
    d.core_properties.title = TITLE
    d.core_properties.author = "Sarthak Rathi"
    d.core_properties.subject = SUBTITLE
    P = lambda t, **k: para(d, t, align="j", **k)
    header_footer(d, "PROXIMESH  /  SHARING A FLOOR WITHOUT A SERVER", "EMBEDDED SYSTEMS  -  PROJECT REPORT    |")

    # ================= front block =================
    d.add_paragraph(TITLE, style="Title")
    para(d, f"*{SUBTITLE}*", after=6, size=11)
    for k, v in [("Embedded Systems project report | December 2026", ""), ("Author", "Sarthak Rathi"), ("Institution", "Ashoka University"),
                 ("Nature of the work", "An original embedded systems design and implementation. The mesh, the zone coordinator and the positioning ran on ESP32-S3 and UWB boards; the demonstration car did not drive. Results recorded on the boards are kept separate from host tests and simulation throughout.")]:
        p = d.add_paragraph(); p.paragraph_format.space_after = Pt(1)
        if not v:
            H._run(p, k, bold=True, color=H.BLUE, font=H.HEAD, size=10)
        else:
            H._run(p, k + ": ", bold=True, color=H.BLUE, font=H.HEAD, size=10); H._run(p, v, size=10, font=H.HEAD)

    # ================= abstract =================
    d.add_heading("Abstract", 1)
    P("Two vehicles built separately, with different sensors and different software, have to take turns through one stretch of floor. The usual answer is a fleet server that tracks every vehicle and grants every move. I wanted to know whether a few small boards could do the same job with no server, router or laptop in the loop, and whether they would fail safely when a message, a position or the coordinator itself went missing.")
    P("I built ProxiMesh, a set of ESP32-S3 nodes that form an ESP-NOW mesh. Each vehicle works out its own position from Ultra-Wideband (UWB) ranges: the UGV solves a 2-D position from three Qorvo anchors, and a small demonstration car fuses one Ai-Thinker BU03 range with its wheel encoders along a fixed lane. A coordinator node grants the shared zone as a time-limited lease and broadcasts a permission to move every 150 ms, so a vehicle stops on its own when that permission stops arriving. The portable logic is in host-tested C99 libraries, which also drive a simulator. Around them sit the node, coordinator and car firmware, an observer dashboard, a car controller board made in the lab and printed enclosures.")
    P(f"On seven boards wired into a ring by allowed-link lists, the bridge received {pct(rhb['distinct'], rhb['expected'], 1)}% of the coordinator's {n(rhb['expected'])} heartbeats over {ring_min:.0f} minutes, with the vehicles three links away. At the arena demonstration, a Qorvo tag standing in for the UGV produced {tag['blocks_per_s']:.1f} fixes per second, {pct(tv['valid'], nb, 0)}% of them VALID with a median residual of {tag['rms_m_p50']:.2f} m, and {pct(ugv['bridge_distinct_not_lost'], ugv['runner_not_lost'])}% of its usable fixes reached the bridge through the mesh. Standing on its start mark in the ring session, the car held a VALID position from one BU03 range for {car['valid_span_min']:.0f} minutes, within {car['abs_s_mm_p95']} mm of the mark in 95% of estimates. During the demonstration its console showed ranges of 2.85 to 5.0 m where about 2.05 m was expected, the car stayed LOST, and the zone correctly stayed UNCERTAIN for the whole session, so no lease was granted live. The car controller board was assembled but did not drive. Host test suites with about 11,000 C checks and 358 Python tests pass, a random-walk explorer found no safety violation in 15,531 abstract states, and the simulator shows the lease logic recovering from a lost coordinator.")
    P("The communication and coordination layers worked on the boards, though how they hold up with moving vehicles is untested; positioning was the weak link. A design that fails closed can also look, from the floor, like a design that does nothing, unless it explains why it is waiting.")
    P("**Keywords:** embedded systems; ESP32-S3; ESP-NOW; multi-hop mesh; UWB positioning; two-way ranging; lease-based coordination; fail-safe design; shared-zone access; host testing; PCB fabrication.", after=4)

    # ================= 1 introduction =================
    d.add_heading("1. Introduction", 1)
    P("A warehouse aisle, a lab crossing or a hospital corridor can often take only one vehicle at a time. When every vehicle comes from one vendor, a fleet server usually tracks them all and hands out permission to move; interfaces such as VDA 5050 standardise the link between such a master control and its vehicles [4]. That arrangement has two weak points in small or mixed settings. The server and the network that reaches it become a single point of failure, and vehicles from different builders do not share its sensors, maps or software.")
    P("ProxiMesh asks whether a few small boards on the floor can do the job instead: ESP32-S3 nodes that talk to each other directly, one node that owns the shared zone, and vehicles that each work out their own position. I fixed four rules at the start, and every later choice follows from them. Each vehicle computes its own position and reports how far it trusts it. Permission to enter the zone is a lease that expires on its own. Permission to move at all must be renewed continuously, so silence means stop. The laptop watches and records but never decides.")
    P("The two vehicles are deliberately different. One is an unmanned ground vehicle (UGV) built separately by Sanchak Garg, with its own firmware and motor control [16]; the other is a small four-wheel car I built for the project, which follows a fixed taped lane. The project was organised around four questions.")
    item(d, "Q1", "Can an ESP-NOW mesh of ESP32-S3 boards carry state and acknowledged commands over several hops, reliably enough for coordination? (Sections 4 and 9)")
    item(d, "Q2", "Can each vehicle produce a position, and an honest statement of its quality, from low-cost UWB kits running their stock firmware? (Sections 5 and 9)")
    item(d, "Q3", "Can a coordinator on one node share a zone so that a lost message, a lost position or a lost coordinator stops the vehicles instead of letting them in? (Sections 6 and 7)")
    item(d, "Q4", "What does it take to build the vehicle electronics and the enclosures in a teaching lab? (Section 8)")
    P("The work has five contributions.", after=3)
    item(d, "1.", "**A portable mesh library and wire protocol.** Duplicate suppression, flooding, reverse-path unicast and end-to-end acknowledged commands over ESP-NOW, with one codec in C99 and Python (Section 4).")
    item(d, "2.", "**Positioning that states its own validity.** A 2-D multilateration solver that labels each fix VALID, DEGRADED or LOST, a one-dimensional route estimator for a lane-following car, and in-place calibration of the UWB references (Section 5).")
    item(d, "3.", "**Lease-based zone coordination that fails closed.** A coordinator and vehicle client with a persisted holder record, an UNCERTAIN state that only evidence or an operator can end, and an emergency stop, checked by unit tests, a random-walk explorer and a simulator that runs the same kernels (Sections 6 and 7).")
    item(d, "4.", "**Hardware made in the lab.** A Python-generated, single-sided car controller board, a printed four-wheel car and printed UWB anchor boxes (Section 8).")
    item(d, "5.", "**A recorded demonstration on real boards, with its failure explained.** Recordings of the mesh and of the arena, analysed into the numbers of Section 9, including why the zone never left UNCERTAIN.")
    P("**Scope.** The delivered system is smaller than the course specification set out: nine nodes, three vehicles, an outdoor site and direct ranging between the Qorvo and BU03 kits. Section 10 sets the two side by side.")
    P("**How to read the evidence.** Every result carries one of five labels. RECORDED numbers come from the dashboard's recordings of the boards on 11 December 2026. BENCH results were seen on the boards earlier and are quoted from the pull request in which they were logged; their raw logs were not kept. HOST-TESTED means a test suite on a PC exercised the real code. SIMULATED means the simulator ran the real coordination kernels in a modelled world. DESIGNED means a board or part passed its design checks. Appendix A lists the sources, and the code is public [20].")

    # ================= 2 v0.4 and related work =================
    d.add_heading("2. From v0.4 to ProxiMesh, and Related Work", 1)
    P("**The midterm prototype.** The midterm system, v0.4, was two ESP32-WROOM boards and two BU03 kits that allowed a file transfer only while a fresh UWB range put the boards within 2.00 m of each other [15]. It worked as a two-node demonstration, and its report named what it lacked: multi-hop relaying, more than two nodes, measurements of the ranging, and a move to the ESP32-S3. Three things carried over. ESP-NOW on a fixed channel remained the radio. The BU03 kits, whose UART frames v0.4 had parsed without a confirmed specification, became the car's ranging. And the idea that a physical measurement gates an action, but only while it is fresh, became the zone lease. The application changed from moving files between two people to moving vehicles through a shared space, which needed a mesh, positions and a coordinator. The v0.4 firmware is kept in the repository, and its 2 m rule survives as an illustrative simulator scenario.")
    P("**Leases.** Gray and Cheriton introduced leases as time-bounded grants that let a distributed system tolerate lost holders and lost messages [1], and the Chubby lock service uses them to keep a single holder through failures [2]. ProxiMesh applies the same idea to physical space: the coordinator grants an eight-second lease on the zone, and a holder that falls silent loses it. Unlike a lock on a file, an expired lease cannot simply free the zone, because the vehicle may still be standing in it. Section 6 explains how the zone stays blocked until positions show it empty.")
    P("**Intersection management.** Dresner and Stone's intersection manager grants space-time reservations to autonomous vehicles from a central agent [3]. ProxiMesh is much coarser, with one zone and one holder at a time, but it puts the manager on a microcontroller and specifies what happens when the manager, a message or a position is lost.")
    P("**Mesh routing.** Flooding with duplicate suppression, and routes learned from the reverse path of a flood, are long established in ad-hoc routing, for example in AODV [5]. ESP-NOW carries short connectionless frames between Espressif chips without an access point [6]; everything above that, including multi-hop delivery and acknowledgement, is ProxiMesh's own.")
    P("**UWB positioning.** Both UWB kits implement the IEEE 802.15.4z physical layer [8], and double-sided two-way ranging (DS-TWR) removes most of the clock-offset error from a range [7]. Indoor UWB positioning is well surveyed [9]. My concern was narrower: making a low-cost solver say when its answer should not be trusted, from its residuals and the dilution of precision of the anchor geometry [10].")

    # ================= 3 design =================
    d.add_heading("3. System Design", 1)
    P("The design follows from one principle: **a permission must lapse on its own.** Anything that lets a vehicle move, whether a lease on the zone or the general permission to drive, expires unless something keeps renewing it. The failure of a message, a board or a position estimate therefore ends in a stopped vehicle, not a moving one.")
    P("The system has five layers (Figure 1). UWB boards on stock vendor firmware produce ranges. Each vehicle turns its ranges into a position with a validity and an uncertainty. The mesh carries positions, requests and the coordinator's decisions between Glyph S3 nodes, which are ESP32-S3 boards running ESP-IDF 6.1.1. The coordinator node decides who may enter the zone. A bridge node passes everything it hears to a laptop dashboard, which records it and shows it. Table 1 lists the decisions that shaped this split and what each one gave up.")
    figure(d, FIG / "fig-architecture.png", 16.2, "Architecture as designed. The ranging boards run stock vendor firmware, each vehicle computes its own position, the coordinator node grants the zone over the mesh, and the dashboard only watches. In the arena demonstration a laptop ran the UGV's solver and a Glyph with the UGV firmware stood in for the UGV (Section 9).")
    table(d, ["Decision", "Main alternative", "Reason, and what it cost"], [
        ["Each vehicle computes its own position", "One solver on a laptop for both vehicles", "No laptop in the safety path, and each vehicle keeps its own sensors; the two vehicles produce different kinds of estimate"],
        ["Both UWB kits run stock vendor firmware and never range to each other", "Custom firmware for direct Qorvo-to-BU03 ranging (requirement FR-02)", "Took a research risk out of the demonstration; each vehicle needs references of its own kind"],
        ["One fixed ESP-NOW channel (channel 1)", "Channel scanning or an access point", "ESP-NOW peers must share a channel, and the UGV's own Wi-Fi link can share its radio only on a fixed one"],
        ["Permission as a lease, plus run_enable in a heartbeat every 150 ms that is valid for 500 ms", "One-shot GO and STOP commands", "A lost STOP cannot leave a vehicle moving; the price is continuous traffic and a stop whenever the coordinator is out of reach"],
        ["A missing or poor position counts as inside the zone", "Treat a vehicle without a position as absent", "Fails closed: a zone with an unaccounted-for vehicle is granted to no one, which is what happened at the demonstration"],
        ["Portable C99 libraries with thin ESP-IDF wrappers", "Logic written directly in the firmware", "The same kernels run in host tests, the explorer, the simulator and on the boards; the libraries cannot call the platform"],
        ["UWB references calibrated in place from ranges at marked points", "Survey with a tape measure", "Faster on a new floor, and the fit also estimates each anchor's range bias; it needs a few marked points"],
        ["The dashboard only observes", "The dashboard as the controller", "The laptop can crash without affecting safety; its few maintenance commands are answered by the bridge and need a PIN"],
        ["Single-sided boards generated from Python and etched in the lab", "Boards ordered from a fabricator", "Turnaround in a day instead of weeks; single-sided routing and hand assembly limit density"],
    ], [4.6, 4.4, 7.4], "Design decisions, the main alternative to each, and what each choice cost.", font_size=8, keep=True)

    # ================= 4 mesh =================
    d.add_heading("4. The Mesh", 1)
    d.add_heading("4.1 Frames and delivery", 2)
    P("Every frame starts with a 20-byte header (IF-WIRE version 2) that names the origin, its boot epoch and sequence number, the transmitting node, the destination, a hop limit and a lifetime; a whole frame is at most 250 bytes, so it fits one ESP-NOW payload on every peer. The codec exists in C99 and in Python, and both are tested against the same vectors (986 checks), so the dashboard decodes exactly what the firmware sends. Table 2 lists the message types.")
    table(d, ["Message", "Code", "Purpose"], [
        ["HELLO", "0x01", "Neighbour discovery, every second"],
        ["NEIGHBOR_REPORT", "0x02", "A node's neighbours with RSSI and delivery ratio, every 2 s"],
        ["RANGE_OBS", "0x10", "A raw range, kept for analysis"],
        ["POSITION_EST", "0x11", "A vehicle's position with its mode, validity, uncertainty and age"],
        ["ZONE_REQUEST, GRANT / WAIT", "0x31, 0x32", "A vehicle asks for the zone; the coordinator grants a lease or gives a reason to wait"],
        ["RENEW, RELEASE", "0x33, 0x35", "The holder extends its lease; the holder leaves, naming its lease"],
        ["COMMAND", "0x34", "An acknowledged command; STOP is the emergency stop"],
        ["CLEARANCE", "0x36", "The zone is confirmed empty after a holder left"],
        ["ZONE_STATUS", "0x37", "Zone state, holder, lease and run_enable, every 150 ms"],
        ["ACK", "0x3F", "End-to-end acknowledgement of a command"],
    ], [4.4, 2.2, 9.8], "Wire message types (IF-WIRE v2).", font_size=8.5, keep=True)
    P("A node accepts each frame once. For every origin it keeps the boot epoch, the highest sequence number and a 64-bit window of recent ones, and it forgets an origin after 30 s; a frame from a new epoch resets the window, so a rebooted node is heard again at once. Broadcast frames are flooded: each node rebroadcasts a new frame after a random delay of 0 to 6 ms, while its hop limit (4 by default) and lifetime (2000 ms by default) allow. Each flood also teaches every node the reverse path to its origin, so later unicast frames follow that route and fall back to flooding when no route is known. A command that needs confirmation is retransmitted until an end-to-end ACK arrives, with gaps that double from 150 ms to a cap of 1600 ms. A pending command expires with its lifetime, so with the default 2000 ms it is resent at 150, 450 and 1050 ms; the later retries, at 2250 and 3850 ms, need a longer lifetime.")
    d.add_heading("4.2 Seeing and shaping the topology", 2)
    P("On a lab bench every board hears every other, which hides multi-hop behaviour. Each node therefore holds an allowed-link list: a frame whose transmitter is not on it is dropped before any neighbour, route or duplicate processing, and with the lists set, seven boards on one bench behave as a ring. Nodes send HELLO every second, estimate each neighbour's delivery ratio over 16 periods and keep an RSSI average, and publish both in a NEIGHBOR_REPORT every 2 s; this is what the dashboard draws.")
    P(f"The bridge passes every frame it hears to the laptop over USB, wrapped with its receive time, sender and RSSI, inside serial frames protected by COBS [11] and a CRC-16. It forwards each copy before its own duplicate check. That makes flooding visible, but it also means raw event counts overstate traffic: the demonstration recording holds {ust['events'] / ust['distinct']:.1f} bridge events for every distinct UGV position. All numbers in this report are counted on distinct messages.")
    d.add_heading("4.3 The mesh on the boards", 2)
    figure(d, FIG / "fig-mesh-ring.png", 16.2, f"The mesh on seven boards, RECORDED in the {ring_min:.0f}-minute ring session. Left: the links allowed by the lists, with median RSSI from the neighbour reports, and each node's shortest path to the bridge. Right: how many relays each copy received at the bridge had passed; floods reach the bridge along longer paths as well as the shortest.")
    P(f"In the ring session the coordinator was two links from the bridge and both vehicles' Glyphs three (Figure 2). The bridge received {n(rhb['distinct'])} of the {n(rhb['expected'])} heartbeats the coordinator sent in that time ({pct(rhb['distinct'], rhb['expected'], 2)}%), {pct(rhb['copies']['2'], rhb['distinct'], 0)}% of them as two copies, one from each side of the ring ([[RECORDED]]). Median RSSI on the allowed links was between −20 and −47 dBm, and median delivery ratios between 0.81 and 1.0. The car's Glyph heard every node, as its own reports show, but the other nodes' lists kept it attached to the coordinator alone.")
    P("Two mesh faults are worth noting. On a Glyph at the default 100 Hz FreeRTOS tick, the node's 2 ms receive timeout rounded to zero ticks, so its main loop never blocked and the idle task's watchdog fired every 5 s; a 1000 Hz tick fixed it. And routes followed the first copy of a flood to arrive, which in a ring is not always the shortest; a later copy over fewer hops now shortens the stored route. Appendix C lists these with the other defects.")

    # ================= 5 positions =================
    d.add_heading("5. Positions on the Vehicles", 1)
    d.add_heading("5.1 The UGV: three Qorvo anchors and a 2-D solver", 2)
    P("The UGV carries a Qorvo DWM3001CDK [18] as a tag, and three more serve as anchors. All four run the stock QM33 SDK command-line image, configured for DS-TWR on channel 9, and the tag reports one block of three ranges every 200 ms. The vendor's output matched neither format the parser had been written for, so the first parser returned nothing. Rewritten against bench captures, it found 50 complete blocks in each capture, with per-anchor medians of 104, 107 and 364 cm against 110, 122 and 300 cm by tape, the last path running through desk clutter ([[BENCH]]).")
    P("The solver in `core/loc` starts from a linear least-squares solution and refines it with up to 20 Gauss-Newton iterations, using a range standard deviation of 0.10 m and the known antenna heights. Each fix then gets a validity from four tests (Table 3). With four or more anchors the solver can also drop the anchor that does not fit; with the three used here it cannot. On the UGV, `proximesh_ros` runs the solver on the Jetson, smooths the fixes with a constant-velocity Kalman filter [12] that gates outliers at 3.5 standard deviations, and passes each fix to the UGV's Glyph over the USB relay of the UGV's teleoperation link. It publishes estimates and constraints only, never motion commands.")
    table(d, ["Test", "DEGRADED above", "LOST above"], [
        ["Horizontal dilution of precision (HDOP)", "2.0", "5.0"],
        ["Residual RMS of the ranges", "0.20 m", "0.40 m"],
        ["95% error radius", "0.50 m", "1.00 m"],
        ["Age of the oldest range used", "250 ms", "500 ms"],
    ], [7.4, 4.0, 4.0], "Validity tests of the 2-D solver. A fix is VALID when it passes all four and LOST when any test is past its LOST limit; too few ranges or a fix outside the configured bounds also lower the validity. HOST-TESTED.", align=["l", "r", "r"], font_size=8.5, keep=True)
    P("The anchors are calibrated in place. With the tag held at a few marked points, the calibrator takes the median range to each anchor and fits each anchor's x, y and range bias by Levenberg-Marquardt [13]. It rejects an anchor whose residual or spread is too large, or whose points lie nearly on one line. On synthetic data it recovers positions within 0.10 m and biases within 0.06 m, and it flags a wrong point and a missing anchor ([[HOST-TESTED]]). The first capture on the real tag showed why the details matter: the tag's output can arrive as a burst of held-back blocks, and a one-second settling time still let ranges several seconds old into the fit. The reader now drains the stream continuously and drops held bursts.")
    d.add_heading("5.2 The car: one BU03 range and its wheels", 2)
    P("The car uses one BU03-Kit [19] as a tag on a mast and one as a reference at the end of its lane. On the stock V1.0.0 firmware the kit sends a 37-byte frame over UART ten times a second. On the bench, slot 0 carried the range in millimetres (870 to 960 mm while the kit's own AT+DISTANCE command read 0.910 m), and all 174 captured frames passed a checksum of bytes 0 to 34 modulo 256 ([[BENCH]]).")
    P(f"A single range cannot give a 2-D position, but the car only drives along a known line, so its estimator, ROUTE_1D, keeps one state: the distance *s* travelled along the route. A one-state Kalman filter predicts *s* from the wheel encoders and corrects it with each range, converted through the known geometry of the reference. It rejects a range whose normalised innovation squared exceeds 9, ignores ranges where the range hardly changes with *s* (|dh/ds| < 0.2), and becomes VALID only after three accepted corrections. The reference position is also calibrated in place, from a logged pass along the lane. On the car's Glyph, a synthetic pass with the reference 7.5 m along the route and a 0.10 m range bias was solved in 677 ms, giving 7.604 m for position plus bias against the true 7.600 m, with a residual RMS of 0.020 m ([[BENCH]], synthetic input). On the arena, standing on its start mark, the car held a VALID estimate from real ranges for {car['valid_span_min']:.0f} minutes (Section 9.2).")

    # ================= 6 coordination =================
    d.add_heading("6. Zone Leases, the Coordinator and the Emergency Stop", 1)
    d.add_heading("6.1 Requesting, holding and releasing the zone", 2)
    P("A vehicle that reaches its request point sends ZONE_REQUEST with its current position. The coordinator answers WAIT with a reason (BOOT_GRACE, INTRUSION, OCCUPANCY_UNCERTAIN or REQUESTER_POSE_INVALID, among others) or GRANT with a lease: an identifier made of the coordinator's epoch and a counter, and an eight-second duration. The holder renews at half the duration, may enter only with at least five seconds left, and once out sends RELEASE naming the lease. Every 150 ms the coordinator broadcasts ZONE_STATUS with the zone state, the holder, the lease and run_enable. A vehicle moves only while its latest run_enable is younger than 500 ms, and enters only on a lease that the latest ZONE_STATUS still names. Table 4 lists the timing constants.")
    table(d, ["Constant", "Value", "Role"], [
        ["Heartbeat (ZONE_STATUS) period", "150 ms", "Carries run_enable and the zone state"],
        ["run_enable lifetime", "500 ms", "A vehicle without a fresh run_enable stops"],
        ["Heartbeat age limit for entry", "600 ms", "A vehicle enters only with a heartbeat younger than this"],
        ["Lease duration", "8 s, renewed at 4 s", "The holder's right to be in the zone"],
        ["Lease left to enter", "at least 5 s", "No entry on a nearly expired lease"],
        ["Clearance", "3 VALID estimates outside, 150 ms apart, over 300 ms", "Evidence that a vehicle has left"],
        ["CLEARING timeout", "3 s", "No evidence in time sends the zone to UNCERTAIN"],
        ["Restart grace", "9 s", "No grant after a coordinator boots"],
    ], [5.0, 4.6, 6.8], "Coordination timing constants. DESIGNED; checked by the host tests and the explorer.", font_size=8.5, keep=True)
    d.add_heading("6.2 Zone states", 2)
    figure(d, FIG / "fig-lease.png", 16.2, "Zone states of the coordinator. UNCERTAIN is entered whenever the coordinator cannot account for every vehicle, and only evidence or an operator ends it. DESIGNED and HOST-TESTED.")
    P("Figure 3 shows the zone states. The rule that shapes them is that a vehicle is outside only when its positions say so. 'Confirmed outside' means three consecutive VALID estimates outside the zone, after the zone is inflated by 2.45 times the estimate's standard deviation (a 95% radius in two dimensions), by the vehicle's maximum speed times the estimate's age, and by a 50 mm margin. A vehicle whose position is stale, LOST or in the wrong mode counts as inside. An expired lease therefore never returns the zone to FREE, because the holder may still be in it. The zone moves to UNCERTAIN instead, and it leaves UNCERTAIN only through an evacuation lease to the last holder, a release by that holder with confirmed clearance, or an operator holding the coordinator's BOOT button for 2 s.")
    P("Two further rules protect the holder record. A RELEASE frees the zone only if it names the holder's current lease (finding X-01 of the plan review), so a delayed RELEASE from an earlier lease cannot clear a later holder. And the coordinator writes the holder record and its epoch to flash before it sends any message that depends on them. After a restart it therefore still knows who was inside: it grants nothing during a 9 s grace, and at the end of the grace it either confirms every registered vehicle outside or enters UNCERTAIN.")
    d.add_heading("6.3 Emergency stop", 2)
    P("A designated node can stop every vehicle. A press of its BOOT button (30 ms debounce) sends COMMAND STOP to all nodes: three copies 150 ms apart under one command identifier, with a hop limit of 6. Receivers act once per command, so a late copy cannot stop the system again after a resume. The coordinator latches the stop in flash, sends run_enable = 0 in every heartbeat and answers every request with WAIT. The car disarms on the command itself, without waiting for the coordinator, and the UGV's firmware ramps its motors to zero, by design within 250 ms. Only the coordinator can clear the latch, with its BOOT button held for 2 s or a console command; no message can. The emergency stop is host-tested, including a long explorer run with 2,742 random stops, but it was not run on the boards ([[HOST-TESTED]]).")
    d.add_heading("6.4 Checking the logic", 2)
    P("The coordinator, the vehicle client and the zone geometry are portable C, and their unit tests make 7,803 checks. A seeded random-walk explorer runs the real kernels against a model world:")
    item(d, "-", "a car and a UGV whose paths cross the zone, and a localiser whose error stays within two standard deviations;")
    item(d, "-", "clocks that drift by up to 100 ppm, and a network that loses, duplicates, reorders, delays and replays messages;")
    item(d, "-", "coordinator crashes at the worst moments, vehicle reboots and, in some walks, a UGV that ignores the rules.")
    P("At every step it checks that at most one vehicle holds a valid lease, that every grant to a new holder follows a CLEARANCE, that nothing is granted during the restart grace, that every entry happens on a valid lease with a fresh heartbeat and run_enable, and that compliant vehicles are never inside together. The test-suite run, 200 walks of 90 s, visited 15,531 abstract states and 51,328 transitions without a violation ([[HOST-TESTED]]). Breaking the run_enable hold in the kernel makes both the explorer and the unit tests fail, so the checks are able to fail.")

    # ================= 7 observer and simulator =================
    d.add_heading("7. The Observer and the Simulator", 1)
    P("**Dashboard.** The dashboard is a FastAPI server with plain HTML and JavaScript pages, fed by the bridge over USB or by a mock mesh. It turns frames into events of one schema that record where each value came from, and draws nodes, links, positions and the zone on a map of the venue. It raises alerts such as STUCK_IN_ZONE, records every event to JSONL, replays a recording through the same model, and can stream to Rerun [17]. A calibration page on a tablet runs the anchor and lane-reference calibrators of Section 5. The dashboard never sends a grant, a run_enable or a position. Its only commands are maintenance requests (ping, flood, neighbours and status), which the bridge itself answers and which need a PIN.")
    P("**Simulator.** The simulator places vehicles, nodes and zones on a map. For two scenarios, a crossroads and a warehouse, it runs the real `core/coord` kernels through ctypes; each has a larger version, a city of nine intersections and a warehouse of twelve aisles. Three further scenarios (an emergency alert, mesh failure and the v0.4 proximity rule) are illustrations, not simulations of ProxiMesh code. Its timing depends on assumed vehicle speeds and message delays, so I use it to show behaviour, not to predict timing. The trace in Figure 4 was produced with the kernels at revision cc165c5, before the emergency stop was added, and the crossroads scenario inflates its zone by a 100 mm margin where the coordinator uses 50 mm.")
    P("Figure 4 shows the case the design is built for. The coordinator is unplugged at 41.34 s while V4 holds the lease and stands in the zone. Every vehicle's run_enable lapses, and all eight are stopped at 41.79 s. V4's lease runs out inside the zone at 47.63 s, which in a design that freed the zone on expiry would let the next vehicle in. When the coordinator returns at 56.34 s, it reads V4's holder record from flash and answers every request with WAIT during its grace. At 65.34 s it enters UNCERTAIN, because V4 is not confirmed outside, and grants V4 an evacuation lease 0.05 s later. The zone is FREE again at 68.94 s, and V5 is granted at 69.10 s. Vehicles outside the zone start moving again as soon as heartbeats return, which is why some move during the grace without entering.")
    figure(d, FIG / "fig-sim-timeline.png", 16.2, "Coordinator loss in the crossroads scenario, SIMULATED with the real kernels. Unplugging the coordinator stops every vehicle within 0.45 s as run_enable lapses. The holder's lease expires inside the zone; the restarted coordinator reads its holder record from flash, waits out its grace, and then grants that holder an evacuation lease before anyone else.")

    # ================= 8 hardware =================
    d.add_heading("8. Hardware Built in the Lab", 1)
    P("**The car.** The chassis is a parametric build123d model adapted from gokux's printed 4x4 rover [14]. I enlarged it for a 3S 2600 mAh pack, a 100 × 70 mm controller board and four N20 motors with encoders, and added a mast that holds the BU03 antenna 160 mm above the floor (Figure 5). The model checks its parts for interference and writes the print files; it was printed in PETG. One correction came from the assembled parts: the N20 encoder boards are not round and hit the deck, and since the body was already printed, a 5 mm spacer now lifts the deck.")
    figure(d, FIG / "fig-car.jpg", 15.5, "The demonstration car. (a) Exploded view of the CAD model. (b) The car as built, with the controller board and the BU03 mast.")
    P("**The car controller board.** I generated the controller board from Python into KiCad, with my own placement code and an A* router, and laser-etched it in the lab as a single-sided 100 × 70 mm board with all the copper on the back (Figure 6). It carries a Glyph S3 on sockets, two DRV8833 motor-driver modules (one per side), three MP1584 buck converters (5 V for the logic and a 10 V motor rail for each side, because the DRV8833 is rated to 10.8 V), battery and kill-switch sensing, four encoder headers and the BU03 UART port. The kill switch cuts only the motor rails, so the Glyph stays up and reports the stop. The lab had no 1N5819 Schottky diode, so a 1N4740A-series Zener used in the forward direction serves as the series diode, at about 0.9 V drop. The board passes KiCad's design-rule check with no violations ([[DESIGNED]]).")
    figure(d, FIG / "fig-pcb.png", 15.5, "Car controller board, rev A: 100 × 70 mm, single-sided, generated from Python. DESIGNED; design-rule check clean. The board was etched and assembled but did not drive the motors.")
    P("Measuring the real modules before etching caught three faults that would each have spoilt a board. The MP1584 footprint was mirrored and would have put the battery on the converter's output. The DRV8833 module has 16 pins, not 12. And caliper readings moved the module pin rows by 0.24 to 0.4 mm from their typical dimensions. The assembled board still did not drive the car, and the fault was not found before the demonstration. One firmware fault had been found earlier: the driver's standby pin was configured as an output only, so reading it back always returned 0, and the firmware forced every duty cycle to zero. The pin is now configured as input and output.")
    P("**Node boards.** A node carrier (46 × 66 mm), which holds a Glyph upright with a 2.8-inch touch display, and a keys board (46 × 46 mm), which puts four keys on one ADC line, come from the same generator and pass the same check ([[DESIGNED]]). They and the printed node box designed for them were not part of the demonstration.")
    P("**UWB anchor boxes.** Each anchor box holds one UWB board and an HW-465A UPS module on a single 18650 cell, with a power switch on the UPS output and a keep-out around the antenna; the interference check covers 586 part pairs. The three Qorvo anchor boxes were printed, assembled and used on the arena (Figure 7).")
    figure(d, FIG / "fig-anchors.jpg", 15.5, "UWB anchor boxes. (a) The three Qorvo anchor boxes beside the car. (b) An anchor box with its lid off, showing the HW-465A UPS module and the DWM3001CDK.")

    # ================= 9 demonstration =================
    d.add_heading("9. The Arena Demonstration", 1)
    d.add_heading("9.1 Setup", 2)
    P("The demonstration ran on 11 December 2026 on a 2.4 × 2.4 m arena table (Figure 8). Anchors A1, A2 and A3 stood on three corners, 5 cm in from each edge. The car's lane ran along y = 1.90 m from x = 0.30 to 2.00 m, with the BU03 reference at its end, and the shared zone was a 0.5 m square across the lane, from x = 1.30 to 1.80 m. Two things changed from the plan on the day. The car board did not drive, so the car's Glyph and BU03 were to be carried by hand along the lane, running a bench image without the wheel checks; in the event the car stood on its start mark throughout. The UGV was not available, so the Qorvo tag stood in for it, plugged into the laptop. The laptop's bench runner ran the same parser, solver and filter as the UGV's Jetson would, and sent each fix through a Glyph with the UGV firmware as node 30. The coordinator, the emergency-stop node and the bridge were Glyphs; for this session the relays were off and the bridge accepted every link.")
    P(f"The dashboard recorded two long sessions that day: the ring session with all seven boards and the allowed-link lists (Section 4.3), and the {demo_min:.0f}-minute demonstration session. The tag runner logged every fix to its own file. Table 5 collects the numbers.")
    table(d, ["Quantity", "Value"], [
        [f"**Ring session** ({ring_min:.0f} min, 7 boards): heartbeats at the bridge", f"{n(rhb['distinct'])} of {n(rhb['expected'])} ({pct(rhb['distinct'], rhb['expected'], 2)}%)"],
        ["Links from the coordinator / the vehicles to the bridge", "2 / 3"],
        ["Car on its start mark (s = 0): ROUTE_1D on its Glyph", f"VALID for {car['valid_span_min']:.0f} min ({n(car_valid)} estimates); |s| median {car['abs_s_mm_p50']} mm, 95th percentile {car['abs_s_mm_p95']} mm, largest {car['abs_s_mm_max']} mm"],
        [f"**Demonstration session** ({demo_min:.0f} min, 5 boards): heartbeats at the bridge", f"{n(dhb['distinct'])} of {n(dhb['expected'])} ({pct(dhb['distinct'], dhb['expected'], 2)}%)"],
        ["Zone state", f"UNCERTAIN in all {n(dhb['distinct'])} distinct heartbeats"],
        ["Tag fixes at the solver", f"{n(nb)} in {tag_min:.0f} min ({tag['blocks_per_s']:.1f} per second); longest gap {tag['gap_s_max']:.2f} s"],
        ["Validity of the tag fixes", f"VALID {pct(tv['valid'], nb)}%, DEGRADED {pct(tv['degraded'], nb)}%, LOST {pct(tv['lost'], nb)}%"],
        ["HDOP, median / 95th percentile", f"{tag['hdop_p50']:.2f} / {tag['hdop_p95']:.2f}"],
        ["Residual RMS, all fixes / VALID fixes", f"median {tag['rms_m_p50']:.3f} / {tag['rms_valid_m_p50']:.3f} m; 95th percentile {tag['rms_m_p95']:.3f} / {tag['rms_valid_m_p95']:.3f} m"],
        ["Usable (not LOST) fixes that reached the bridge", f"{n(ugv['bridge_distinct_not_lost'])} of {n(ugv['runner_not_lost'])} ({pct(ugv['bridge_distinct_not_lost'], ugv['runner_not_lost'])}%), {ust['distinct_per_s']:.1f} per second"],
        ["UGV position as the coordinator saw it", f"VALID {pct(ch['2'], cht, 0)}%, DEGRADED {pct(ch['1'], cht, 0)}%, LOST {pct(ch['0'], cht, 0)}% of received status copies"],
        ["Car position", "LOST throughout"],
    ], [8.4, 8.0], "Numbers recorded on the boards on 11 December 2026. RECORDED. Counts are of distinct messages unless marked as copies; the bridge received most messages as several copies.", font_size=8.5, keep=True)
    d.add_heading("9.2 What the recordings show", 2)
    figure(d, FIG / "fig-arena.png", 16.2, "The arena, RECORDED. Left: the venue with the anchors, the car's lane and the shared zone, and the VALID tag fixes at one per second; they stay near the corner where the tag lay beside the laptop. Right: the validity the solver gave each minute's fixes.")
    P(f"**The tag.** The solver produced a fix every 200 ms, with few gaps longer than one block (the longest {tag['gap_s_max']:.2f} s). Most of the fixes that were not VALID failed the residual test: {n(resid)} had a residual RMS above 0.20 m ({n(resid_oob)} of them also outside the bounds), and {n(rs.get('INSUFFICIENT_RANGES', 0))} had too few ranges. Geometry was not the problem, with an HDOP of at most {tag['hdop_p95']:.2f} in 95% of fixes. The share of VALID fixes rose through the session, from {100 * early:.0f}% in the first ten minutes to {100 * late:.0f}% after the thirtieth, when {late_hi} of {late_n} minutes were above 90% (Figure 8, right); the recording does not say why. For most of the session the tag lay near the laptop at the arena's corner, and the VALID fixes spread over about {spread_x:.2f} m in x and {spread_y:.2f} m in y around it (5th to 95th percentile), a spread that includes handling. No ground-truth positions were recorded, so I make no accuracy claim.")
    P(f"**Delivery.** Of the {n(ugv['runner_not_lost'])} fixes the solver did not mark LOST during the dashboard session, {n(ugv['bridge_distinct_not_lost'])} distinct ones reached the bridge ({pct(ugv['bridge_distinct_not_lost'], ugv['runner_not_lost'])}%). The loss could sit in the USB relay, the UGV Glyph or the air, and the recording cannot tell which; in a 25 s bench run earlier, all 107 blocks were VALID and the Glyph dropped none ([[BENCH]]). Heartbeat delivery was also lower than in the ring session ({pct(dhb['distinct'], dhb['expected'])}% against {pct(rhb['distinct'], rhb['expected'])}%), although every node now reached the bridge directly. The demonstration session carried {per_min_demo / per_min_ring:.1f} times as many bridge events per minute; I note this but did not test it as a cause.")
    P(f"**The car and the zone.** The car stood on its start mark (s = 0) through both sessions. In the ring session its ROUTE_1D became VALID at minute {car['valid_first_min']:.0f} and stayed VALID for {car['valid_span_min']:.0f} minutes; over {n(car_valid)} distinct VALID estimates, |s| had a median of {car['abs_s_mm_p50']} mm and a 95th percentile of {car['abs_s_mm_p95']} mm (largest {car['abs_s_mm_max']} mm), so its ranges agreed with the mark. The estimator had been started at the mark with a 1 m standard deviation and, in this image, a slow random walk in place of the encoders, so the ranges, not the start value, held it there. From minute {car['valid_last_min']:.0f} it was LOST, and it never became VALID during the demonstration: the car's console showed BU03 ranges between 2.85 and 5.0 m, jumping, where about 2.05 m was expected. At the end of its grace the coordinator could not confirm it outside. The zone entered UNCERTAIN with no holder and stayed there. With no holder there was nobody to give an evacuation lease, and an operator clear would have made the zone FREE without allowing a grant: the UGV would have waited for the car, which still counted as inside, and the car could not request without a valid position. No lease was granted at the demonstration. This is the behaviour the design asks for (Section 6.2), but it meant the coordinator's grants had been seen on the boards only in earlier bench runs. The likely cause of the bad ranges is the lack of line of sight or the orientation of the antennas, with both BU03 kits lying flat; this was not confirmed.")
    P("**On the bench, before the day.** The full lease cycle had run on the boards earlier, with positions injected over the mesh ([[BENCH]]). The coordinator left its boot grace after 9.1 s and made the car wait while the UGV was reported inside. It granted the car the zone 0.18 s after the UGV left, saw it cross and renew at half the lease, then received the release and cleared the zone. It refused stale, LOST and DEGRADED positions with WAIT REQUESTER_POSE_INVALID. A second bench run fed the real Qorvo tag through the UGV Glyph, and the coordinator confirmed the UGV outside from those positions at the end of its grace.")

    # ================= 10 checks =================
    d.add_heading("10. What Was Checked, and Against What", 1)
    table(d, ["Suite", "What it covers", "Result"], [
        ["pm_wire vectors (C)", "Codec against the shared vectors", "986 checks pass"],
        ["pm_net (C)", "Duplicates, flooding, routes, acknowledged commands, link lists", "268 checks pass"],
        ["Coordination kernel (C)", "Coordinator, client, zone geometry, emergency stop", "7,803 checks pass"],
        ["Coordination explorer (C)", "Random walks with faults against the safety invariants", "200 walks of 90 s; 15,531 states, 51,328 transitions; no violation"],
        ["core/loc (C)", "Solver, validity, ROUTE_1D, calibration fits, synthetic runs", "328 checks pass"],
        ["Car logic (C)", "Arming, run_enable, BU03 parser, motor driver, wheels, power, operator", "1,377 checks pass"],
        ["Node emergency stop (C)", "Debounce and the STOP burst", "64 checks pass"],
        ["Arduino leaf client (host build)", "Codec and leaf behaviour for existing Arduino firmware", "147 checks pass"],
        ["Protocol (Python)", "Codec against the shared vectors", "21 tests pass"],
        ["UWB parsers (Python)", "Qorvo and BU03 parsers, including captured frames", "20 tests pass"],
        ["proximesh_ros (Python)", "Solver binding, smoothing, calibrator, relay", "78 tests pass"],
        ["Dashboard (Python)", "Decoding, model, recorder, replay, calibrators", "210 pass, 1 skipped"],
        ["Simulator (Python)", "Scenarios against the kernels", "29 tests pass"],
    ], [4.4, 7.2, 4.8], "Host test suites, all run on the merged tree at revision e4d5c70 before this report was written. HOST-TESTED. A check is one assertion; a test can hold many.", font_size=8, keep=True)
    P("**What was not measured.** Several things the design depends on were not measured on hardware, and I do not claim them: the car driving on the floor and its stopping time; the emergency stop on the boards; position accuracy against ground truth for the tag, and for the car anywhere but its start mark; ROUTE_1D on a moving car; the integration on the real UGV (the ROS layer, the build on the Jetson and the motor hold); command round-trip times on the mesh; and the battery life of the boxes. The change to the UGV's own repository is still an open pull request there.")
    P("Table 7 sets the delivered system against the core scope and initial targets of the course specification. The protocol and coordination requirements are met in design and in host tests, and partly on the boards; the scale, the site, the mixed-vendor ranging and the measured targets are not.")
    table(d, ["Item", "Course specification", "At the end of the course"], [
        ["Nodes", "Nine battery-powered nodes, each with an ESP32-S3, a UWB board, a display, buttons and battery monitoring", "Seven Glyph S3 boards in the mesh; UWB boards in their own battery boxes; node display boards designed, not used in the demonstration"],
        ["UWB references", "Six: four Qorvo, two BU03", "Three Qorvo anchors and one BU03 lane reference"],
        ["Tracked vehicles", "The UGV and two small vehicles on fixed routes", "The UGV's positioning path, with the tag standing in for the UGV, and one car, which did not drive"],
        ["Mixed ranging (FR-02)", "Direct Qorvo-to-BU03 ranging, verified first", "Not done; each vehicle ranges to references of its own kind (Table 1)"],
        ["Site", "A marked outdoor area on campus", "A 2.4 m arena table indoors"],
        ["Position updates", "At least 5 Hz per mobile", f"{tag['blocks_per_s']:.1f} Hz at the tag's solver; {ust['distinct_per_s']:.1f} Hz of distinct fixes at the bridge (RECORDED)"],
        ["Position error", "Median 0.25 m or less; 95th percentile 0.50 m or less", f"Tag: not measured, no ground truth was recorded. Car, standing on one known mark: |s| median {car['abs_s_mm_p50']} mm, 95th percentile {car['abs_s_mm_p95']} mm along its route (RECORDED)"],
        ["Observation age", "95th percentile 250 ms or less at the consumer", f"Not measured at the consumer; the age carried in forwarded fixes had a 95th percentile of {ust['age_ms_p95']:.0f} ms (RECORDED)"],
        ["Battery operation", "At least 30 minutes", "Not measured"],
        ["Coordinator loss, uncertain occupancy", "No new permissions; uncertain occupancy held until clearance is confirmed", "Designed this way; HOST-TESTED and SIMULATED; the demonstration zone stayed UNCERTAIN"],
        ["Custom PCBs and enclosures", "An extension", "Car controller board etched and assembled (it did not drive); anchor boxes built and used"],
        ["Research comparisons", "Reference selection, forwarding policies, age-aware coordination", "Not started"],
    ], [3.4, 6.0, 7.0], "The delivered system against the core scope and initial targets of the course specification.", font_size=8, keep=True)

    # ================= 11 lessons =================
    d.add_heading("11. Lessons", 1)
    item(d, "1.", "**A design that fails closed needs to say why it is waiting.** The zone stayed UNCERTAIN for the whole demonstration, which was correct and looked, from the floor, like nothing happening. The dashboard showed the state and the car's LOST position, but the reason, that the car was never confirmed outside at the end of the grace, had to be worked out from the code afterwards. A reason attached to the zone itself, not only to each WAIT, would have let the failure explain itself.")
    item(d, "2.", f"**Positioning, not networking, limited the system.** The mesh delivered 96 to 98% of heartbeats at the bridge in both topologies and carried the tag's fixes at four per second. What stopped the demonstration was a BU03 range wrong by up to 3 m at the start mark, where earlier that day the same car had held a VALID position for {car['valid_span_min']:.0f} minutes. Range quality depends on line of sight and antenna orientation, which a desk bench does not test.")
    item(d, "3.", "**Portable, host-tested kernels paid for themselves.** The same coordination code ran in the unit tests, the explorer, the simulator and on the boards, so a fix made once applied everywhere, and the explorer could stage crashes and message losses that would take days to set up on a bench. Faults such as a RELEASE acknowledgement that the mesh layer silently consumed were fixed in the libraries before any vehicle depended on them.")
    item(d, "4.", "**Measure the part in hand.** The vendor CLI's output, the BU03 frame, the module footprints and the toner-transfer print all differed from what documents or typical dimensions suggested. Each was found by measuring or capturing the real thing, and each would otherwise have cost a board or a day.")
    item(d, "5.", "**Count distinct messages.** The bridge streams every flood copy, so raw event counts overstate traffic about threefold; every rate in Section 9 is counted on message content.")
    item(d, "6.", "**Hardware late in the schedule leaves no time to debug.** The car board was the last part to come together, and the fault that stopped it was not found before the demonstration. The anchor boxes, which needed no new electronics, worked.")

    # ================= 12 limitations and future work =================
    d.add_heading("12. Limitations and Future Work", 1)
    P("**Limitations.** Everything recorded on hardware comes from one day, one arena and one bench. The vehicles did not drive under coordination, the emergency stop was not tried on the boards, and the only position compared with a known one was the car's, standing still on one mark. The simulator's behaviour comes from the real kernels, but its timing rests on assumed speeds and delays.")
    P("**Next steps, in order.** (1) Find the car board's fault and make the car's ranging work on the floor, starting with line of sight and antenna orientation; then run the lane with the car moving and measure its stopping time. (2) Run `proximesh_ros` on the UGV's Jetson with the hold in its firmware, completing the upstream integration. (3) Measure position accuracy against marked ground truth for both vehicles, and the emergency-stop and command latencies on the boards. (4) Show a zone-level reason for UNCERTAIN on the dashboard. (5) Range directly between the Qorvo and BU03 kits with custom firmware (FR-02), so that either vehicle could use either kind of reference. (6) Build the node boards and boxes, and measure battery life.")

    # ================= 13 conclusion =================
    d.add_heading("13. Conclusion", 1)
    P("ProxiMesh set out to find whether a few ESP32-S3 boards could let two different vehicles share a floor without a server. The parts that do not move worked on hardware. The mesh carried heartbeats, positions and neighbour reports over several hops with 96 to 98% delivery at the bridge, a Qorvo tag was positioned at five fixes per second with a validity the solver assigned itself, and the coordinator's lease cycle had run on the boards with injected positions. The parts that move did not reach the floor. The car's board did not drive, and its single BU03 range, which had held it VALID on its start mark earlier that day, failed during the demonstration, so at the demonstration the coordinator did what it was designed to do with a vehicle it could not see: it granted nothing. Host tests, a random-walk explorer and a simulator running the same kernels support the lease logic's behaviour under the failures it was built for.")
    P("What I take from the project is that in a system meant to fail safely, the hard parts are the inputs the safety logic depends on, here the positions, and the explanation it gives when it refuses to act. The coordination layer worked on the boards, but how it holds up with moving vehicles is untested; making the vehicles locate themselves reliably comes first.")
    P("**Acknowledgement.** Sanchak Garg built the UGV, its firmware and its teleoperation stack, and the UGV integration builds on that repository [16]. The car's chassis is adapted from a design by gokux under CC BY-NC-SA 4.0 [14]. I developed the implementation, review passes and documentation with AI coding assistants; the system design, the hardware build and testing, the interpretation and the conclusions are my own.", after=4)

    # ================= references =================
    d.add_heading("References", 1)
    refs = [
        "[1] Gray, C. G., & Cheriton, D. R. (1989). Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency. Proceedings of the 12th ACM Symposium on Operating Systems Principles (SOSP '89), 202-210.",
        "[2] Burrows, M. (2006). The Chubby Lock Service for Loosely-Coupled Distributed Systems. Proceedings of the 7th USENIX Symposium on Operating Systems Design and Implementation (OSDI '06), 335-350.",
        "[3] Dresner, K., & Stone, P. (2008). A Multiagent Approach to Autonomous Intersection Management. Journal of Artificial Intelligence Research, 31, 591-656.",
        "[4] VDA and VDMA. VDA 5050: Interface for the Communication between Automated Guided Vehicles (AGV) and a Master Control, version 2.0 (2022). https://github.com/VDA5050/VDA5050",
        "[5] Perkins, C. E., & Royer, E. M. (1999). Ad-hoc On-Demand Distance Vector Routing. Proceedings of the 2nd IEEE Workshop on Mobile Computing Systems and Applications (WMCSA '99), 90-100.",
        "[6] Espressif Systems. ESP-NOW. ESP-IDF Programming Guide, ESP32-S3. https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/network/esp_now.html",
        "[7] Neirynck, D., Luk, E., & McLaughlin, M. (2016). An Alternative Double-Sided Two-Way Ranging Method. 13th Workshop on Positioning, Navigation and Communications (WPNC 2016), 1-4.",
        "[8] IEEE (2020). IEEE Standard for Low-Rate Wireless Networks, Amendment 1: Enhanced Ultra Wideband (UWB) Physical Layers (PHYs) and Associated Ranging Techniques. IEEE Std 802.15.4z-2020.",
        "[9] Zafari, F., Gkelias, A., & Leung, K. K. (2019). A Survey of Indoor Localization Systems and Technologies. IEEE Communications Surveys & Tutorials, 21(3), 2568-2599.",
        "[10] Langley, R. B. (1999). Dilution of Precision. GPS World, 10(5), 52-59.",
        "[11] Cheshire, S., & Baker, M. (1999). Consistent Overhead Byte Stuffing. IEEE/ACM Transactions on Networking, 7(2), 159-172.",
        "[12] Kalman, R. E. (1960). A New Approach to Linear Filtering and Prediction Problems. Journal of Basic Engineering, 82(1), 35-45.",
        "[13] Marquardt, D. W. (1963). An Algorithm for Least-Squares Estimation of Nonlinear Parameters. Journal of the Society for Industrial and Applied Mathematics, 11(2), 431-441.",
        "[14] gokux (2025). ESP32-Powered 4x4 RC Rover Fully 3D Printed and Wi-Fi Controlled. Instructables, CC BY-NC-SA 4.0. https://www.instructables.com/ESP32-Powered-4x4-RC-Rover-Fully-3D-Printed-and-Wi/",
        "[15] Rathi, S. (2026). ProxiMesh v0.4: Design and Implementation of a UWB-Gated, Infrastructure-Free Embedded File-Sharing System. Embedded Systems mid-semester technical report, Ashoka University.",
        "[16] Garg, S. UGV: firmware and teleoperation stack of the unmanned ground vehicle. https://github.com/SanchakGarg/UGV",
        "[17] Rerun: a visualisation toolkit for multimodal data. https://rerun.io",
        "[18] Qorvo. DWM3001CDK development kit and QM33 SDK. https://www.qorvo.com/products/p/DWM3001CDK",
        "[19] Ai-Thinker. UWB module series: BU03 and BU03-Kit documentation. https://docs.ai-thinker.com/en/uwb_1/index.html",
        "[20] ProxiMesh repository: firmware, libraries, dashboard, simulator, hardware sources and this report's sources. https://github.com/ironLegion88/proximesh",
    ]
    for r in refs:
        q_ = para(d, r, size=9.5, after=3); q_.paragraph_format.left_indent = Cm(0.8); q_.paragraph_format.first_line_indent = Cm(-0.8)

    # ================= appendices =================
    d.add_heading("Appendix A. Evidence Key and Reproducibility", 1)
    table(d, ["Label", "Source", "What it holds"], [
        ["RECORDED, ring", "Dashboard recording events-L-20261211T090051Z.jsonl", f"{ring_min:.0f} minutes, seven boards with allowed-link lists; {n(ring_s['events'])} events"],
        ["RECORDED, demonstration", "Dashboard recording events-L-20261211T100303Z.jsonl", f"{demo_min:.0f} minutes on the arena, five boards; {n(demo_s['events'])} events"],
        ["RECORDED, tag", "tag-demo.jsonl, written by the laptop's tag runner", f"Every fix of the Qorvo tag, {tag_min:.0f} minutes"],
        ["BENCH", "Pull requests #32, #37, #41, #45, #49, #51 and #103", "Bench results logged when each change was made; raw logs not kept"],
        ["HOST-TESTED", "Test suites at revision e4d5c70 (Table 6)", "Unit tests, shared vectors, the coordination explorer"],
        ["SIMULATED", "presentation/sim; traces in presentation/sim-view/data", "Crossroads and warehouse scenarios with the real kernels"],
        ["DESIGNED", "hardware/pcb and hardware/cad", "Design-rule checks of the boards and interference checks of the printed parts"],
    ], [3.4, 6.0, 7.0], "Evidence key. Session names carry the dashboard's start time in UTC.", font_size=8, keep=True)
    P("**Reproduction.** The recordings stay on the recording laptop and are not committed. In `docs/final-project/report_source`, `analysis_recordings.py` recomputes `data-recordings.json` from them, `figures.py` redraws every figure from that file, the simulator trace, the venue file and the hardware renders, and `build.py` writes this document. Every number in Section 9 is read from `data-recordings.json` when the document is built. The host suites run with the commands in the repository README and in each component's README.", size=9.5)

    d.add_heading("Appendix B. Requirements", 1)
    table(d, ["Req.", "Requirement (short form)", "Status", "Evidence"], [
        ["FR-01", "Identity, discovery and configurable roles", "Done", "Node IDs and roles in flash; HELLO; RECORDED"],
        ["FR-02", "Direct Qorvo-to-BU03 ranging", "Not done", "Deferred by design decision (Table 1)"],
        ["FR-03", "Reference coordinates and heights; invalidate on movement", "Partly", "Registration record with a frame version, calibrated in place; movement is not detected"],
        ["FR-04", "Positions of the mobiles (three specified)", "Partly", "Two built: tag fixes RECORDED with the tag standing in for the UGV; ROUTE_1D RECORDED VALID on the car standing at its start mark, LOST during the demonstration"],
        ["FR-05", "Raw ranges, rejection, validity, honest age", "Done", "VALID / DEGRADED / LOST RECORDED; HOST-TESTED"],
        ["FR-06", "Peer availability and link quality", "Done", "Neighbour reports with RSSI and delivery ratio; RECORDED"],
        ["FR-07", "Multi-hop forwarding, duplicates, hop limits, expiry", "Done", "Ring session RECORDED; HOST-TESTED"],
        ["FR-08", "Messages with identifiers, expiry and acknowledgement", "Done", "IF-WIRE v2; acknowledged commands; HOST-TESTED"],
        ["FR-09", "Embedded coordinator with confirmed clearance", "Done", "Lease cycle on the BENCH; HOST-TESTED; explorer"],
        ["FR-10", "Car obeys wait and proceed; stops when permission expires", "Partly", "HOST-TESTED; the car did not drive"],
        ["FR-11", "UGV navigation interface and Linux runtime", "Partly", "proximesh_ros with ROS 2 topics, HOST-TESTED; not run on the UGV"],
        ["FR-12", "Node screens and a laptop view", "Partly", "Dashboard used on the day; node screens not used in the demonstration"],
        ["FR-13", "Recording for analysis", "Partly", "JSONL recorder used for this report; power and energy not analysed"],
    ], [1.3, 5.6, 1.7, 7.8], "Status of the functional requirements of the course specification at the end of the course.", font_size=8, keep=True)

    d.add_heading("Appendix C. Defect Log", 1)
    table(d, ["Problem", "Effect", "Fix (reference)"], [
        ["Main loop's 2 ms wait rounded to zero ticks at 100 Hz", "Idle task starved; watchdog every 5 s", "1000 Hz tick; logs moved off the USB host link (#32)"],
        ["Qorvo CLI output matched neither expected format", "Parser returned nothing", "Parser rewritten against bench captures (#37)"],
        ["Motor standby pin read back as 0", "Every duty cycle forced to zero", "Pin configured as input and output (#43)"],
        ["MP1584 footprint mirrored; DRV8833 module has 16 pins, not 12", "Battery on the converter output; module would not fit", "Footprints redrawn from the modules in the lab (5c1d157)"],
        ["Module pin rows 0.24 to 0.4 mm off typical", "Modules would not seat on the pads", "Footprints from caliper readings (#94)"],
        ["Toner print was the mirrored laser print", "A toner-transferred board would come out mirrored", "Separate unmirrored toner print (#99)"],
        ["Dashboard expected bare frames; WAIT reasons numbered from 1", "No nodes shown from a real bridge; wrong reasons", "Bridge envelope unwrapped; reasons from the shared enum (#103)"],
        ["Unicast RELEASE ACK matched as a reply to the node's own command", "The vehicle never saw its release acknowledged", "RELEASE ACK broadcast, naming the vehicle (cc165c5)"],
        ["Routes followed the first copy of a flood", "Longer routes than necessary in a ring", "A copy over fewer hops shortens the route (#112)"],
        ["Car's passed-zone flag never cleared", "A restarted car could drive through without a lease", "Cleared before the request point in every moving state (4ea5d9d)"],
        ["Stop trace restarted by every run_enable = 0 heartbeat", "Stopping time understated; log flooded", "One trace per stop (#119)"],
        ["Encoder boards hit the deck", "Deck could not close", "5 mm deck spacer (#92)"],
        ["BU03-Kit header and ports taken from scaled photos", "Box openings misplaced", "Values from the Ai-Thinker specification (#95)"],
        ["Calibration capture took in held-back ranges", "Seconds-old ranges in the anchor fit", "Stream drained continuously, held bursts dropped (c0a1af4)"],
        ["Lane-reference fit with the reference on the lane line", "Infinite spread reported", "Spread from the reduced system; offset marked unobservable (b589903)"],
        ["Covariance clamped to unsigned 32-bit where the relay takes signed", "A large covariance dropped as a bad message", "Clamp to the signed range (e356812)"],
        ["Relay stop waited for its 0.2 s socket timeout", "The teleop stop was delayed by up to 0.2 s", "Stop wakes the relay at once (7ae6a7a)"],
        ["Dashboard hop count from every flood copy; STUCK_IN_ZONE never sent", "Hop count jumped between 2 and 4; alert missing", "Fewest hops over 1.5 s; alert derived from the zone status (#123)"],
    ], [5.6, 4.8, 6.0], "Defects found by bench work, measurement, review and tests, and their fixes. These are process records, not measurements. Numbers with # are pull requests; the others are commits.", font_size=7.5, keep=True)
    return d


def to_pdf(docx_path, pdf_path):
    import win32com.client
    w = win32com.client.DispatchEx("Word.Application"); w.Visible = False
    try:
        doc = w.Documents.Open(str(docx_path))
        doc.Fields.Update()
        doc.Save()
        doc.ExportAsFixedFormat(str(pdf_path), 17)  # wdExportFormatPDF
        pages = doc.ComputeStatistics(2)
        doc.Close(False)
        return pages
    finally:
        w.Quit()


def main():
    import figures
    figures.all_figs()
    R = json.loads((HERE / "data-recordings.json").read_text(encoding="utf-8"))
    d = build_doc(R)
    d.save(OUT_DOCX)
    print("wrote", OUT_DOCX)
    if "--no-pdf" not in sys.argv:
        print("pages:", to_pdf(OUT_DOCX, OUT_PDF)); print("wrote", OUT_PDF)


if __name__ == "__main__":
    main()
