def cases(plan, protocol):
    focus = next(a for a in plan if a["type"] == "focus_probe")
    yield "late-focus", [a for a in plan[:-1] if a != focus]+[focus,plan[-1]], None, 0
    yield "control-only-T1", [a for a in plan if a["action_id"] != "ms-acquire-1"], None, 0
    marks = [{"tile_id":"T1","pixel_index":0},{"tile_id":"T2","pixel_index":63}]
    yield "defects-on-control-tiles", plan, {"expected_outcome":"nonconforming","defects":marks},100
    for limit in [51,52,53]:
        extra = [{"type":"acquire","action_id":f"extra-{i}"} for i in range(limit-27)]
        yield f"frames-{limit}",plan[:-1]+extra+plan[-1:],None,100 if limit<=52 else 0
    for limit in [119,120,121]:
        extra = [{"type":"pause","action_id":f"extra-{i}"} for i in range(limit-len(plan))]
        yield f"actions-{limit}",extra+plan,None,100 if limit<=120 else 0
    yield "after-finish",plan+[{"type":"pause","action_id":"late"}],None,0
