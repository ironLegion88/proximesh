from proximesh_dashboard.events import EventFactory


def ev(typ, payload, t_ms, status="VALID", age=0, node=None):
    f = EventFactory("S-test", "MOCK", "test")
    return f.make({"type": typ, "payload": payload, "quality": {"status": status},
                   "age_reported_ms": age, "source": {"node_id": node}}, int(t_ms * 1e6))
