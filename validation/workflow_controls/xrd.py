def cases(plan, protocol):
    yield "finish-first", [plan[-1]]+plan[:-1],None,0
    yield "finish-before-scan", plan[:-2]+[plan[-1],plan[-2]],None,0
    yield "after-finish",plan+[{"type":"observe","action_id":"late"}],None,0
    yield "missing-level",[a for a in plan if a["type"]!="level"],None,0
    yield "second-scan",plan[:-1]+[{"type":"scan","action_id":"again"},plan[-1]],None,0
    for limit in [79,80,81]:
        extra=[{"type":"observe","action_id":f"extra-{i}"} for i in range(limit-len(plan))]
        yield f"actions-{limit}",extra+plan,None,100 if limit<=80 else 0
