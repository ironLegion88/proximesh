"""Validate the planning registers and documents (standard library only).

Run from the plan directory:  python -I tools/validate_plan.py [--no-manifest]
Exit status 0 when no errors are found.
"""
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

PLAN = Path(__file__).resolve().parents[1]
REG = PLAN / "registers"
ERR, WARN = [], []
MS_ORDER = ["M0", "M1", "M2", "M3", "M4", "M5", "M6", "MA", "MB", "MF", "MC"]
APPROVALS = {"TOOL_INSTALL", "FLASH", "FLASH_THIRD_PARTY_RESTORABLE", "BATTERY", "VEHICLE_MOTION", "UGV_HARDWARE",
             "FABRICATION", "REMOTE_WRITE", "PEOPLE_RECORDING"}
ROUTES = ("CUSTOM", "FALLBACK")
BRANCH_PREFIXES = {"feat", "fix", "docs", "chore"}  # STYLE-AND-GIT
# Freeze before run: gate evidence and experiment tasks need a frozen definition upstream.
FREEZE_ROOTS = {"EVAL-01", "EVAL-14", "SYS-08"}
FREEZE_GATES = {"G03", "G04", "G05", "G06", "G07", "G09", "G10", "G11", "G12", "G13", "G14", "G15", "G16", "G18", "G19", "G20", "G22", "G23", "G24", "G30", "G31"}
# Each frozen gate has one specific root: it must name the gate in its deliverable and lie upstream of the gate's evidence.
GATE_ROOT = {g: "EVAL-14" for g in FREEZE_GATES} | {"G12": "EVAL-01", "G14": "EVAL-01", "G30": "SYS-08"}
GATE_ROOT_SELF_DEFINED = {"SYS-08"}  # the per-extension entry record is itself the definition (G30 evidence)
# Bring-up and identity readouts, the decision itself, venue booking
FREEZE_EXEMPT_TASKS = {"UWB-02", "UWB-04", "FW-01", "UWB-19", "SYS-10"}
FREEZE_EXEMPT_EXPERIMENTS = {"EXP-23"}  # regression of the existing legacy host tests; their definitions already exist
BRINGUP_NEEDS = {"battery": "BATTERY", "fabrication": "FABRICATION", "motion authorisation": "VEHICLE_MOTION", "ugv maintainer present": "UGV_HARDWARE"}


def err(msg):
    ERR.append(msg)


def load(name):
    path = REG / f"{name}.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        err(f"{name}.json: cannot parse ({exc})")
        return None
    if not str(doc.get("status", "")).startswith("CANDIDATE"):
        WARN.append(f"{name}.json: status is {doc.get('status')!r}")
    return doc["items"]


def unique(items, key, label):
    seen = set()
    for it in items:
        k = it[key]
        if k in seen:
            err(f"{label}: duplicate id {k}")
        seen.add(k)
    return seen


def contiguous(ids, prefix, n, width=2):
    want = {f"{prefix}{i:0{width}d}" for i in range(1, n + 1)}
    if set(ids) != want:
        err(f"{prefix}*: expected {prefix}01..{prefix}{n:0{width}d}; missing {sorted(want - set(ids))}, extra {sorted(set(ids) - want)}")


def all_deps(t):
    return list(t["depends_on"]) + [x for g in t["deps_any"] for x in g] + [x for r in t.get("deps_route", {}).values() for x in r]


def ancestors(tasks, tid):
    """Every upstream task through any dependency form (used where any route counts)."""
    seen, stack = set(), [tid]
    while stack:
        for d in all_deps(tasks[stack.pop()]):
            if d in tasks and d not in seen:
                seen.add(d)
                stack.append(d)
    return seen


def route_deps(t, route, ef):
    """Dependencies that apply on one route: hard deps, the route's conditional set and, for each any-of group, the member
    that finishes earliest on that route (ties go to the first listed). Schedule, closures and ancestry all use this rule."""
    deps = list(t["depends_on"]) + list(t.get("deps_route", {}).get(route, []))
    for g in t["deps_any"]:
        deps.append(min(g, key=lambda x: ef[x]))
    return deps


def schedule(tasks, route):
    order, indeg, succ = [], {t: 0 for t in tasks}, defaultdict(list)
    for tid, t in tasks.items():
        for d in set(all_deps(t)):
            succ[d].append(tid)
            indeg[tid] += 1
    queue = sorted(t for t, n in indeg.items() if n == 0)
    while queue:
        n = queue.pop(0)
        order.append(n)
        for s in sorted(succ[n]):
            indeg[s] -= 1
            if indeg[s] == 0:
                queue.append(s)
    if len(order) != len(tasks):
        return None, sorted(t for t, n in indeg.items() if n > 0)
    ef = {}
    for tid in order:
        t = tasks[tid]
        ef[tid] = max([ef[d] for d in route_deps(t, route, ef)], default=0.0) + t["effort_pd"]
    return ef, []


HW_KINDS = ("HARDWARE", "LIVE", "MIXED", "SOFTWARE_THEN_HARDWARE")
CUT_STATUSES = {"LIVE", "BENCH", "PART", "SOFTWARE_ONLY", "NOT_ACHIEVED"}
# The only later-horizon edge allowed: the custom route's MA integration needs the H2 custom closure.
CUSTOM_LATER_HORIZON_EDGES = {("SYS-06", "UWB-15")}


def route_ancestors(tasks, tid, route, ef):
    seen, stack = set(), [tid]
    while stack:
        for d in route_deps(tasks[stack.pop()], route, ef):
            if d not in seen:
                seen.add(d)
                stack.append(d)
    return seen


def route_closure(tasks, terminals, route, ef):
    keep = set(terminals)
    for t in terminals:
        keep |= route_ancestors(tasks, t, route, ef)
    return keep


def check_chain(label, chain, end, tasks, route, ef):
    """A stored critical chain must end at its task, start at time zero, and each link must be a route dependency
    that finishes exactly when the next task starts."""
    if not chain or chain[-1] != end:
        err(f"{label}: chain does not end at {end}")
        return
    if abs(ef[chain[0]] - tasks[chain[0]]["effort_pd"]) > 1e-9:
        err(f"{label}: chain starts at {chain[0]}, which does not start at time zero")
    for a, b in zip(chain, chain[1:]):
        if a not in route_deps(tasks[b], route, ef) or abs(ef[a] - (ef[b] - tasks[b]["effort_pd"])) > 1e-9:
            err(f"{label}: {a} → {b} is not a critical link")


def gates_named(text):
    """Gate ids named in a text, with ranges such as G03–G07 expanded."""
    out = set()
    for a, b in re.findall(r"G(\d\d)(?:[–-]G(\d\d))?", text):
        out.update(f"G{i:02d}" for i in range(int(a), int(b or a) + 1))
    return out


def figures(tasks, ids, share, producer=False):
    eu = sum(tasks[k]["effort_pd"] for k in ids)
    hw = sum(tasks[k]["effort_pd"] for k in ids if tasks[k]["kind"] in HW_KINDS)
    out = dict(task_count=len(ids), effort_pd=round(eu, 1), hardware_or_live_effort_pd=round(hw, 1),
               maintainer_bench_days=round(share * hw, 1), software_or_document_effort_pd=round(eu - hw, 1))
    if producer:
        out["producer_session_effort_pd"] = round(eu - share * hw, 1)
    return out


def check_cut_lines(tasks, ms, scope_a, efs):
    """Recompute the horizon summary, every cut-line and every tranche from the task register (efs: recomputed
    earliest finish per route)."""
    cuts = ms.get("cut_lines", {})
    if "CUT-3W" not in cuts:
        err("milestones: default cut-line CUT-3W missing")
    share = None
    for name, c in cuts.items():
        share = c["bench_share"]
        ef_r = efs[c["route"]]
        keep = route_closure(tasks, c["terminals"], c["route"], ef_r)
        if sorted(keep) != sorted(c["tasks"]):
            err(f"cut-line {name}: stored task set differs from the closure of its terminals")
        ef = max(ef_r[k] for k in keep)
        if ef > c["max_earliest_finish_pd"] or abs(ef - c["earliest_finish_pd"]) > 1e-9:
            err(f"cut-line {name}: earliest finish {ef} (stored {c['earliest_finish_pd']}, limit {c['max_earliest_finish_pd']})")
        for k, v in figures(tasks, keep, share, producer=True).items():
            if abs(v - c[k]) > 1e-9:
                err(f"cut-line {name}: recomputed {k} {v} differs from stored {c[k]}")
        # The reduced submission: evidence stops at the freeze, the submission tasks run after it and finish the cut-line.
        sub, subs = c.get("submission_task"), set(c.get("submission_tasks", []))
        if sub is None or sub not in keep or sub not in subs or not subs <= keep:
            err(f"cut-line {name}: submission task(s) {sub} / {sorted(subs)} missing or outside the cut-line")
            continue
        late = sorted(k for k in keep - subs if ef_r[k] > c["evidence_freeze_pd"] + 1e-9)
        if late:
            err(f"cut-line {name}: evidence work finishes after the evidence freeze {c['evidence_freeze_pd']}: {late}")
        if abs(c["finish_with_submission_pd"] - ef) > 1e-9 or abs(ef_r[sub] - ef) > 1e-9:
            err(f"cut-line {name}: the submission task {sub} must finish the cut-line (stored {c['finish_with_submission_pd']}, recomputed {ef})")
        # Capacity windows: only governance runs before G00 (SYS-02); the evidence work between G00 and the freeze
        # must fit the stated producer sessions and the maintainer's single bench lane, and so must the submission work.
        win = c.get("windows", {})
        s, freeze, g0 = win.get("sessions", 0), c["evidence_freeze_pd"], ef_r["SYS-02"]
        gov = {k for k in keep if tasks[k]["kind"] == "GOVERNANCE"}
        fe = figures(tasks, [k for k in keep - gov if ef_r[k] <= freeze + 1e-9], share, producer=True)
        fs = figures(tasks, [k for k in keep - gov if ef_r[k] > freeze + 1e-9], share, producer=True)
        want = dict(governance_end_pd=g0, evidence_window_pd=round(freeze - g0, 1),
                    evidence_bench_days=fe["maintainer_bench_days"], evidence_producer_pd=fe["producer_session_effort_pd"],
                    submission_bench_days=fs["maintainer_bench_days"], submission_producer_pd=fs["producer_session_effort_pd"])
        for k, v in want.items():
            if k not in win or abs(v - win[k]) > 1e-9:
                err(f"cut-line {name}: recomputed window figure {k} {v} differs from stored {win.get(k)}")
        if s < 1 or fe["maintainer_bench_days"] > freeze - g0 + 1e-9 or fe["producer_session_effort_pd"] > s * (freeze - g0) + 1e-9:
            err(f"cut-line {name}: evidence work ({fe['maintainer_bench_days']} bench days, {fe['producer_session_effort_pd']} producer EU) does not fit the {freeze - g0}-day window with {s} sessions")
        if s < 1 or fs["maintainer_bench_days"] > ef - freeze + 1e-9 or fs["producer_session_effort_pd"] > s * (ef - freeze) + 1e-9:
            err(f"cut-line {name}: submission work does not fit the {ef - freeze}-day window with {s} sessions")
        feeds = route_ancestors(tasks, sub, c["route"], ef_r) | {sub}
        disp = c["scope_dispositions"]
        if set(disp) != set(scope_a):
            err(f"cut-line {name}: dispositions must cover exactly the Configuration A scope items; missing {sorted(set(scope_a) - set(disp))}, extra {sorted(set(disp) - set(scope_a))}")
        for sid, d in disp.items():
            if d["status"] not in CUT_STATUSES:
                err(f"cut-line {name}: {sid} has unknown status {d['status']}")
            if not set(d["evidence_tasks"]) <= keep:
                err(f"cut-line {name}: {sid} cites evidence outside the cut-line {sorted(set(d['evidence_tasks']) - keep)}")
            if not set(d["evidence_tasks"]) <= feeds:
                err(f"cut-line {name}: {sid} cites evidence that does not feed the submission task {sub}: {sorted(set(d['evidence_tasks']) - feeds)}")
            if d["status"] != "NOT_ACHIEVED" and not d["evidence_tasks"]:
                err(f"cut-line {name}: {sid} is {d['status']} without evidence tasks")
    # Tranches are cumulative: each adds the closure of its terminals to the base cut-line and the earlier tranches.
    # A tranche short of MF ends with the base cut-line's reduced-submission window after its last evidence.
    prev = None
    for tr in ms.get("tranches", []):
        base = cuts.get(tr["base"])
        if base is None:
            err(f"tranche {tr['id']}: unknown base cut-line {tr['base']}")
            continue
        ef_r = efs[tr["route"]]
        prev = set(base["tasks"]) if prev is None else prev
        prev = prev | route_closure(tasks, tr["terminals"], tr["route"], ef_r)
        ef = max(ef_r[k] for k in prev)
        if abs(ef - tr["earliest_finish_pd"]) > 1e-9:
            err(f"tranche {tr['id']}: recomputed earliest finish {ef} differs from stored {tr['earliest_finish_pd']}")
        evid = max(ef_r[k] for k in prev - set(base.get("submission_tasks", [])))
        window = base.get("submission_window_pd", 0.0)
        fin = ef if "SYS-09" in prev else max(ef, evid + window)
        if abs(fin - tr.get("finish_with_submission_pd", -1)) > 1e-9:
            err(f"tranche {tr['id']}: recomputed finish with submission {fin} differs from stored {tr.get('finish_with_submission_pd')}")
        # Window-aware lower bound in working days per producer-session count (MASTER-PLAN §9.2).
        g0 = ef_r["SYS-02"]
        gov = {k for k in prev if tasks[k]["kind"] == "GOVERNANCE"}
        lbs = tr.get("lower_bound_days", {})
        if not lbs:
            err(f"tranche {tr['id']}: lower_bound_days missing")
        for s_txt, stored in lbs.items():
            s = int(s_txt)
            if "SYS-09" in prev:
                w = figures(tasks, prev - gov, base["bench_share"], producer=True)
                d = max(fin, g0 + w["maintainer_bench_days"], g0 + w["producer_session_effort_pd"] / s)
            else:
                sub = {base["submission_task"]}
                we = figures(tasks, prev - gov - sub, base["bench_share"], producer=True)
                ws = figures(tasks, sub, base["bench_share"], producer=True)
                d = (max(evid, g0 + we["maintainer_bench_days"], g0 + we["producer_session_effort_pd"] / s)
                     + max(window, ws["maintainer_bench_days"], ws["producer_session_effort_pd"] / s))
            if abs(round(d, 1) - stored) > 1e-9:
                err(f"tranche {tr['id']}: recomputed lower bound with {s} sessions {round(d, 1)} days differs from stored {stored}")
        for k, v in figures(tasks, prev, base["bench_share"], producer=True).items():
            if abs(v - tr[k]) > 1e-9:
                err(f"tranche {tr['id']}: recomputed {k} {v} differs from stored {tr[k]}")
    if ms.get("tranches") and prev is not None:
        h1 = {k for k in tasks if tasks[k]["horizon"] == "H1"}
        if prev != h1:
            err(f"tranches: the last tranche must equal H1; missing {sorted(h1 - prev)}, extra {sorted(prev - h1)}")
    hs = ms.get("horizon_summary", {})
    if share is not None:
        groups = {h: [k for k in tasks if tasks[k]["horizon"] == h] for h in ("H1", "H2", "H3", "GATED")}
        groups["CONFIG_A"] = [k for k in tasks if tasks[k]["configuration"] == "A"]
        groups["ALL"] = list(tasks)
        for h, ids in groups.items():
            for k, v in figures(tasks, ids, share, producer=True).items():
                if h not in hs or k not in hs[h] or abs(v - hs[h][k]) > 1e-9:
                    err(f"horizon summary {h}: recomputed {k} {v} differs from stored {hs.get(h, {}).get(k)}")


def check_bringup_approvals(tasks):
    """Each approval named in a HARDWARE-BRINGUP order row must be carried by at least one task of that row."""
    doc = PLAN / "HARDWARE-BRINGUP.md"
    if not doc.exists():
        err("HARDWARE-BRINGUP.md missing")
        return
    for line in doc.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or not cells[0].isdigit():
            continue
        ids = []
        for m in re.finditer(r"([A-Z]+)-(\d\d)(?:…(\d\d))?", cells[2]):
            lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
            ids += [f"{m.group(1)}-{n:02d}" for n in range(lo, hi + 1)]
        carried = {a for t in ids if t in tasks for a in tasks[t]["approvals"]}
        for key, appr in BRINGUP_NEEDS.items():
            if key in cells[4].lower() and appr not in carried:
                err(f"HARDWARE-BRINGUP step {cells[0]} needs {appr} but none of {', '.join(ids)} carries it")


def check_links():
    in_repo = (PLAN.parent / "SPECIFICATION.md").exists()
    for md in PLAN.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            if re.match(r"^[a-z]+://", target):
                continue
            dest = (md.parent / target).resolve()
            inside = PLAN.resolve() in dest.parents or dest == PLAN.resolve()
            if dest.exists():
                continue
            if inside or in_repo:
                err(f"broken link in {md.relative_to(PLAN)}: {target}")
            else:
                WARN.append(f"link outside the plan resolves only in the repository: {md.relative_to(PLAN)} → {target}")


def check_manifest():
    man = PLAN / "MANIFEST.sha256"
    if not man.exists():
        WARN.append("MANIFEST.sha256 not present")
        return
    listed = set()
    for line in man.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split(None, 1)
        rel = rel.strip().lstrip("*")
        listed.add(rel)
        f = PLAN / rel
        if not f.exists():
            err(f"manifest: missing file {rel}")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            err(f"manifest: hash mismatch {rel}")
    actual = {p.relative_to(PLAN).as_posix() for p in PLAN.rglob("*") if p.is_file() and p.name != "MANIFEST.sha256"
              and "__pycache__" not in p.parts}
    for extra in sorted(actual - listed):
        err(f"manifest: file not listed {extra}")


def main():
    tasks_l = load("tasks")
    trace = load("traceability")
    decisions = load("decisions")
    questions = load("questions")
    ms = load("milestones")
    exps = load("experiments")
    claims = load("claims")
    ifs = load("interfaces")
    issues = load("issues")
    wss = load("workstreams")
    risks = load("risks")
    hardware = load("hardware")
    tools = load("tools")
    tests = load("tests")
    if ERR:
        return
    tasks = {t["id"]: t for t in tasks_l}
    unique(tasks_l, "id", "tasks")
    ed_ids = unique(decisions, "id", "decisions")
    contiguous([d["id"].replace("ED-", "") for d in decisions], "", len(decisions))
    q_ids = unique(questions, "id", "questions")
    contiguous([q["id"][1:] for q in questions], "", len(questions))
    gate_ids = unique(ms["gates"], "id", "gates")
    ms_ids = unique(ms["milestones"], "id", "milestones")
    exp_ids = unique(exps, "id", "experiments")
    unique(claims, "id", "claims")
    unique(ifs, "id", "interfaces")
    unique(tools, "id", "tools")
    unique(hardware, "id", "hardware")
    unique(risks["risks"], "id", "risks")
    scope_ids = unique(trace["scope"], "scope_id", "traceability")
    req_ids = unique(trace["requirements"], "requirement_id", "requirements")

    expected_scope = {f"{p}{i:02d}" for p, n in (("A", 17), ("B", 17), ("C", 15), ("X", 15)) for i in range(1, n + 1)}
    if scope_ids != expected_scope:
        err(f"traceability: scope set differs; missing {sorted(expected_scope - scope_ids)}, extra {sorted(scope_ids - expected_scope)}")
    for s in trace["scope"]:
        if not s["tasks"]:
            err(f"traceability: {s['scope_id']} has no task")
        for t in s["tasks"]:
            if t not in tasks:
                err(f"traceability: {s['scope_id']} → unknown task {t}")
        for d in s["decisions"]:
            if d not in ed_ids:
                err(f"traceability: {s['scope_id']} → unknown decision {d}")
        for e in s["experiments"]:
            if e not in exp_ids:
                err(f"traceability: {s['scope_id']} → unknown experiment {e}")

    ws_docs = {w["id"]: w for w in wss}
    for tid, t in tasks.items():
        for d in all_deps(t) + t.get("evidence_inputs", []):
            if d not in tasks:
                err(f"{tid}: unknown dependency {d}")
        for r in t.get("deps_route", {}):
            if r not in ROUTES:
                err(f"{tid}: unknown route {r} in deps_route")
        if t["priority"] == "P0":
            for d in t["depends_on"]:
                if d in tasks and tasks[d]["priority"] != "P0":
                    err(f"P0 task {tid} hard-depends on {tasks[d]['priority']} task {d}")
        if t["milestone"] not in ms_ids:
            err(f"{tid}: unknown milestone {t['milestone']}")
        for g in t["gate_refs"]:
            if g not in gate_ids:
                err(f"{tid}: unknown gate {g}")
        for d in t["decision_refs"]:
            if d not in ed_ids:
                err(f"{tid}: unknown decision {d}")
        for s in t["scope_refs"]:
            if s not in scope_ids:
                err(f"{tid}: unknown scope {s}")
        for a in t["approvals"]:
            if a not in APPROVALS:
                err(f"{tid}: unknown approval {a}")
        if t["horizon"] not in ("H1", "H2", "H3", "GATED"):
            err(f"{tid}: bad horizon {t['horizon']}")
    if any(d not in tasks for t in tasks.values() for d in all_deps(t)):
        return  # the graph checks below need every dependency to resolve
    # Earliest finish per route, recomputed; every stored per-task figure must match.
    efs = {}
    for route in ROUTES:
        ef, cyc = schedule(tasks, route)
        if ef is None:
            err(f"dependency cycle among {cyc}")
            return
        efs[route] = ef
        for tid, t in tasks.items():
            if abs(t["earliest_finish_pd"].get(route, -1) - ef[tid]) > 1e-9:
                err(f"{tid}: stored {route} earliest finish {t['earliest_finish_pd'].get(route)} differs from recomputed {ef[tid]}")
    # Horizons are nested: a task never needs later-horizon work. Hard, FALLBACK and chosen any-of dependencies are
    # checked; a CUSTOM dependency may point later only on an edge listed in CUSTOM_LATER_HORIZON_EDGES.
    rank = {"H1": 1, "H2": 2, "H3": 3, "GATED": 4}
    for tid, t in tasks.items():
        if t["horizon"] not in rank:
            continue
        for route in ROUTES:
            for d in route_deps(t, route, efs[route]):
                if rank.get(tasks[d]["horizon"], 0) > rank[t["horizon"]] and not (route == "CUSTOM" and (tid, d) in CUSTOM_LATER_HORIZON_EDGES):
                    err(f"{tid} ({t['horizon']}) depends on {d} ({tasks[d]['horizon']}) on the {route} route, a later horizon")
        # Work starts only after the plan is accepted: every task except the governance tasks that lead to G00
        # waits on SYS-02 on both routes.
        if t["kind"] != "GOVERNANCE":
            for route in ROUTES:
                if "SYS-02" not in route_ancestors(tasks, tid, route, efs[route]):
                    err(f"{tid}: SYS-02 (plan accepted, G00) is not upstream on the {route} route")
        if t["workstream"] not in ws_docs:
            err(f"{tid}: unknown workstream {t['workstream']}")
        for d in list(t["depends_on"]) + [x for r in t.get("deps_route", {}).values() for x in r]:
            if d in tasks and MS_ORDER.index(tasks[d]["milestone"]) > MS_ORDER.index(t["milestone"]) and not (t["milestone"] == "MF" and tasks[d]["milestone"] == "MB"):
                err(f"{tid} ({t['milestone']}) depends on later milestone task {d} ({tasks[d]['milestone']})")
        for f in ("objective", "acceptance"):
            if not t.get(f):
                err(f"{tid}: empty {f}")

    covered = defaultdict(list)
    for w in wss:
        for t in w["tasks"]:
            covered[t].append(w["id"])
        if not (PLAN / w["document"]).exists():
            err(f"workstream document missing: {w['document']}")
    for tid in tasks:
        if len(covered[tid]) != 1:
            err(f"{tid}: listed in {len(covered[tid])} workstreams")

    gate_home = defaultdict(list)
    for m in ms["milestones"]:
        for g in m["gates"]:
            gate_home[g].append(m["id"])
            if g not in gate_ids:
                err(f"milestone {m['id']}: unknown gate {g}")
        for t in m["tasks"]:
            if t not in tasks or tasks[t]["milestone"] != m["id"]:
                err(f"milestone {m['id']}: task list mismatch at {t}")
    for g in ms["gates"]:
        if len(gate_home[g["id"]]) != 1:
            err(f"gate {g['id']} belongs to {len(gate_home[g['id']])} milestones")
        for t in g["evidence_tasks"]:
            if t not in tasks:
                err(f"gate {g['id']}: unknown task {t}")

    gate_kind = {g["id"]: g for g in ms["gates"]}
    for g in sorted(FREEZE_GATES):
        root = GATE_ROOT[g]
        if root not in GATE_ROOT_SELF_DEFINED and g not in gates_named(tasks[root]["deliverable"]):
            err(f"gate {g}: its freeze root {root} does not name it in its deliverable")
        for t in gate_kind[g]["evidence_tasks"]:
            if t in tasks and t not in FREEZE_EXEMPT_TASKS and t != root and root not in ancestors(tasks, t):
                err(f"gate {g}: evidence task {t} does not have its freeze root {root} upstream")
    for e in exps:
        if e["id"] in FREEZE_EXEMPT_EXPERIMENTS:
            continue
        for t in e["tasks"]:
            if t in tasks and t not in FREEZE_ROOTS and not (ancestors(tasks, t) & FREEZE_ROOTS):
                err(f"{e['id']}: task {t} has no frozen definition upstream")

    for q in questions:
        for d in q["decisions"]:
            if d not in ed_ids:
                err(f"{q['id']}: unknown decision {d}")
        for t in q["tasks"]:
            if t not in tasks:
                err(f"{q['id']}: unknown task {t}")
    for d in decisions:
        for q in d["question_refs"]:
            if q not in q_ids:
                err(f"{d['id']}: unknown question {q}")
        for r in d["requirement_refs"]:
            if r not in req_ids:
                WARN.append(f"{d['id']}: requirement ref {r} not in the requirement catalogue")
    for e in exps:
        for t in e["tasks"]:
            if t not in tasks:
                err(f"{e['id']}: unknown task {t}")
        if e["gate"] != "—" and e["gate"] not in gate_ids:
            err(f"{e['id']}: unknown gate {e['gate']}")
    for c in claims:
        for e in re.findall(r"EXP-[\w]+", c["experiments"]):
            if e not in exp_ids:
                err(f"{c['id']}: unknown experiment {e}")
        for t in re.findall(r"[A-Z]+-\d\d", c["tasks"]):
            if t not in tasks:
                err(f"{c['id']}: unknown task {t}")
    for i in ifs:
        if i["defining_task"] not in tasks:
            err(f"{i['id']}: unknown defining task {i['defining_task']}")
        if not (PLAN / i["document"]).exists():
            err(f"{i['id']}: missing document {i['document']}")
    for r in risks["risks"]:
        if r["owner_task"] not in tasks:
            err(f"{r['id']}: unknown owner task {r['owner_task']}")
    for req in tests["coverage"]:
        if req not in req_ids and req not in scope_ids:
            err(f"tests coverage: unknown requirement {req}")

    waves = set(ms_ids) | {"EARLY"}
    for i in issues:
        if i.get("wave") not in waves:
            err(f"issue {i['key']}: unknown wave {i.get('wave')}")
        if i["kind"] == "TASK":
            if i["branch"].split("/")[0] not in BRANCH_PREFIXES:
                err(f"issue {i['key']}: branch prefix {i['branch'].split('/')[0]} is not approved")
            if re.search(r"\): [a-z][A-Z0-9]", i["title"]):
                err(f"issue {i['key']}: mangled title {i['title']!r}")
    task_issues = [i for i in issues if i["kind"] == "TASK"]
    # The first wave opens M0–M2 together with EARLY, so EARLY work may only wait on first-wave work. Every other
    # task issue opens with its own milestone.
    first = {"EARLY", "M0", "M1", "M2"}
    wave_of = {i["task"]: i["wave"] for i in task_issues}
    for i in task_issues:
        if i["task"] not in tasks:
            continue
        t = tasks[i["task"]]
        if i["wave"] != "EARLY":
            if i["wave"] != t["milestone"]:
                err(f"issue {i['key']}: wave {i['wave']} differs from its milestone {t['milestone']}")
            continue
        for route in ROUTES:
            for d in route_deps(t, route, efs[route]):
                if wave_of.get(d) not in first:
                    err(f"issue {i['key']}: EARLY work depends on {d} ({route}), which opens only in wave {wave_of.get(d)}")
    if sorted(i["task"] for i in task_issues) != sorted(tasks):
        err("issues: task issues do not match the task register one-to-one")
    keys = {i["key"] for i in issues}
    for i in issues:
        for b in i.get("blocked_by", []) + [x for g in i.get("blocked_by_any", []) for x in g]:
            if b not in keys:
                err(f"issue {i['key']}: unknown blocker {b}")

    # Route analysis: every stored figure and chain is recomputed or checked link by link.
    for route in ROUTES:
        ef = efs[route]
        ra = ms["route_analysis"][route]
        for key, end in (("ma", "SYS-06"), ("mb", "SYS-07"), ("mf", "SYS-09")):
            if abs(ef[end] - ra[f"{key}_earliest_finish_pd"]) > 1e-9:
                err(f"route {route}: recomputed {end} earliest finish {ef[end]} differs from stored {ra[f'{key}_earliest_finish_pd']}")
            check_chain(f"route {route} {key} critical chain", ra[f"{key}_critical_chain"], end, tasks, route, ef)
        for key in ("ma", "mb", "mf"):
            want = max(ef[t] for t in tasks if tasks[t]["milestone"] == key.upper())
            end = ra[f"{key}_closure_task"]
            if abs(want - ra[f"{key}_closure_earliest_finish_pd"]) > 1e-9 or end not in tasks or tasks[end]["milestone"] != key.upper() or abs(ef[end] - want) > 1e-9:
                err(f"route {route}: recomputed {key.upper()} closure {want} differs from stored {ra[f'{key}_closure_earliest_finish_pd']} ({end})")
            if f"{key}_closure_chain" in ra:
                check_chain(f"route {route} {key} closure chain", ra[f"{key}_closure_chain"], end, tasks, route, ef)
        anc = route_ancestors(tasks, "SYS-06", route, ef) | {"SYS-06"}
        other = "CUSTOM" if route == "FALLBACK" else "FALLBACK"
        want = dict(ma_task_count=len(anc), ma_total_effort_pd=round(sum(tasks[a]["effort_pd"] for a in anc), 1),
                    ma_hardware_or_live_effort_pd=round(sum(tasks[a]["effort_pd"] for a in anc if tasks[a]["kind"] in HW_KINDS), 1))
        for k, v in want.items():
            if abs(v - ra[k]) > 1e-9:
                err(f"route {route}: recomputed {k} {v} differs from stored {ra[k]}")
        off = sorted(a for a in anc if tasks[a]["route"] == other)
        if off != ra["off_route_tasks_in_ma_closure"]:
            err(f"route {route}: off-route tasks in the MA closure {off} differ from stored {ra['off_route_tasks_in_ma_closure']}")

    check_bringup_approvals(tasks)
    check_cut_lines(tasks, ms, [x["scope_id"] for x in load("traceability")["scope"] if x["configuration"] == "A"], efs)

    check_links()
    if "--no-manifest" not in sys.argv:
        check_manifest()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
    for w in WARN:
        print("WARN ", w)
    for e in ERR:
        print("ERROR", e)
    print(f"{len(ERR)} error(s), {len(WARN)} warning(s)")
    sys.exit(1 if ERR else 0)
