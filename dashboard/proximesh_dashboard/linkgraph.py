"""Direct-link graph for the map, built from NEIGHBOR_REPORT contents.

A report from node R lists what R hears: entries with `hops == 1` are direct neighbours (R received that node's
frames itself), entries with `hops >= 2` are routing-table entries and are not drawn. The RSSI in an entry is R's
view of the other node, so the two directions of a link can differ; the graph keeps one edge per node pair with the
strongest RSSI and the freshest report, and the per-direction values.
"""
from __future__ import annotations

NEIGHBOR_STALE_MS = 5000      # an edge older than this is drawn grey and dashed
NEIGHBOR_DROP_MS = 20000      # and is removed after this long


def _key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if (len(a), a) <= (len(b), b) else (b, a)


def build_graph(reports: dict, position_of, now_ms: float, stale_ms: float = NEIGHBOR_STALE_MS,
                drop_ms: float = NEIGHBOR_DROP_MS) -> dict:
    """`reports`: reporter id -> {"rx_ms", "entries": [{node, rssi_dbm, pdr, age_ms, hops}]}.

    `position_of(node_id)` returns (x_mm, y_mm) or None. Edges carry both end positions and are returned only when both ends have one;
    node ids with a direct link but no position are listed in `unplaced`. An entry's age is the time since the
    report arrived plus the age the reporter gave the entry.
    """
    pairs: dict[tuple, dict] = {}
    for reporter, rep in reports.items():
        for e in rep["entries"]:
            if e.get("hops") != 1 or str(e["node"]) == str(reporter):
                continue
            age = now_ms - rep["rx_ms"] + (e.get("age_ms") or 0)
            if age > drop_ms:
                continue
            other = str(e["node"])
            d = pairs.setdefault(_key(str(reporter), other), {"directions": []})
            d["directions"].append({"from": str(reporter), "to": other, "rssi_dbm": e.get("rssi_dbm"),
                                    "pdr": e.get("pdr"), "age_ms": round(age)})
    edges, unplaced = [], set()
    for (a, b), d in pairs.items():
        pa, pb = position_of(a), position_of(b)
        for node, p in ((a, pa), (b, pb)):
            if p is None:
                unplaced.add(node)
        if pa is None or pb is None:
            continue
        rssi = [x["rssi_dbm"] for x in d["directions"] if x["rssi_dbm"] is not None]
        age = min(x["age_ms"] for x in d["directions"])
        edges.append({"a": a, "b": b, "a_mm": [round(pa[0]), round(pa[1])], "b_mm": [round(pb[0]), round(pb[1])],
                      "rssi_dbm": max(rssi) if rssi else None, "age_ms": age,
                      "stale": age > stale_ms, "directions": d["directions"]})
    edges.sort(key=lambda e: (e["a"], e["b"]))
    return {"edges": edges, "unplaced": sorted(unplaced, key=lambda n: (len(n), n))}
