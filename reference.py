"""Deterministic reference implementation of the spec's matching rules (section 5).

Used for three things, none of which replace the LLM:
  1. Drafting the answer key (the team should still confirm it by hand).
  2. Checking hard-constraint compliance of the LLM's output in the test harness.
  3. A --mock mode so the runner and harness can be exercised without an API key.

Scoring formulas here are an ASSUMPTION that makes the spec's loose wording concrete:
  skills       = 85% * mean(required proficiency / 4) + 15% * mean(nice-to-have proficiency / 4)
                 (100% required if the role lists no nice-to-haves)
  availability = mean over the role window of min(1, free hours / requested hours)
  past_work    = best single project: 50% same industry + 50% share of required skills used
                 (best project only, so a longer history is not rewarded for its length)
"""
from collections import Counter
from datetime import date, timedelta

LEVELS = ["Analyst", "Consultant", "Senior Consultant", "Manager"]
DEFAULT_WEIGHTS = {"skills": 40, "availability": 30, "past_work": 30}
TIE_BAND = 3
MISSING_ALLOCATION_SCORE = 50  # conservative reading when allocations are missing


def _d(s):
    return date.fromisoformat(s)


def role_problem(role):
    """Return the single question to ask the PM if the role is too vague, else None."""
    if not role.get("end_date"):
        return "What is the end date for this role? Availability cannot be checked without it."
    if not role.get("start_date"):
        return "What is the start date for this role?"
    if not role.get("hours_per_week"):
        return "How many hours per week does this role need?"
    if not role.get("required_skills"):
        return "Which skills are required for this role?"
    return None


def evaluate(role, emp):
    """Hard constraints, factor scores and warnings for one employee against one role."""
    eid = emp["employee_id"]
    fails, warnings, risks = [], [], []
    skills = {s["name"]: s["proficiency"] for s in emp.get("skills") or []}
    req, nice = role["required_skills"], role.get("nice_to_have_skills") or []

    # --- hard constraint: required skills at proficiency 2+
    short = []
    for s in req:
        if s not in skills:
            short.append(f"Missing required skill: {s}")
        elif skills[s] < 2:
            short.append(f"Required skill below proficiency 2: {s} ({skills[s]})")
    if short:
        fails.append({"constraint": "required_skills", "reason": "; ".join(short), "n_skills": len(short)})

    # --- hard constraint: seniority within one level
    if abs(LEVELS.index(emp["seniority"]) - LEVELS.index(role["seniority"])) > 1:
        fails.append({"constraint": "seniority",
                      "reason": f"Seniority {emp['seniority']} is more than one level from {role['seniority']}"})

    # --- availability
    need, cap = role["hours_per_week"], emp["weekly_capacity_hours"]
    allocs = emp.get("allocations")
    if allocs is None:
        warnings.append(f"{eid}: allocations field is missing; availability could not be verified")
        avail = MISSING_ALLOCATION_SCORE
    else:
        ratios, peak = [], 0
        d, end = _d(role["start_date"]), _d(role["end_date"])
        while d <= end:
            used = sum(a["hours_per_week"] for a in allocs if _d(a["start_date"]) <= d <= _d(a["end_date"]))
            peak = max(peak, used)
            ratios.append(max(0, cap - used) / need)
            d += timedelta(days=1)
        avail = 100 * sum(min(1, r) for r in ratios) / len(ratios)
        if peak > cap:
            fails.append({"constraint": "availability",
                          "reason": f"Allocated over capacity ({peak}h against {cap}h per week); workload risk"})
        elif min(ratios) < 0.5:
            fails.append({"constraint": "availability",
                          "reason": f"Less than 50% of the requested {need}h per week is free for part of the role"})
        elif min(ratios) < 1:
            risks.append(f"Only {round(min(ratios) * need)} of {need} requested hours free for part of the role")

    # --- skills score
    s_req = sum(skills.get(s, 0) for s in req) / (4 * len(req))
    if nice:
        s_nice = sum(skills.get(s, 0) for s in nice) / (4 * len(nice))
        skill_score = 100 * (0.85 * s_req + 0.15 * s_nice)
    else:
        skill_score = 100 * s_req
    for s in req:
        if skills.get(s) == 2:
            risks.append(f"{s} at proficiency 2")

    # --- past work score (best single project)
    best, best_name = 0, None
    for p in emp.get("past_projects") or []:
        used = p.get("skills_used")
        if used is None:
            warnings.append(f"{eid}: past project '{p['project_name']}' has no skills_used")
            used = []
        rel = 0.5 * (p.get("industry") == role["client_industry"]) + 0.5 * len(set(used) & set(req)) / len(req)
        if rel > best:
            best, best_name = rel, p["project_name"]

    interests = set(emp.get("development_interests") or [])
    return {
        "employee_id": eid, "emp": emp, "fails": fails, "warnings": warnings, "risks": risks,
        "factors": {"skills": skill_score, "availability": avail, "past_work": 100 * best},
        "best_project": best_name,
        "interest_match": bool(interests & (set(req) | set(nice) | {role["client_industry"]})),
    }


def is_stretch(ev):
    """Fails exactly one hard constraint; for skills, misses exactly one required skill."""
    if len(ev["fails"]) != 1:
        return False
    f = ev["fails"][0]
    return f["constraint"] != "required_skills" or f["n_skills"] == 1


def _total(ev, w):
    tw = sum(w.values())
    return sum(ev["factors"][k] * w[k] for k in w) / tw


def _order(evs, w):
    evs = sorted(evs, key=lambda e: (-_total(e, w), e["employee_id"]))
    changed = True
    while changed:  # tie-break: within 3 points prefer availability, then interest match
        changed = False
        for i in range(len(evs) - 1):
            a, b = evs[i], evs[i + 1]
            if _total(a, w) - _total(b, w) <= TIE_BAND:
                ka = (round(a["factors"]["availability"]), a["interest_match"])
                kb = (round(b["factors"]["availability"]), b["interest_match"])
                if kb > ka:
                    evs[i], evs[i + 1] = b, a
                    changed = True
    return evs


def _apply_corrections(employees, corrections):
    """Supports reject, set_weights and correct_skill. Other types are LLM-only."""
    import copy
    employees = copy.deepcopy(employees)
    weights, rejected = dict(DEFAULT_WEIGHTS), {}
    for c in corrections or []:
        if c["type"] == "set_weights":
            weights = dict(c["weights"])
        elif c["type"] == "reject":
            rejected[c["employee_id"]] = c.get("reason", "Rejected by PM")
        elif c["type"] == "correct_skill":
            emp = next(e for e in employees if e["employee_id"] == c["employee_id"])
            emp["skills"] = [s for s in emp.get("skills") or [] if s["name"] != c["skill"]]
            emp["skills"].append({"name": c["skill"], "proficiency": c["proficiency"]})
    return employees, weights, rejected


def _card(ev, rank, label, w, ordered):
    emp, f = ev["emp"], ev["factors"]
    skills = {s["name"]: s["proficiency"] for s in emp.get("skills") or []}
    total = _total(ev, w)
    close = any(o is not ev and abs(_total(o, w) - total) <= TIE_BAND for o in ordered)
    conf = "low" if ev["warnings"] else ("medium" if close or label == "stretch" else "high")
    evidence = [f"skills: {s} {p}" for s, p in skills.items()]
    for a in emp.get("allocations") or []:
        evidence.append(f"allocations: {a['project_name']} {a['hours_per_week']}h until {a['end_date']}")
    if ev["best_project"]:
        evidence.append(f"past_projects: {ev['best_project']}")
    gaps = list(ev["risks"])
    if label == "stretch":
        gaps.insert(0, "Stretch: " + ev["fails"][0]["reason"])
    if close:
        gaps.append("Score is within 3 points of a neighbouring candidate")
    expl = (f"Skills fit {round(f['skills'])}, availability {round(f['availability'])}, "
            f"past work {round(f['past_work'])}. "
            + (f"Most relevant prior project: {ev['best_project']}. " if ev["best_project"] else "")
            + ("Close to a neighbouring score, so the order used the tie-break rules." if close else "")).strip()
    return {
        "rank": rank, "employee_id": ev["employee_id"], "match_score": round(total),
        "factor_scores": {k: round(v) for k, v in f.items()},
        "label": label, "explanation": expl, "evidence": evidence,
        "gaps_or_risks": gaps, "confidence": conf,
    }


def rank(role, employees, corrections=None, _diff=True):
    """Full reference output in the spec's section 6 shape."""
    out = {"role_id": role["role_id"], "status": "ok", "shortlist": [], "filtered_out": [],
           "data_warnings": [], "question": None, "top_eliminating_constraint": None,
           "changes_from_previous": []}
    q = role_problem(role)
    if q:
        out.update(status="needs_info", question=q)
        return out

    original = employees
    employees, w, rejected = _apply_corrections(employees, corrections)
    evs = [evaluate(role, e) for e in employees if e["employee_id"] not in rejected]
    qualified = _order([e for e in evs if not e["fails"]], w)[:5]
    stretch = _order([e for e in evs if is_stretch(e)], w)

    shown = [(e, "qualified") for e in qualified]
    if len(qualified) < 3:
        shown += [(e, "stretch") for e in stretch[:2]]
    if not qualified:
        out["status"] = "no_match"
        counts = Counter(f["constraint"] for e in evs for f in e["fails"])
        out["top_eliminating_constraint"] = counts.most_common(1)[0][0] if counts else None

    ordered = [e for e, _ in shown]
    out["shortlist"] = [_card(e, i + 1, label, w, ordered) for i, (e, label) in enumerate(shown)]
    shown_ids = {e["employee_id"] for e in ordered}
    out["filtered_out"] = [{"employee_id": e["employee_id"], "reason": "; ".join(f["reason"] for f in e["fails"])}
                           for e in evs if e["fails"] and e["employee_id"] not in shown_ids]
    out["filtered_out"] += [{"employee_id": k, "reason": f"Rejected by PM: {v}"} for k, v in rejected.items()]
    out["data_warnings"] = [wm for e in evs for wm in e["warnings"]
                            if e["employee_id"] in shown_ids or not e["fails"]]

    if corrections and _diff:
        before = [c["employee_id"] for c in rank(role, original, None, False)["shortlist"]]
        after = [c["employee_id"] for c in out["shortlist"]]
        out["changes_from_previous"] = describe_changes(before, after)
    return out


def describe_changes(before, after):
    changes = []
    for eid in before:
        if eid not in after:
            changes.append(f"{eid} removed from the shortlist (was rank {before.index(eid) + 1})")
    for i, eid in enumerate(after):
        if eid not in before:
            changes.append(f"{eid} added at rank {i + 1}")
        elif before.index(eid) != i:
            changes.append(f"{eid} moved from rank {before.index(eid) + 1} to rank {i + 1}")
    return changes or ["No change in order"]
