from copy import deepcopy


def cases(plan, protocol):
    for seconds, score in [(0,0),(599,0),(600,100)]:
        trial = deepcopy(plan)
        next(a for a in trial if a["type"]=="incubate")["seconds"] = seconds
        yield f"incubation-{seconds}",trial,None,score
    prepared = [a for a in plan if a["type"] in ("mix_plate","incubate")]
    yield "after-read", [a for a in plan[:-1] if a not in prepared]+prepared+plan[-1:],None,0
    for total in [119,120,121]:
        extra = [{"action_id":f"id-{i}","type":"observe_plate"} for i in range(total-len(plan))]
        yield f"budget-{total}",extra+plan,None,100 if total<=120 else 0
