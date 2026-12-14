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
    car = R["car_at_mark"]; car_valid = car["distinct_by_status"]["VALID"]
    ch = demo["coordinator_health"]["30"]; cht = sum(ch.values())
    ust = demo["position_streams"]["30"]
    # 14 December arena session
    S = R["s1214"]
    s14 = S["session"]; s14_h = s14["duration_s"] / 3600
    hb14 = S["heartbeat"]
    run14 = S["tag_longest_run"]; rv14, nb14 = run14["validity"], run14["blocks"]; run14_min = run14["duration_s"] / 60
    pts = S["tag_points"]; cal_pts = [p for p in pts if p["config"] == "cal"]
    g5_raw = next(p for p in pts if p["name"] == "G5" and p["config"] == "start")
    g7 = next(p for p in cal_pts if p["name"] == "G7")
    med_lo, med_hi = min(p["err_m_p50"] for p in cal_pts), max(p["err_m_p50"] for p in cal_pts)
    p95_hi = max(p["err_m_p95"] for p in cal_pts)
    mk = {(m["name"], m["pass"]): m for m in S["car_marks"]}
    fit = S["car_range_fit"]; fm = {m["mark"]: m for m in fit["marks"]}
    anc = S["anchors"]; moves = S["calibration"]["page_fit_moves_m"]
    u14 = S["ugv_delivery"]; st14 = S["streams"]
    ch14 = S["coordinator_health"]["counts"]["30"]; ch14t = sum(ch14.values())
    L = {x["lease_id"]: x for x in S["leases"]}
    out = S["outage"]; drop = [v["lost_after_s"] for v in out["coordinator_dropped"].values()]
    ig = S["ingest_gaps"][0]
    secs = lambda t: sum(float(x) * f for x, f in zip(t.split(":"), (3600, 60, 1)))
    estop = next(t for t in S["transitions"] if t[4] is False)
    latched = secs(L["59:2"]["granted"]) - secs(estop[0])
    sig_lo = min(m["sigma_mm_p50"] for m in S["car_marks"]); sig_hi = max(m["sigma_mm_p50"] for m in S["car_marks"])
    cycles = [x for x in S["leases"] if x["clearance"] == "RELEASE+POSITION"]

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
                 ("Nature of the work", "An original embedded systems design and implementation. The mesh, the zone coordinator and the positioning ran on ESP32-S3 and UWB boards; the demonstration car did not drive and was carried along its lane by hand. Results recorded on the boards are kept separate from host tests and simulation throughout.")]:
        p = d.add_paragraph(); p.paragraph_format.space_after = Pt(1)
        if not v:
            H._run(p, k, bold=True, color=H.BLUE, font=H.HEAD, size=10)
        else:
            H._run(p, k + ": ", bold=True, color=H.BLUE, font=H.HEAD, size=10); H._run(p, v, size=10, font=H.HEAD)

    # ================= abstract =================
    d.add_heading("Abstract", 1)
    P("Two vehicles built separately, with different sensors and different software, have to take turns through one stretch of floor. The usual answer is a fleet server that tracks every vehicle and grants every move. I wanted to know whether a few small boards could do the same job with no server, router or laptop in the loop, and whether they would fail safely when a message, a position or the coordinator itself went missing.")
    P("I built ProxiMesh, a set of ESP32-S3 nodes that form an ESP-NOW mesh. Each vehicle works out its own position from Ultra-Wideband (UWB) ranges: the UGV solves a 2-D position from three Qorvo anchors, and a small demonstration car fuses one Ai-Thinker BU03 range with its wheel encoders along a fixed lane. A coordinator node grants the shared zone as a time-limited lease and broadcasts a permission to move every 150 ms, so a vehicle stops on its own when that permission stops arriving. The portable logic is in host-tested C99 libraries, which also drive a simulator. Around them sit the node, coordinator and car firmware, an observer dashboard, a car controller board made in the lab and printed enclosures.")
    P(f"On seven boards wired into a ring by allowed-link lists, the bridge received {pct(hb14['distinct'], hb14['expected'])}% of the coordinator's {n(hb14['expected'])} heartbeats over {s14_h:.1f} hours, with the vehicles three links away. On a 2.4 m arena, after the anchors' range offsets were calibrated in place, a Qorvo tag standing in for the UGV was within {100 * med_lo:.0f} to {100 * med_hi:.0f} cm of ten marked points (median at each), and {pct(rv14['valid'], nb14)}% of its fixes over {run14_min:.0f} minutes were VALID. The car's single BU03 range read up to 34 cm long and needed a correction; with it, the car's estimate was within 3 cm at two of three independent marks and 12 to 19 cm off at the third. On these positions, with the car carried by hand, the coordinator saw three complete cycles of grant, release and confirmed clearance, came back from being unplugged without an operator, and kept the zone reserved through an emergency stop. The 0.5 m zone was small for the positions' uncertainty: the car could not be confirmed outside at its route end, so every pass ended in UNCERTAIN until the car was carried back. At an earlier demonstration the car's ranges were wrong by up to 3 m, and the zone correctly stayed UNCERTAIN all session. The car controller board was assembled but did not drive. Host test suites with about 11,000 C checks and 358 Python tests pass, a random-walk explorer found no safety violation in 15,531 abstract states, and the simulator shows the lease logic recovering from a lost coordinator.")
    P("The communication and coordination layers worked on the boards with real positions, though no vehicle drove; positioning was the weak link, and its uncertainty decides how large a zone must be. A design that fails closed can also look, from the floor, like a design that does nothing, unless it explains why it is waiting.")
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
    item(d, "5.", "**Recordings on real boards, with their failures explained.** Two days on an arena, analysed into the numbers of Section 9: positions against marked points, lease cycles on real positions, a coordinator restart and an emergency stop, and why the zone never left UNCERTAIN at the first demonstration.")
    P("**Scope.** The delivered system is smaller than the course specification set out: nine nodes, three vehicles, an outdoor site and direct ranging between the Qorvo and BU03 kits. Section 10 sets the two side by side.")
    P("**How to read the evidence.** Every result carries one of five labels. RECORDED numbers come from the recordings of the boards made by the dashboard and the tag runner on 11 and 14 December 2026. BENCH results were seen on the boards earlier and are quoted from the pull request in which they were logged; their raw logs were not kept. HOST-TESTED means a test suite on a PC exercised the real code. SIMULATED means the simulator ran the real coordination kernels in a modelled world. DESIGNED means a board or part passed its design checks. Appendix A lists the sources, and the code is public [20].")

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
    figure(d, FIG / "fig-architecture.png", 16.2, "Architecture as designed. The ranging boards run stock vendor firmware, each vehicle computes its own position, the coordinator node grants the zone over the mesh, and the dashboard only watches. On the arena a laptop ran the UGV's solver and a Glyph with the UGV firmware stood in for the UGV (Section 9).")
    table(d, ["Decision", "Main alternative", "Reason, and what it cost"], [
        ["Each vehicle computes its own position", "One solver on a laptop for both vehicles", "No laptop in the safety path, and each vehicle keeps its own sensors; the two vehicles produce different kinds of estimate"],
        ["Both UWB kits run stock vendor firmware and never range to each other", "Custom firmware for direct Qorvo-to-BU03 ranging (requirement FR-02)", "Took a research risk out of the demonstration; each vehicle needs references of its own kind"],
        ["One fixed ESP-NOW channel (channel 1)", "Channel scanning or an access point", "ESP-NOW peers must share a channel, and the UGV's own Wi-Fi link can share its radio only on a fixed one"],
        ["Permission as a lease, plus run_enable in a heartbeat every 150 ms that is valid for 500 ms", "One-shot GO and STOP commands", "A lost STOP cannot leave a vehicle moving; the price is continuous traffic and a stop whenever the coordinator is out of reach"],
        ["A missing or poor position counts as inside the zone", "Treat a vehicle without a position as absent", "Fails closed: a zone with an unaccounted-for vehicle is granted to no one, which is what happened at the 11 December demonstration"],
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
    P(f"The bridge passes every frame it hears to the laptop over USB, wrapped with its receive time, sender and RSSI, inside serial frames protected by COBS [11] and a CRC-16. It forwards each copy before its own duplicate check. That makes flooding visible, but it also means raw event counts overstate traffic: the 11 December demonstration recording holds {ust['events'] / ust['distinct']:.1f} bridge events for every distinct UGV position. All numbers in this report are counted on distinct messages.")
    d.add_heading("4.3 The mesh on the boards", 2)
    figure(d, FIG / "fig-mesh-ring.png", 16.2, f"The mesh on seven boards, RECORDED in the {ring_min:.0f}-minute ring session. Left: the links allowed by the lists, with median RSSI from the neighbour reports, and each node's shortest path to the bridge. Right: how many relays each copy received at the bridge had passed; floods reach the bridge along longer paths as well as the shortest.")
    P(f"In the 11 December ring session the coordinator was two links from the bridge and both vehicles' Glyphs three (Figure 2). The bridge received {n(rhb['distinct'])} of the {n(rhb['expected'])} heartbeats the coordinator sent in that time ({pct(rhb['distinct'], rhb['expected'], 2)}%), {pct(rhb['copies']['2'], rhb['distinct'], 0)}% of them as two copies, one from each side of the ring ([[RECORDED]]). Median RSSI on the allowed links was between −20 and −47 dBm, and median delivery ratios between 0.81 and 1.0. The car's Glyph heard every node, as its own reports show, but the other nodes' lists kept it attached to the coordinator alone. On 14 December the same ring ran on the arena for {s14_h:.1f} hours, and the bridge received {pct(hb14['distinct'], hb14['expected'], 2)}% of {n(hb14['expected'])} heartbeats (Section 9.3).")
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
    P(f"A single range cannot give a 2-D position, but the car only drives along a known line, so its estimator, ROUTE_1D, keeps one state: the distance *s* travelled along the route. A one-state Kalman filter predicts *s* from the wheel encoders and corrects it with each range, converted through the known geometry of the reference. It rejects a range whose normalised innovation squared exceeds 9, ignores ranges where the range hardly changes with *s* (|dh/ds| < 0.2), and becomes VALID only after three accepted corrections. The reference position is also calibrated in place, from a logged pass along the lane. On the car's Glyph, a synthetic pass with the reference 7.5 m along the route and a 0.10 m range bias was solved in 677 ms, giving 7.604 m for position plus bias against the true 7.600 m, with a residual RMS of 0.020 m ([[BENCH]], synthetic input). On the arena the stock range read long by up to 34 cm, enough to leave the car LOST at the far end of its lane, and the car needed a range correction (Section 9.2).")

    # ================= 6 coordination =================
    d.add_heading("6. Zone Leases, the Coordinator and the Emergency Stop", 1)
    d.add_heading("6.1 Requesting, holding and releasing the zone", 2)
    P("A vehicle that reaches its request point sends ZONE_REQUEST with its current position. The coordinator answers WAIT with a reason (BOOT_GRACE, INTRUSION, OCCUPANCY_UNCERTAIN or REQUESTER_POSE_INVALID, among others) or GRANT with a lease: an identifier made of the coordinator's epoch and a counter, and an eight-second duration. The holder renews at half the duration, and the coordinator renews the lease only while every other vehicle is still confirmed outside the zone (Section 6.2). The holder may enter only with at least five seconds left, and once out sends RELEASE naming the lease. Every 150 ms the coordinator broadcasts ZONE_STATUS with the zone state, the holder, the lease and run_enable. A vehicle moves only while its latest run_enable is younger than 500 ms, and enters only on a lease that the latest ZONE_STATUS still names. Table 4 lists the timing constants.")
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
    P("A designated node can stop every vehicle. A press of its BOOT button (30 ms debounce) sends COMMAND STOP to all nodes: three copies 150 ms apart under one command identifier, with a hop limit of 6. Receivers act once per command, so a late copy cannot stop the system again after a resume. The coordinator latches the stop in flash, sends run_enable = 0 in every heartbeat and answers every request with WAIT. The car disarms on the command itself, without waiting for the coordinator, and the UGV's firmware ramps its motors to zero, by design within 250 ms. Only the coordinator can clear the latch, with its BOOT button held for 2 s or a console command; no message can. The emergency stop is host-tested, including a long explorer run with 2,742 random stops ([[HOST-TESTED]]), and was run once on the boards during a lease (Section 9.5, [[RECORDED]]); the car's own reaction to it was not observed.")
    d.add_heading("6.4 Checking the logic", 2)
    P("The coordinator, the vehicle client and the zone geometry are portable C, and their unit tests make 7,803 checks. A seeded random-walk explorer runs the real kernels against a model world:")
    item(d, "-", "a car and a UGV whose paths cross the zone, and a localiser whose error stays within two standard deviations;")
    item(d, "-", "clocks that drift by up to 100 ppm, and a network that loses, duplicates, reorders, delays and replays messages;")
    item(d, "-", "coordinator crashes at the worst moments, vehicle reboots and, in some walks, a UGV that ignores the rules.")
    P("At every step it checks that at most one vehicle holds a valid lease, that every grant to a new holder follows a CLEARANCE, that nothing is granted during the restart grace, that every entry happens on a valid lease with a fresh heartbeat and run_enable, and that compliant vehicles are never inside together. The test-suite run, 200 walks of 90 s, visited 15,531 abstract states and 51,328 transitions without a violation ([[HOST-TESTED]]). Breaking the run_enable hold in the kernel makes both the explorer and the unit tests fail, so the checks are able to fail.")

    # ================= 7 observer and simulator =================
    d.add_heading("7. The Observer and the Simulator", 1)
    P("**Dashboard.** The dashboard is a FastAPI server with plain HTML and JavaScript pages, fed by the bridge over USB or by a mock mesh. It turns frames into events of one schema that record where each value came from, and draws nodes, links, positions and the zone on a map of the venue. It raises alerts such as STUCK_IN_ZONE, records every event to JSONL, replays a recording through the same model, and can stream to Rerun [17]. A calibration page on a tablet runs the anchor and lane-reference calibrators of Section 5. The dashboard never sends a grant, a run_enable or a position. Its only commands are maintenance requests (ping, flood, neighbours and status), which the bridge itself answers and which need a PIN. Figure 4 shows it during the arena run of Section 9.")
    P("**Simulator.** The simulator places vehicles, nodes and zones on a map. For two scenarios, a crossroads and a warehouse, it runs the real `core/coord` kernels through ctypes; each has a larger version, a city of nine intersections and a warehouse of twelve aisles. Three further scenarios (an emergency alert, mesh failure and the v0.4 proximity rule) are illustrations, not simulations of ProxiMesh code. Its timing depends on assumed vehicle speeds and message delays, so I use it to show behaviour, not to predict timing. The trace in Figure 5 was produced with the kernels at revision cc165c5, before the emergency stop was added, and the crossroads scenario inflates its zone by a 100 mm margin where the coordinator uses 50 mm.")
    P("Figure 5 shows the case the design is built for. The coordinator is unplugged at 41.34 s while V4 holds the lease and stands in the zone. Every vehicle's run_enable lapses, and all eight are stopped at 41.79 s. V4's lease runs out inside the zone at 47.63 s, which in a design that freed the zone on expiry would let the next vehicle in. When the coordinator returns at 56.34 s, it reads V4's holder record from flash and answers every request with WAIT during its grace. At 65.34 s it enters UNCERTAIN, because V4 is not confirmed outside, and grants V4 an evacuation lease 0.05 s later. The zone is FREE again at 68.94 s, and V5 is granted at 69.10 s. Vehicles outside the zone start moving again as soon as heartbeats return, which is why some move during the grace without entering.")
    figure(d, FIG / "fig-dashboard.png", 16.2, "The dashboard, RECORDED at 06:48:02 UTC on 14 December, 3 s after the car released the zone at the end of its route. At s = 1.60 m the car cannot be confirmed outside (Section 9.4), so the zone is UNCERTAIN with the car still its holder, and a STUCK_IN_ZONE alert is active; the zone was FREE again a minute later, when the car was carried back. The fixed nodes, which have no UWB radio, are drawn at nominal positions.")
    figure(d, FIG / "fig-sim-timeline.png", 16.2, "Coordinator loss in the crossroads scenario, SIMULATED with the real kernels. Unplugging the coordinator stops every vehicle within 0.45 s as run_enable lapses. The holder's lease expires inside the zone; the restarted coordinator reads its holder record from flash, waits out its grace, and then grants that holder an evacuation lease before anyone else.")

    # ================= 8 hardware =================
    d.add_heading("8. Hardware Built in the Lab", 1)
    P("**The car.** The chassis is a parametric build123d model adapted from gokux's printed 4x4 rover [14]. I enlarged it for a 3S 2600 mAh pack, a 100 × 70 mm controller board and four N20 motors with encoders, and added a mast that holds the BU03 antenna 160 mm above the floor (Figure 6). The model checks its parts for interference and writes the print files; it was printed in PETG. One correction came from the assembled parts: the N20 encoder boards are not round and hit the deck, and since the body was already printed, a 5 mm spacer now lifts the deck.")
    figure(d, FIG / "fig-car.jpg", 15.5, "The demonstration car. (a) Exploded view of the CAD model. (b) The car as built, with the controller board and the BU03 mast.")
    P("**The car controller board.** I generated the controller board from Python into KiCad, with my own placement code and an A* router, and laser-etched it in the lab as a single-sided 100 × 70 mm board with all the copper on the back (Figure 7). It carries a Glyph S3 on sockets, two DRV8833 motor-driver modules (one per side), three MP1584 buck converters (5 V for the logic and a 10 V motor rail for each side, because the DRV8833 is rated to 10.8 V), battery and kill-switch sensing, four encoder headers and the BU03 UART port. The kill switch cuts only the motor rails, so the Glyph stays up and reports the stop. The lab had no 1N5819 Schottky diode, so a 1N4740A-series Zener used in the forward direction serves as the series diode, at about 0.9 V drop. The board passes KiCad's design-rule check with no violations ([[DESIGNED]]).")
    figure(d, FIG / "fig-pcb.jpg", 16.2, "Boards generated from Python. (a, b) The car controller board, rev A: 100 × 70 mm, single-sided; DESIGNED, design-rule check clean. It was etched and assembled but did not drive the motors. (c) Node carrier boards, etched but not populated.")
    P("Measuring the real modules before etching caught three faults that would each have spoilt a board. The MP1584 footprint was mirrored and would have put the battery on the converter's output. The DRV8833 module has 16 pins, not 12. And caliper readings moved the module pin rows by 0.24 to 0.4 mm from their typical dimensions. The assembled board still did not drive the car, and the fault was not found within the course. One firmware fault had been found earlier: the driver's standby pin was configured as an output only, so reading it back always returned 0, and the firmware forced every duty cycle to zero. The pin is now configured as input and output.")
    P("**Node boards.** A node carrier (46 × 66 mm), which holds a Glyph upright with a 2.8-inch touch display, and a keys board (46 × 46 mm), which puts four keys on one ADC line, come from the same generator and pass the same check ([[DESIGNED]]). The node carriers were etched (Figure 7c) but not populated, and neither board nor the printed node box designed for them was used on the arena.")
    P("**UWB anchor boxes.** Each anchor box holds one UWB board and an HW-465A UPS module on a single 18650 cell, with a power switch on the UPS output and a keep-out around the antenna; the interference check covers 586 part pairs. The three Qorvo anchor boxes were printed, assembled and used on the arena (Figure 8).")
    figure(d, FIG / "fig-anchors.jpg", 15.5, "UWB anchor boxes. (a) The three Qorvo anchor boxes beside the car. (b) The back of an anchor box; its windows show the HW-465A UPS module and the DWM3001CDK.")

    # ================= 9 arena =================
    d.add_heading("9. On the Arena", 1)
    d.add_heading("9.1 Setup", 2)
    P("The arena was a 2.4 × 2.4 m table, used on 11 and 14 December 2026 (Figure 9). Anchors A1, A2 and A3 stood on three corners, 5 cm in from each edge. The car's lane ran along y = 1.90 m from x = 0.30 to 2.00 m, with the BU03 reference at its end and marks L0 to L5 at s = 0, 0.10, 0.25, 1.00, 1.50 and 1.60 m: the start, the request point, the stop line, the zone's entry and exit, and the route end. The shared zone was a 0.5 m square across the lane, from x = 1.30 to 1.80 m. On both days two stand-ins replaced parts that were not ready. The car board did not drive, so the car's Glyph and BU03 ran a bench image without the wheel checks and were carried by hand along the lane. The UGV was not available, so the Qorvo tag stood in for it, plugged into the laptop: the laptop's runner ran the same parser, solver and filter as the UGV's Jetson would, and sent each fix through a Glyph with the UGV firmware as node 30.")
    P(f"The two days differed in what they could show. On 11 December the dashboard recorded the ring session of Section 4.3 and a {demo_min:.0f}-minute demonstration with five boards, the relays off and the bridge accepting every link; the BU03 kits lay flat, and no points were marked for ground truth. On 14 December all seven boards were reflashed from clean builds and ran the ring's link lists for {s14_h:.1f} hours. Ten tag points (G1 to G9 and H1) and eight calibration points were taped, the tag stood on a printed plate with its antenna 10 cm above the table, the anchors' antennas were at 8.5 cm, and the two BU03 antennas stood upright at 6.5 cm, facing each other. Table 5 collects the numbers from both days.")
    figure(d, FIG / "fig-arena-photos.jpg", 16.2, "The arena on 14 December. (a) The car's BU03 on the lane, with the lane reference at the far edge. (b) The Qorvo tag on its printed plate.")
    table(d, ["Quantity", "11 December", "14 December"], [
        ["Recording", f"Ring session, {ring_min:.0f} min, 7 boards with link lists; demonstration, {demo_min:.0f} min, 5 boards", f"One session, {s14_h:.1f} h, 7 boards with the ring's link lists"],
        ["Heartbeats received at the bridge", f"Ring {pct(rhb['distinct'], rhb['expected'], 2)}%; demonstration {pct(dhb['distinct'], dhb['expected'], 2)}%", f"{n(hb14['distinct'])} of {n(hb14['expected'])} ({pct(hb14['distinct'], hb14['expected'], 2)}%)"],
        ["Tag fixes at the solver", f"{n(nb)} in {tag_min:.0f} min ({tag['blocks_per_s']:.1f} per second)", f"{n(nb14)} in the last run, {run14_min:.0f} min ({run14['blocks_per_s']:.1f} per second)"],
        ["Tag fixes VALID / DEGRADED / LOST", f"{pct(tv['valid'], nb)} / {pct(tv['degraded'], nb)} / {pct(tv['lost'], nb)}%", f"{pct(rv14['valid'], nb14)} / {pct(rv14['degraded'], nb14)} / {pct(rv14['lost'], nb14)}%"],
        ["Tag residual RMS, median / 95th percentile", f"{tag['rms_m_p50']:.3f} / {tag['rms_m_p95']:.3f} m", f"{run14['rms_m_p50']:.3f} / {run14['rms_m_p95']:.3f} m"],
        ["Tag HDOP, median / 95th percentile", f"{tag['hdop_p50']:.2f} / {tag['hdop_p95']:.2f}", f"{run14['hdop_p50']:.2f} / {run14['hdop_p95']:.2f}"],
        ["Tag error at marked points", "Not measured; no points were marked", f"Median {med_lo:.3f} to {med_hi:.3f} m at ten points after calibration (Table 6)"],
        ["Usable tag fixes that reached the bridge", f"{pct(ugv['bridge_distinct_not_lost'], ugv['runner_not_lost'])}%, one link away", f"{pct(u14['bridge_distinct_not_lost'], u14['runner_not_lost'])}%, three links away"],
        ["UGV position as the coordinator reported it", f"VALID in {pct(ch['2'], cht, 0)}% of status copies", f"VALID in {pct(ch14['2'], ch14t)}% of status copies"],
        ["Car position", f"VALID on its start mark for {car['valid_span_min']:.0f} min in the ring session; LOST through the demonstration", "VALID on all six lane marks, after a range correction (Table 6)"],
        ["Zone", "UNCERTAIN after the boot grace in both sessions; no lease granted", f"{len(S['leases'])} leases granted; {len(cycles)} complete cycles ending in RELEASE+POSITION"],
        ["Coordinator restart", "Not tried", f"FREE {out['free_after_s']:.1f} s after its first frame, by RESTART+POSITION"],
        ["Emergency stop", "Not tried", f"Zone UNCERTAIN and still reserved {L['59:1']['durations_s']['estop_to_uncertain']:.1f} s after run_enable fell to 0"],
    ], [4.4, 6.0, 6.0], "Numbers recorded on the arena. RECORDED. Counts are of distinct messages unless marked as copies; the bridge received most messages as several copies.", font_size=8, keep=True)

    d.add_heading("9.2 Positions against marked points", 2)
    P(f"**Calibration.** Before calibration, the tag held on G5 for a minute read ({g5_raw['bias_x_m']:+.2f}, {g5_raw['bias_y_m']:+.2f}) m from the mark, a steady offset with a spread of about 1 cm. Against the taped geometry, every anchor's ranges read short, by {-anc[0]['bias_m']:.2f}, {-anc[1]['bias_m']:.2f} and {-anc[2]['bias_m']:.2f} m: offsets of each board that the stock firmware leaves uncalibrated. The calibration page's own fit, which frees each anchor's position as well as its offset, moved A1 {moves['0x0001']:.2f} m from where it was taped and rejected A2, whose points all lay in one quadrant from its corner. The anchors' positions were known to about a centimetre, so I kept them and fitted one range offset per anchor instead, leaving residuals of {anc[0]['rms_m']:.3f}, {anc[1]['rms_m']:.3f} and {anc[2]['rms_m']:.3f} m RMS.")
    P(f"**The tag.** After calibration, the median error at the ten points was between {100 * med_lo:.1f} and {100 * med_hi:.1f} cm, and the 95th percentile at most {100 * p95_hi:.1f} cm (Table 6 and Figure 10, left), inside the course targets of 0.25 and 0.50 m. At each point the error is a steady offset with a spread of about 1 cm. It is smallest along the middle column (x = 1.20 m) and largest near the corner with no anchor (H1, G1 and G4) and at G9 beside A3. G7, on the line between A1 and A2 and half a metre from A1, lost {g7['fixes'] - g7['valid']} of {g7['fixes']} fixes as GEOMETRY_POOR, a poor spot for three anchors. Over the last run of {run14_min:.0f} minutes, {pct(rv14['valid'], nb14)}% of {n(nb14)} fixes were VALID, with a median residual of {run14['rms_m_p50']:.3f} m. On 11 December no points were marked; {pct(tv['valid'], nb, 0)}% of the tag's fixes were VALID that day, and most of the others failed the residual test ({n(resid)} above 0.20 m RMS).")
    P(f"**The car's range.** With the antennas upright and in line of sight, the raw BU03 range at L0, L3 and L5 read {fm['L0']['mean_mm'] / 1000:.3f}, {fm['L3']['mean_mm'] / 1000:.3f} and {fm['L5']['mean_mm'] / 1000:.3f} m against {fm['L0']['true_m']:.2f}, {fm['L3']['true_m']:.2f} and {fm['L5']['true_m']:.2f} m: long by 14 to 34 cm, and more so with distance. A range longer than the distance to the far end of the lane has no solution on the lane, so ROUTE_1D discards it, and without a correction the car was LOST on its start mark. This is the likely mechanism of the 11 December failure, when ranges of 2.85 to 5.0 m kept the car LOST all session. A straight-line fit through the three marks, raw = {fit['k']:.3f} × true + {1000 * fit['b_m']:.0f} mm (residuals within {max(abs(r) for r in fit['residuals_mm']):.0f} mm), was applied in the car's test image; it is not in the repository. One untested explanation is that antennas 6.5 cm above the table sit inside the first Fresnel zone of the direct path, which weakens that path enough for the receiver to pick a later one.")
    P(f"**The car on its marks.** The fit's own marks cannot test it, so L1, L2 and L4 are the independent ones. Carried to each mark in turn and not armed, the car stayed VALID on all six (Table 6 and Figure 10, right). At L2 and L4 its mean error was within 3 cm in both passes. At L1 it was 12 to 19 cm up the lane with a spread of 8 to 10 cm: L1 and L0 lie near the far end of the range, where the longest readings are still discarded and the estimate is pushed up the lane. L3, a fit mark that matched within 2 cm an hour earlier with the car's Glyph on the laptop's USB, read 11 to 12 cm short on battery power. The car was set down afresh for the second pass, and the errors repeated within 1.5 cm (6 cm at L1), so they are systematic: the range shifts by about 10 cm with the board's placement or power, which I did not separate. The car's own σ was {sig_lo:.0f} to {sig_hi:.0f} mm.")
    figure(d, FIG / "fig-accuracy.png", 16.2, "Positions against marked points, RECORDED on 14 December. Left: the Qorvo tag after calibration, with each point's true position (+), mean fix (o) and median error in cm. Right: the car's ROUTE_1D error on its lane marks in two passes; the starred marks were used in the range correction.")
    acc = [["G5, before calibration", f"{g5_raw['x']:.2f}, {g5_raw['y']:.2f}", f"{g5_raw['bias_x_m']:+.3f}, {g5_raw['bias_y_m']:+.3f}", f"{g5_raw['err_m_p50']:.3f}", f"{g5_raw['err_m_p95']:.3f}", f"{g5_raw['valid']} of {g5_raw['fixes']}"]]
    for p in sorted(cal_pts, key=lambda p: p["name"]):
        acc.append([p["name"], f"{p['x']:.2f}, {p['y']:.2f}", f"{p['bias_x_m']:+.3f}, {p['bias_y_m']:+.3f}", f"{p['err_m_p50']:.3f}", f"{p['err_m_p95']:.3f}", f"{p['valid']} of {p['fixes']}"])
    for name in ["L0", "L1", "L2", "L3", "L4", "L5"]:
        ps = [mk[(name, k)] for k in (1, 2) if (name, k) in mk]
        j = lambda f: " / ".join(f(m) for m in ps)
        acc.append([name + (" (fit)" if name in fm else ""), f"s = {ps[0]['s']:.2f}", j(lambda m: f"{m['err_mm_mean'] / 1000:+.3f}"), j(lambda m: f"{m['abs_mm_p50'] / 1000:.3f}"), j(lambda m: f"{m['abs_mm_p95'] / 1000:.3f}"), j(lambda m: f"{m['status'].get('VALID', 0)} of {m['estimates']}")])
    table(d, ["Point", "True position (m)", "Mean error (m)", "Median |error| (m)", "95th percentile (m)", "VALID"], acc, [3.0, 2.5, 2.9, 2.4, 2.4, 3.2],
          "Positions at marked points on 14 December, RECORDED. G and H rows: the Qorvo tag, x and y in the arena frame, held 30 s (G5 60 s) on each point. L rows: the car's ROUTE_1D along its route, held 30 s on each mark, pass 1 / pass 2, counted on distinct estimates; marks labelled fit were used in the range correction.", align=["l", "l", "r", "r", "r", "r"], font_size=8, keep=True)

    d.add_heading("9.3 Delivery over the mesh", 2)
    P(f"On 14 December, with the coordinator two links from the bridge and the vehicles three, the bridge received {pct(hb14['distinct'], hb14['expected'], 2)}% of the heartbeats over {s14_h:.1f} hours, against {pct(rhb['distinct'], rhb['expected'], 2)}% in the 11 December ring session and {pct(dhb['distinct'], dhb['expected'], 2)}% in the demonstration session, when every node reached the bridge directly. Positions fared worse than heartbeats. Of the tag's usable fixes, {pct(u14['bridge_distinct_not_lost'], u14['runner_not_lost'])}% reached the bridge three links away, against {pct(ugv['bridge_distinct_not_lost'], ugv['runner_not_lost'])}% one link away on 11 December, while the coordinator, one link from the UGV's Glyph, reported the UGV VALID in {pct(ch14['2'], ch14t)}% of its status copies. The recordings cannot say whether the fixes were lost in the USB relay, at the UGV's Glyph or on the links, and I did not test it; in a 25 s bench run earlier, all 107 blocks were VALID and the Glyph dropped none ([[BENCH]]). At {ig['start'][:5]} UTC the laptop received nothing from either the bridge or the tag for {ig['gap_s']:.0f} s, and the tag resumed only when its port was reopened. I take this to be a stall on the laptop's USB side, which I did not diagnose; the tag statistics in Table 5 come from the run that followed it.")

    d.add_heading("9.4 The lease on real positions", 2)
    P(f"**11 December: no lease.** At the end of the coordinator's boot grace the car had no valid position yet, so the coordinator could not confirm it outside, and the zone entered UNCERTAIN with no holder. With no holder there is nobody to give an evacuation lease, and only an operator clear ends that state; none was given, so the zone was UNCERTAIN in every heartbeat of both sessions after the grace. In the ring session the car, standing on its start mark, later became VALID and stayed so for {car['valid_span_min']:.0f} minutes, |s| within {car['abs_s_mm_p95']} mm of the mark in 95% of {n(car_valid)} estimates. During the demonstration it was LOST throughout, its console showing ranges of 2.85 to 5.0 m where about 2.05 m was expected, so even an operator clear would not have allowed a grant: the UGV would have waited for the car, which still counted as inside, and the car could not request without a valid position. The same start happened on 14 December, when the coordinator booted before the tag had a position; an operator clear, given with both vehicles VALID and outside, made the zone FREE.")
    P("**What the margin allows on this arena.** A vehicle is confirmed outside only beyond the zone inflated by 2.45σ, by its maximum speed times the estimate's age and by 50 mm (Section 6.2). With the car's σ of 80 to 85 mm and its 0.3 m/s maximum speed, the margin is 0.27 to 0.32 m, so the car is confirmed outside only below s ≈ 0.70 m or above 1.80 m. The lane ends at 1.70 m. A car that releases the zone at its route end can therefore never be confirmed outside: the zone goes to CLEARING on the release and, 3 s later, to UNCERTAIN with a STUCK_IN_ZONE alert (Figure 4). It is FREE again only once the car comes back below about 0.70 m, and then because its release was seen. The tag's σ of about 88 mm and 0.5 m/s give a margin of 0.32 to 0.42 m, larger than half the zone's 0.5 m width, so the tag can never be confidently inside it: a tag in the zone blocks grants but raises no intrusion alert. Both effects err on the safe side, but at this uncertainty intrusion detection is not available.")
    P(f"**Three complete cycles.** With the tag on G3, well clear of the zone, the coordinator saw three leases through to a confirmed clearance (Figure 11). Lease 58:3 was granted with the car armed on the stop line. The car was carried across about 7 s later, renewing the lease on the way, and its RELEASE at the exit put the zone in CLEARING {L['58:3']['durations_s']['grant_to_release']:.1f} s after the grant; {L['58:3']['durations_s']['release_to_uncertain']:.1f} s later the zone was UNCERTAIN, as the margin predicts. Carried back, the car was confirmed outside at s ≈ 0.71 m, and the coordinator recorded the clearance as RELEASE+POSITION and freed the zone. Taken back past its request point, the car asked again and was granted lease 58:4 at once; it held the lease, renewing it, for 44 s before crossing to the same ending. The third, 58:6, was an evacuation lease. Parked on its start mark, the car had requested again and been granted 58:5, which went UNCERTAIN when the tag's positions paused for 1.5 s; carried across later, the car ended 58:6 the same way.")
    figure(d, FIG / "fig-lease-run.png", 16.2, "Two lease cycles, RECORDED on 14 December with the car carried by hand and the tag on G3. Top: the car's ROUTE_1D estimate, with the zone and the limits beyond which the margin confirms the car outside. Bottom: the zone state at the coordinator. Each RELEASE at the exit puts the zone in CLEARING and, 3 s later, UNCERTAIN, because at the route end the car cannot be confirmed outside; the clearance (green) comes when the car is carried back below about 0.70 m.")
    P(f"**Renewals depend on the other vehicle.** The two earlier grants, 58:1 and 58:2, made with the tag on G6, each ran out {L['58:1']['durations_s']['grant_to_uncertain']:.1f} s after the grant, leaving the zone UNCERTAIN with the car as holder until an operator cleared it. The coordinator renews a lease only while every other vehicle is confirmed outside, and G6, 0.45 m below the zone, lies at the edge of the tag's margin. The coordinator's replies were not recorded, but the code and the timing agree that the renewals were refused. With the tag on G3 every renewal was granted, and the car could hold a lease for as long as it stood still. The rule is safe, but it makes the holder's lease depend on how well the other vehicle is positioned; a short clip recorded at the end of the session shows two of the car's leases lapsing while the tag was carried near the zone.")
    P("Carrying the car by hand left artefacts that a driving car would not have. On its start mark the car's estimate reads about 8 cm up the lane, with spikes past the 0.10 m request point, so an armed car parked there starts a new pass and requests again. A car disarmed after its exit and carried back keeps its passed-zone flag, so it does not request until its estimate dips below the request point. Earlier bench runs, with positions injected over the mesh, had also shown the coordinator refusing stale, LOST and DEGRADED positions with WAIT REQUESTER_POSE_INVALID ([[BENCH]]).")

    d.add_heading("9.5 Coordinator loss and the emergency stop", 2)
    P(f"**Coordinator loss.** With the car disarmed on its start mark and the tag on G3, the coordinator was unplugged for {out['gap_s']:.0f} s as the dashboard saw it. The ring became a line: the coordinator's neighbours dropped it {min(drop):.1f} to {max(drop):.1f} s after its last frame, and the route from relay R1 to the far node, which had run through the coordinator, was relearned around the ring at three hops after {out['route_2_to_4'][1][0]:.1f} s. No position from either vehicle reached the bridge during the outage, because the ring's link lists made the coordinator the only fixed node that accepted the vehicles' frames; this is a property of that configuration, not of the protocol. The restarted coordinator's first frame came in BOOT_GRACE with epoch {out['epoch_after']}, one more than before. Both vehicles were confirmed outside within the grace, so the zone was FREE {out['free_after_s']:.1f} s later with the clearance basis RESTART+POSITION, and no operator was needed. The case of Figure 5, a coordinator lost while a vehicle holds the zone, was not staged on the boards.")
    P(f"**Emergency stop.** With the car holding lease 59:1, the far node's BOOT button was pressed. The next heartbeats carried run_enable = 0, and the zone stayed GRANTED with {estop[5] / 1000:.1f} s of the lease left. Under the latch the coordinator renews nothing, so the lease ran out and the zone went UNCERTAIN, still reserved for the car, {L['59:1']['durations_s']['estop_to_uncertain']:.1f} s after run_enable fell. Neither the stop nor the expiry freed the zone. Holding the coordinator's BOOT button for 2 s cleared the latch after {latched:.0f} s, and the heartbeat that restored run_enable also carried an evacuation lease for the car, whose client had kept asking. Carrying the car out under that lease produced no release, because the car's re-arm after the resume did not take effect; with no console and no working controller board, the car's state could not be seen. Its own reaction to the STOP command, which its firmware handles by turning off the motor drivers first, was not observed.")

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
    P("**What was not measured.** Several things the design depends on were not measured on hardware, and I do not claim them: the car driving on the floor and its stopping time; the car's own response to the emergency stop; the position of a moving vehicle against ground truth, since every accuracy number comes from a static hold; intrusion detection, which the arena's margins ruled out; a coordinator lost while a vehicle holds the zone; the integration on the real UGV (the ROS layer, the build on the Jetson and the motor hold); command round-trip times on the mesh; and the battery life of the boxes. The change to the UGV's own repository is still an open pull request there.")
    P("Table 8 sets the delivered system against the core scope and initial targets of the course specification. The protocol and coordination requirements are met in design, in host tests and, with the car carried by hand, on the boards; the scale, the site, the mixed-vendor ranging and some of the measured targets are not.")
    table(d, ["Item", "Course specification", "At the end of the course"], [
        ["Nodes", "Nine battery-powered nodes, each with an ESP32-S3, a UWB board, a display, buttons and battery monitoring", "Seven Glyph S3 boards in the mesh; UWB boards in their own battery boxes; node carrier boards etched, not populated"],
        ["UWB references", "Six: four Qorvo, two BU03", "Three Qorvo anchors and one BU03 lane reference"],
        ["Tracked vehicles", "The UGV and two small vehicles on fixed routes", "The UGV's positioning path, with the tag standing in for the UGV, and one car, carried by hand because its board did not drive"],
        ["Mixed ranging (FR-02)", "Direct Qorvo-to-BU03 ranging, verified first", "Not done; each vehicle ranges to references of its own kind (Table 1)"],
        ["Site", "A marked outdoor area on campus", "A 2.4 m arena table indoors"],
        ["Position updates", "At least 5 Hz per mobile", f"{tag['blocks_per_s']:.1f} Hz at the tag's solver; distinct fixes at the bridge {ust['distinct_per_s']:.1f} Hz one link away (11 Dec) and about {u14['delivered_frac'] * run14['blocks_per_s']:.0f} Hz three links away (14 Dec); car estimates {st14['6']['distinct_per_s']:.1f} Hz averaged over the session (RECORDED)"],
        ["Position error", "Median 0.25 m or less; 95th percentile 0.50 m or less", f"Tag, static, ten marked points after calibration: median {med_lo:.3f} to {med_hi:.3f} m, 95th percentile at most {p95_hi:.3f} m. Car, static, along its route: mean error within 0.03 m at L2 and L4, 0.12 to 0.19 m at L1 (RECORDED)"],
        ["Observation age", "95th percentile 250 ms or less at the consumer", f"Not measured at the consumer; the age carried in forwarded positions, which leaves out the time on the mesh, had a 95th percentile of {ust['age_ms_p95']:.0f} ms on 11 December and {st14['30']['age_ms_p95']:.0f} ms (UGV) and {st14['6']['age_ms_p95']:.0f} ms (car) on 14 December (RECORDED)"],
        ["Battery operation", "At least 30 minutes", "Not measured"],
        ["Coordinator loss, uncertain occupancy", "No new permissions; uncertain occupancy held until clearance is confirmed", "RECORDED: a restart cleared by positions after the grace, and UNCERTAIN held after every lapse, release and emergency stop until evidence or an operator ended it; loss with a holder inside HOST-TESTED and SIMULATED"],
        ["Custom PCBs and enclosures", "An extension", "Car controller board etched and assembled (it did not drive); node carriers etched, not populated; anchor boxes built and used"],
        ["Research comparisons", "Reference selection, forwarding policies, age-aware coordination", "Not started"],
    ], [3.4, 6.0, 7.0], "The delivered system against the core scope and initial targets of the course specification.", font_size=8, keep=True)

    # ================= 11 lessons =================
    d.add_heading("11. Lessons", 1)
    item(d, "1.", "**A design that fails closed needs to say why it is waiting.** The zone stayed UNCERTAIN for the whole 11 December demonstration, and on 14 December it went UNCERTAIN at the end of every pass. Both were correct, and both looked, from the floor, like something going wrong. The dashboard's alert said the car was 'lost inside the zone' when it stood past the zone's far edge, at a position the margin could not tell apart from inside, and the reasons had to be worked out from the code afterwards. A reason attached to the zone itself, not only to each WAIT, would have let these states explain themselves.")
    item(d, "2.", "**Size the zone for the uncertainty of the positions.** The margin that keeps the zone safe is 0.27 to 0.42 m on each side for these estimates, while the arena's zone was 0.5 m wide and the lane ended 0.2 m past it. The car could never be confirmed outside at its route end, and the tag could never be confirmed inside, so intrusion detection was not available. The zone, the route and the uncertainty have to be chosen together.")
    item(d, "3.", "**A holder's lease depends on everyone else's positions.** Because a renewal needs every other vehicle confirmed outside, the tag standing 0.45 m from the zone made two of the car's leases lapse. The rule is safe, but it ties one vehicle's progress to how well another is positioned, and on a busy floor a vehicle waiting near the zone could do the same.")
    item(d, "4.", "**Positioning, not networking, limited the system.** The mesh delivered 96 to 99% of heartbeats at the bridge in every topology. The BU03 range read up to 34 cm long even in line of sight, enough for the car's estimator to find no solution at the far end of its lane; on 11 December, with the kits lying flat, it was off by up to 3 m. After a correction it still moved by about 10 cm with how the board was set down. The Qorvo anchors needed offsets of 0.16 to 0.32 m each. Range quality depends on line of sight, antenna height and orientation, which a desk bench does not test.")
    item(d, "5.", "**Portable, host-tested kernels paid for themselves.** The same coordination code ran in the unit tests, the explorer, the simulator and on the boards, so a fix made once applied everywhere, and the explorer could stage crashes and message losses that would take days to set up on a bench. Faults such as a RELEASE acknowledgement that the mesh layer silently consumed were fixed in the libraries before any vehicle depended on them.")
    item(d, "6.", "**Measure the part in hand.** The vendor CLI's output, the BU03 frame, the module footprints and the toner-transfer print all differed from what documents or typical dimensions suggested. Each was found by measuring or capturing the real thing, and each would otherwise have cost a board or a day.")
    item(d, "7.", "**Hardware late in the schedule leaves no time to debug.** The car board was the last part to come together, and the fault that stopped it was not found within the course. The anchor boxes, which needed no new electronics, worked.")

    # ================= 12 limitations and future work =================
    d.add_heading("12. Limitations and Future Work", 1)
    P("**Limitations.** Everything recorded on hardware comes from two days on one arena and from the bench. No vehicle drove: the car was carried by hand, which left artefacts a driving car would not have, and a tag on the laptop stood in for the UGV. Every position compared with a known one was a static hold. The car's response to the emergency stop was not seen, and a coordinator loss with a vehicle in the zone was not staged. The car's range correction lives only in its test image. The dashboard's calibration page cannot save an anchor fit it has rejected, although its message says to save with force; the save on 14 December was made through its API. The simulator's behaviour comes from the real kernels, but its timing rests on assumed speeds and delays.")
    P("**Next steps, in order.** (1) Find the car board's fault, move the car's range correction into its calibration, and run the lane with the car driving, measuring its stopping time and its response to the emergency stop. (2) Run `proximesh_ros` on the UGV's Jetson with the hold in its firmware, completing the upstream integration. (3) Size the zone and the routes for the estimates' uncertainty, so that a vehicle at its route end is confirmed outside, and decide whether a renewal should depend on the other vehicles. (4) Measure moving positions against ground truth, the command latencies on the boards, and a coordinator loss with a vehicle in the zone. (5) Show a zone-level reason for UNCERTAIN on the dashboard, and fix the calibration page's save. (6) Range directly between the Qorvo and BU03 kits with custom firmware (FR-02), so that either vehicle could use either kind of reference. (7) Populate the node boards, build their boxes and measure battery life.")

    # ================= 13 conclusion =================
    d.add_heading("13. Conclusion", 1)
    P(f"ProxiMesh set out to find whether a few ESP32-S3 boards could let two different vehicles share a floor without a server. The parts that do not move worked on hardware. The mesh carried heartbeats, positions and neighbour reports over three links with 96 to 99% heartbeat delivery at the bridge. After an in-place calibration, a Qorvo tag was positioned within {100 * med_lo:.0f} to {100 * med_hi:.0f} cm of marked points with a validity the solver assigned itself. On real positions, the coordinator saw three leases through to a confirmed clearance, came back from being unplugged without an operator and kept the zone reserved through an emergency stop. The parts that move did not reach the floor under their own power. The car's board did not drive, and its single BU03 range needed a correction to be usable at all; at the 11 December demonstration it failed outright, and the coordinator did what it was designed to do with a vehicle it could not see: it granted nothing. Host tests, a random-walk explorer and a simulator running the same kernels support the lease logic's behaviour under the failures it was built for.")
    P("What I take from the project is that in a system meant to fail safely, the hard parts are the inputs the safety logic depends on, here the positions, the margins those inputs force on the floor plan, and the explanation the system gives when it refuses to act. The coordination layer worked on the boards with real positions, but no vehicle drove under it; making the vehicles move, and locate themselves well enough for a usefully small zone, comes next.")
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
        ["RECORDED, 11 Dec ring", "Dashboard recording events-L-20261211T090051Z.jsonl", f"{ring_min:.0f} minutes, seven boards with allowed-link lists; {n(ring_s['events'])} events"],
        ["RECORDED, 11 Dec demonstration", "Dashboard recording events-L-20261211T100303Z.jsonl", f"{demo_min:.0f} minutes on the arena, five boards; {n(demo_s['events'])} events"],
        ["RECORDED, 11 Dec tag", "tag-demo.jsonl, written by the laptop's tag runner", f"Every fix of the Qorvo tag, {tag_min:.0f} minutes"],
        ["RECORDED, 14 Dec arena", f"Dashboard recording {s14['file']}", f"{s14_h:.1f} hours on the arena, seven boards with the ring's link lists; {n(s14['events'])} events"],
        ["RECORDED, 14 Dec tag and marks", "tag-fixes-1214*.jsonl and tag-runs-1214.jsonl from the tag runner; marks-1214.jsonl", "Every tag fix, the runs and the configuration each used; the times of each hold and step"],
        ["RECORDED, 14 Dec calibration", "capture-cal-1214.json; car-range-fit-20261214.json", "Range medians at the calibration points; the car's raw ranges at three marks and the fit"],
        ["RECORDED, 14 Dec image", "Dashboard screenshot at 06:48:02 UTC", "Figure 4"],
        ["BENCH", "Pull requests #32, #37, #41, #45, #49, #51 and #103", "Bench results logged when each change was made; raw logs not kept"],
        ["HOST-TESTED", "Test suites at revision e4d5c70 (Table 7)", "Unit tests, shared vectors, the coordination explorer"],
        ["SIMULATED", "presentation/sim; traces in presentation/sim-view/data", "Crossroads and warehouse scenarios with the real kernels"],
        ["DESIGNED", "hardware/pcb and hardware/cad", "Design-rule checks of the boards and interference checks of the printed parts"],
    ], [3.4, 6.0, 7.0], "Evidence key. Session names carry the dashboard's start time in UTC.", font_size=8, keep=True)
    P("**Reproduction.** The recordings stay on the recording laptop and are not committed. In `docs/final-project/report_source`, `analysis_recordings.py` recomputes `data-recordings.json` from the recordings of both days, `figures.py` redraws every figure from that file, the simulator trace, the photographs and the hardware renders, and `build.py` writes this document. Every number in Section 9 is read from `data-recordings.json` when the document is built. The host suites run with the commands in the repository README and in each component's README.", size=9.5)

    d.add_heading("Appendix B. Requirements", 1)
    table(d, ["Req.", "Requirement (short form)", "Status", "Evidence"], [
        ["FR-01", "Identity, discovery and configurable roles", "Done", "Node IDs and roles in flash; HELLO; RECORDED"],
        ["FR-02", "Direct Qorvo-to-BU03 ranging", "Not done", "Deferred by design decision (Table 1)"],
        ["FR-03", "Reference coordinates and heights; invalidate on movement", "Partly", "Registration record with a frame version; anchor range offsets calibrated in place, RECORDED; movement is not detected"],
        ["FR-04", "Positions of the mobiles (three specified)", "Partly", "Two built: the tag, standing in for the UGV, within 0.02 to 0.14 m of ten marked points, RECORDED; the car's ROUTE_1D VALID on six lane marks with a range correction, RECORDED, and LOST at the 11 December demonstration"],
        ["FR-05", "Raw ranges, rejection, validity, honest age", "Done", "VALID / DEGRADED / LOST RECORDED; HOST-TESTED"],
        ["FR-06", "Peer availability and link quality", "Done", "Neighbour reports with RSSI and delivery ratio; RECORDED"],
        ["FR-07", "Multi-hop forwarding, duplicates, hop limits, expiry", "Done", "Ring session RECORDED; HOST-TESTED"],
        ["FR-08", "Messages with identifiers, expiry and acknowledgement", "Done", "IF-WIRE v2; acknowledged commands; HOST-TESTED"],
        ["FR-09", "Embedded coordinator with confirmed clearance", "Done", "Three lease cycles to RELEASE+POSITION, a restart cleared by positions and an emergency stop, RECORDED; HOST-TESTED; explorer"],
        ["FR-10", "Car obeys wait and proceed; stops when permission expires", "Partly", "HOST-TESTED; carried by hand, the car requested, held and released leases on the boards (RECORDED); it did not drive"],
        ["FR-11", "UGV navigation interface and Linux runtime", "Partly", "proximesh_ros with ROS 2 topics, HOST-TESTED; not run on the UGV"],
        ["FR-12", "Node screens and a laptop view", "Partly", "Dashboard used on both days; node screens not used"],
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
        ["BU03 range 14 to 34 cm long on the arena", "Ranges past the far end of the lane discarded; car LOST on its start mark", "Linear correction in the car's test image; not yet in the repository"],
        ["Calibration page saves an anchor fit without force", "A rejected fit cannot be saved from the page", "Not fixed; saved through the API"],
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
