"""Joint assignment models. A chromosome has one gene per outstanding occurrence."""
import random
import time
from collections import Counter, defaultdict
from datetime import date
from ortools.sat.python import cp_model
from app.penalties import extra_counts
from app.problem import Occupancy, Problem, session_key, validate


def materialize(problem,choices):
    result=[dict(s) for s in problem.pinned]
    protected={session_key(s) for s in result}
    used={s["session_id"] for s in result}
    numbers=Counter()
    for c in sorted(choices,key=lambda c:c.key()):
        if c.key() in protected:
            continue
        numbers[c.req]+=1
        while f"{c.req}.{numbers[c.req]}" in used:
            numbers[c.req]+=1
        s=c.session(numbers[c.req])
        used.add(s["session_id"])
        result.append(s)
    return result


def cp_sat(p,seconds,seed):
    model=cp_model.CpModel()
    assignments={}
    usage=defaultdict(list)
    budgets=defaultdict(list)
    bounds={}
    days=defaultdict(list)
    objective=[]
    for rid,choices in p.domains.items():
        variables=[]
        for c in choices:
            x=model.new_bool_var("")
            assignments[c]=x
            variables.append(x)
            objective.append(c.cost*x)
            days[rid,c.day].append(x)
            for resource in c.resources:
                usage[resource,c.day].append((c.start,c.end,x))
            for key,units,bound in p.limits(c):
                budgets[key].append(units*x)
                bounds[key]=bound
        model.add(sum(variables)==p.target[rid])
    for pin in p.pinned:
        model.add(assignments[p.lookup[session_key(pin)]]==1)
    for intervals in usage.values():
        boundaries=sorted({a for a,_,_ in intervals})
        for boundary in boundaries:
            active=[x for a,b,x in intervals if a<=boundary<b]
            if len(active)>1:
                model.add_at_most_one(active)
    for key,terms in budgets.items():
        model.add(sum(terms)<=bounds[key])
    teaching_days=defaultdict(list)
    for (rid,_),variables in days.items():
        if p.reqs[rid].get("min_teaching_days"):
            active=model.new_bool_var("")
            model.add_max_equality(active,variables)
            teaching_days[rid].append(active)
        excess=model.new_int_var(0,p.target[rid],"")
        model.add(excess>=sum(variables)-1)
        objective.append(excess*p.data["weights"]["repeat_day"])
    for rid,indicators in teaching_days.items():
        model.add(sum(indicators)>=p.reqs[rid]["min_teaching_days"])
    extra=extra_counts(p,assignments.items(),model)
    objective.extend(value*p.data["weights"][key] for key,value in extra.items())
    model.minimize(sum(objective))
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=seconds
    solver.parameters.random_seed=seed
    solver.parameters.num_search_workers=1
    status=solver.solve(model)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        return [],solver.status_name(status),[]
    return [c for c,x in assignments.items() if solver.value(x)],solver.status_name(status),[]


def evolution(p,seconds,seed,memetic):
    rng=random.Random(seed)
    deadline=time.monotonic()+seconds
    fixed=[p.lookup[session_key(s)] for s in p.pinned]
    taken=Counter(c.req for c in fixed)
    genes=[rid for rid in sorted(p.target,key=lambda k:len(p.domains[k])/p.target[k]) for _ in range(p.target[rid]-taken[rid])]
    weight=p.data["weights"]["repeat_day"]

    def repair(parent,local=False):
        occ=Occupancy(p)
        for c in fixed:
            occ.add(c)
        child=[]
        missing=penalty=0
        for rid,old in zip(genes,parent):
            if old is not None and occ.fits(old) and not (local and rng.random()<0.2):
                options=[old]
            else:
                domain=p.domains[rid]
                pool=rng.sample(domain,min(24,len(domain)))
                options=[c for c in pool if occ.fits(c)]
                if old and occ.fits(old):
                    options.append(old)
                if not options:
                    options=[c for c in domain if occ.fits(c)]
            if not options:
                child.append(None)
                missing+=1
                continue
            def added(c):
                return c.cost+weight*int(occ.days[(rid,c.day)]>0)
            minimum=p.reqs[rid].get("min_teaching_days") or 0
            if minimum and sum(1 for k in occ.days if k[0]==rid)<minimum:
                options=[c for c in options if not occ.days[rid,c.day]] or options
            pick=min(options,key=added)
            penalty+=added(pick)
            occ.add(pick)
            child.append(pick)
        missing+=sum(max(0,(r.get("min_teaching_days") or 0)-sum(1 for k in occ.days if k[0]==rid)) for rid,r in p.reqs.items())
        extra=extra_counts(p,[(c,1) for c in fixed+child if c is not None])
        penalty+=sum(n*p.data["weights"][k] for k,n in extra.items())
        return (missing,penalty),child

    initial=[None]*len(genes)
    population=[repair(initial)]
    while len(population)<18 and time.monotonic()<deadline:
        population.append(repair(initial))
    best=min(population,key=lambda x:x[0])
    trace=[{"generation":0,"missing":best[0][0],"penalty":best[0][1]}]
    generation=0
    def tournament():
        return min(rng.choices(population,k=3),key=lambda x:x[0])[1]
    while time.monotonic()<deadline and generation<250:
        next_pop=[best]
        while len(next_pop)<18 and time.monotonic()<deadline:
            a,b=tournament(),tournament()
            split=rng.randrange(len(genes)+1)
            child=a[:split]+b[split:]
            for i in range(len(child)):
                if rng.random()<0.06:
                    child[i]=None
            candidate=repair(child)
            if memetic:
                alternative=repair(candidate[1],True)
                candidate=min(candidate,alternative,key=lambda x:x[0])
            next_pop.append(candidate)
        population=next_pop
        best=min(population,key=lambda x:x[0])
        generation+=1
        trace.append({"generation":generation,"missing":best[0][0],"penalty":best[0][1]})
        if best[0]==(0,0):
            break
    return fixed+[c for c in best[1] if c is not None],"HEURISTIC_FEASIBLE" if best[0][0]==0 else "NO_VALID_SOLUTION_FOUND",trace


def run(data,mode,algorithm,seconds=10,seed=42,pinned=(),reference=(),weekly_reference=None):
    start=time.perf_counter()
    cpu=time.process_time()
    preferences=defaultdict(set)
    def solve(problem,budget):
        if problem.errors:
            return [],"PRECHECK_FAILED",[]
        if algorithm=="CP-SAT":
            return cp_sat(problem,max(0.01,budget),seed)
        return evolution(problem,max(0.01,budget),seed,algorithm=="Memetic")
    if mode=="adjusted":
        week=Problem(data,"weekly")
        weekly,status,_=weekly_reference if weekly_reference is not None else solve(week,seconds*0.3)
        if status in ("FEASIBLE","OPTIMAL","HEURISTIC_FEASIBLE"):
            for c in weekly:
                preferences[c.req].add((date.fromisoformat(c.day).weekday(),c.start,c.room,c.team))
    p=Problem(data,mode,pinned,preferences,reference)
    protected_ids={s["session_id"] for s in pinned}
    existing=[s for s in reference if s["session_id"] not in protected_ids and session_key(s) in p.lookup]
    if existing:
        occupancy=Occupancy(p)
        preserved=list(pinned)
        used=Counter(s["requirement_id"] for s in pinned)
        for s in pinned:
            c=p.lookup.get(session_key(s))
            if c:
                occupancy.add(c)
        for s in existing:
            c=p.lookup[session_key(s)]
            if used[c.req]<p.target[c.req] and occupancy.fits(c):
                preserved.append(s)
                occupancy.add(c)
                used[c.req]+=1
        preferred=Problem(data,mode,preserved,preferences,reference)
        choices,status,trace=solve(preferred,max(0.01,(seconds-(time.perf_counter()-start))*.55))
        if status in ("OPTIMAL","FEASIBLE","HEURISTIC_FEASIBLE"):
            p=preferred
        else:
            choices,status,trace=solve(p,max(0.01,seconds-(time.perf_counter()-start)))
    else:
        choices,status,trace=solve(p,max(0.01,seconds-(time.perf_counter()-start)))
    sessions=materialize(p,choices)
    changes=[]
    if reference:
        before={s["session_id"]:s for s in reference}
        for s in sessions:
            old=before.pop(s["session_id"],None)
            if not old or session_key(old)!=session_key(s):
                changes.append({"session":s["session_id"],"before":old,"after":s.copy()})
                s["recovery"]=True
        changes.extend({"session":sid,"before":old,"after":None} for sid,old in before.items())
    if mode=="adjusted":
        for s in sessions:
            r=p.reqs.get(s["requirement_id"])
            if r and preferences.get(s["requirement_id"]):
                pat=p.calendar.pattern(date.fromisoformat(s["day"]),r["section_id"])[1]
                s["recovery"]=s["recovery"] or (pat,s["start_min"],s["room_id"],tuple(s["faculty_ids"])) not in preferences[s["requirement_id"]]
    metrics=validate(p,sessions)
    metrics.update(changes=changes,weekly_preferences={k:[list(v[:3])+[list(v[3])] for v in sorted(values)] for k,values in preferences.items()},native_status=status,seed=seed,algorithm=algorithm,seconds=round(time.perf_counter()-start,4),
                   cpu_seconds=round(time.process_time()-cpu,4),convergence=trace)
    return sessions,metrics
