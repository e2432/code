from copy import deepcopy


def cases(plan, protocol):
    for name, changes in [("wrong-reagent",{"reagent":"NaCl"}),("half-volume",{"volume_ml":25}),("over-volume",{"volume_ml":51})]:
        trial = deepcopy(plan)
        next(a for a in trial if a["type"]=="dispense").update(changes)
        yield name,trial,None,0
    trial = deepcopy(plan)
    del next(a for a in trial if a["type"]=="dispense")["volume_ml"]
    yield "missing-volume",trial,None,0
    weigh = [a for a in plan if a["type"]=="weigh_product"]
    yield "weigh-first",weigh+[a for a in plan if a not in weigh],None,0
    yield "no-wash",[a for a in plan if a["type"]!="wash"],None,0
    yield "after-finish",plan+[{"type":"observe","action_id":"late"}],None,0
    yield "valid-recovery-loss",plan,{"retained_mass_g":0.85,"expected_outcome":"postprocess_failed"},100
    for limit in [99,100,101]:
        extra=[{"type":"observe","action_id":f"extra-{i}"} for i in range(limit-len(plan))]
        yield f"actions-{limit}",extra+plan,None,100 if limit<=100 else 0
