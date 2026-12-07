"""Deterministic reference implementation of the spec's matching rules (SPEC.md section 5).

Used to draft the answer key, check hard-constraint compliance in the harness, power --mock,
and pre-filter sites in code (runner --prefilter). It never replaces the LLM's judgment in a live run.

Exact formulas (the system prompt states the same ones):
  per-site target  = target_enrollment / sites_needed
  patient_access   = 100 * min(1, effective / (20 * target)), effective = annual_patients / (1 + 0.25 * competing)
  track_record     = mean over past trials in the therapeutic area of
                     70*min(1, enrolled/target) + 15*(1 - screen_failure_rate) + 15*(1 - dropout_rate);
                     50 if the site has none (neutral, never 0)
  startup_speed    = 0.6 * activation + 0.4 * contract (+10 if central IRB, max 100)
                     activation: mean weeks_to_activation over all past trials, 12 weeks or less = 100, 36 or more = 0
                     contract:   median_contract_weeks, 4 weeks or less = 100, 20 or more = 0
                     either one missing = 50
  investigator_fit = best matching investigator: 10 * min(trials_completed, 10) - 15 * max(0, active_trials - 4), min 0
"""
import copy
from collections import Counter

FACTORS = ["patient_access", "track_record", "startup_speed", "investigator_fit"]
DEFAULT_WEIGHTS = {"patient_access": 35, "track_record": 30, "startup_speed": 20, "investigator_fit": 15}
PATIENT_MULTIPLE = 5      # hard constraint: annual patients >= 5x the per-site target
FULL_ACCESS_MULTIPLE = 20  # patient_access reaches 100 at 20x the per-site target
HEAVY_LOAD = 6            # active trials at or above this are flagged as a workload risk
TIE_BAND = 3
MAX_SHORTLIST, MAX_STRETCH = 10, 3


def trial_problem(t):
    """The single question to ask if the trial is too vague, else None."""
    if not t.get("target_enrollment"):
        return "What is the target enrollment for this trial? Patient access cannot be judged without it."
    if not t.get("sites_needed"):
        return "How many sites does this trial need? The per-site enrollment target depends on it."
    if not t.get("indication"):
        return "What is the trial's indication (the disease or condition being studied)?"
    if not t.get("therapeutic_area"):
        return "Which therapeutic area does this trial belong to?"
    return None


def _lin(x, best, worst):
    """100 at or better than `best`, 0 at or worse than `worst`, linear between (lower is better)."""
    if x <= best:
        return 100.0
    if x >= worst:
        return 0.0
    return 100 * (worst - x) / (worst - best)


def per_site_target(t):
    return t["target_enrollment"] / t["sites_needed"]


def evaluate(t, s):
    sid = s["site_id"]
    fails, warnings, risks = [], [], []
    target = per_site_target(t)

    missing = [c for c in t["required_capabilities"] if c not in (s.get("capabilities") or [])]
    if missing:
        fails.append({"constraint": "capabilities", "n": len(missing),
                      "reason": "Missing required capabilit" + ("y: " if len(missing) == 1 else "ies: ") + ", ".join(missing)})
    if s["region"] not in t["regions"]:
        fails.append({"constraint": "region", "reason": f"Region {s['region']} is not in the trial's regions"})
    invs = [i for i in s.get("investigators") or [] if i["specialty"] == t["therapeutic_area"]]
    if not invs:
        fails.append({"constraint": "investigator", "reason": f"No investigator with specialty {t['therapeutic_area']}"})

    pv = s.get("patient_volume")
    if pv is None:
        warnings.append(f"{sid}: patient_volume field is missing; patient access could not be checked")
        annual = 0
    else:
        annual = next((p["annual_patients"] for p in pv if p["indication"] == t["indication"]), 0)
    if annual < PATIENT_MULTIPLE * target:
        fails.append({"constraint": "patient_volume",
                      "reason": f"Sees {annual} {t['indication']} patients a year; needs at least "
                                f"{round(PATIENT_MULTIPLE * target)} (5 times the per-site target of {target:g})"})
    if (s.get("regulatory") or {}).get("open_warning_letter"):
        fails.append({"constraint": "regulatory", "reason": "Open FDA warning letter"})

    # --- patient access
    competing = sum(1 for c in s.get("competing_trials") or [] if c["indication"] == t["indication"])
    effective = annual / (1 + 0.25 * competing)
    access = 100 * min(1, effective / (FULL_ACCESS_MULTIPLE * target))
    if competing:
        risks.append(f"{competing} competing trial{'s' if competing > 1 else ''} in {t['indication']}")

    # --- track record
    past = s.get("past_trials") or []
    rel = [p for p in past if p["therapeutic_area"] == t["therapeutic_area"]]
    if rel:
        track = sum(70 * min(1, p["enrolled"] / p["target"]) + 15 * (1 - p["screen_failure_rate"])
                    + 15 * (1 - p["dropout_rate"]) for p in rel) / len(rel)
    else:
        track = 50.0
        warnings.append(f"{sid}: no past trials in {t['therapeutic_area']}; track record scored neutral (50)")

    # --- start-up speed
    act = _lin(sum(p["weeks_to_activation"] for p in past) / len(past), 12, 36) if past else 50.0
    st = s.get("startup")
    if st is None:
        warnings.append(f"{sid}: startup field is missing; contract time and IRB use could not be checked")
        contract, irb = 50.0, False
    else:
        contract, irb = _lin(st["median_contract_weeks"], 4, 20), st["uses_central_irb"]
    speed = min(100, 0.6 * act + 0.4 * contract + (10 if irb else 0))

    # --- investigator fit
    inv_scores = [(max(0, 10 * min(i["trials_completed"], 10) - 15 * max(0, i["active_trials"] - 4)), i) for i in invs]
    inv_score, best_inv = max(inv_scores, key=lambda x: x[0]) if inv_scores else (0, None)
    if invs and all(i["active_trials"] >= HEAVY_LOAD for i in invs):
        risks.append(f"Investigator workload: {', '.join(i['investigator_id'] + ' has ' + str(i['active_trials']) + ' active trials' for i in invs)}")

    goal_field = t.get("enrollment_goal_field")
    goal_val = (s.get("population") or {}).get(goal_field) if goal_field else None
    meets_goal = goal_val is not None and goal_val >= (t.get("enrollment_goal_min") or 0)

    return {"site_id": sid, "site": s, "fails": fails, "warnings": warnings, "risks": risks,
            "factors": {"patient_access": access, "track_record": track, "startup_speed": speed,
                        "investigator_fit": inv_score},
            "annual": annual, "competing": competing, "best_inv": best_inv, "relevant_past": rel,
            "goal": (meets_goal, goal_val or 0), "emerging": not rel, "guaranteed": False}


def is_stretch(ev):
    if len(ev["fails"]) != 1:
        return False
    f = ev["fails"][0]
    return f["constraint"] != "capabilities" or f["n"] == 1


def _total(ev, w):
    return sum(ev["factors"][k] * w[k] for k in FACTORS) / (sum(w.values()) or 1)


def _order(evs, w):
    evs = sorted(evs, key=lambda e: (-_total(e, w), e["site_id"]))
    changed = True
    while changed:  # within 3 points: better on the enrollment goal, then faster start-up
        changed = False
        for i in range(len(evs) - 1):
            a, b = evs[i], evs[i + 1]
            if _total(a, w) - _total(b, w) <= TIE_BAND:
                ka = (a["goal"], round(a["factors"]["startup_speed"]))
                kb = (b["goal"], round(b["factors"]["startup_speed"]))
                if kb > ka:
                    evs[i], evs[i + 1] = b, a
                    changed = True
    return evs


def _apply_corrections(sites, corrections):
    """Supports reject and set_weights. Free-text corrections are for the LLM only."""
    weights, rejected = dict(DEFAULT_WEIGHTS), {}
    for c in corrections or []:
        if c["type"] == "set_weights":
            weights = {k: c["weights"].get(k, 0) for k in FACTORS}
        elif c["type"] == "reject":
            rejected[c["site_id"]] = c.get("reason", "Rejected by study manager")
    return copy.deepcopy(sites), weights, rejected


def _card(ev, rank, label, w, ordered, t):
    s, f = ev["site"], ev["factors"]
    total = _total(ev, w)
    close = any(o is not ev and abs(_total(o, w) - total) <= TIE_BAND for o in ordered)
    conf = "low" if ev["warnings"] else ("medium" if close or label == "stretch" else "high")
    evidence = [f"patient_volume: {t['indication']} {ev['annual']} per year"]
    evidence += [f"past_trials: {p['therapeutic_area']} Phase {p['phase']}, {p['enrolled']} enrolled of {p['target']}"
                 for p in ev["relevant_past"]]
    if ev["best_inv"]:
        i = ev["best_inv"]
        evidence.append(f"investigators: {i['investigator_id']} {i['trials_completed']} trials completed, {i['active_trials']} active")
    if s.get("startup"):
        evidence.append(f"startup: median_contract_weeks {s['startup']['median_contract_weeks']}")
    gaps = list(ev["risks"])
    if label == "stretch":
        gaps.insert(0, "Stretch: " + ev["fails"][0]["reason"])
    if ev["emerging"] and label == "qualified":
        gaps.append(f"Emerging site: no past trials in {t['therapeutic_area']}"
                    + ("; included as a potential match in place of a higher-scoring site" if ev["guaranteed"] else "")
                    + ". Confirm enrollment capacity during feasibility.")
    if close:
        gaps.append("Score is within 3 points of a neighbouring site")
    expl = (f"{s['site_name']} sees {ev['annual']} {t['indication']} patients a year against a per-site target of "
            f"{per_site_target(t):g}. Factor scores: patient access {round(f['patient_access'])}, track record "
            f"{round(f['track_record'])}, start-up speed {round(f['startup_speed'])}, investigator fit {round(f['investigator_fit'])}."
            + (" Close to a neighbouring score, so the order used the tie-break rules." if close else ""))
    return {"rank": rank, "site_id": ev["site_id"], "match_score": round(total),
            "factor_scores": {k: round(f[k]) for k in FACTORS}, "label": label, "explanation": expl,
            "evidence": evidence, "gaps_or_risks": gaps, "confidence": conf,
            "emerging_site": ev["emerging"]}


def rank(t, sites, corrections=None, _diff=True):
    """Full reference output in the SPEC.md section 6 shape."""
    out = {"trial_id": t["trial_id"], "status": "ok", "shortlist": [], "filtered_out": [], "data_warnings": [],
           "question": None, "top_eliminating_constraint": None, "changes_from_previous": []}
    q = trial_problem(t)
    if q:
        out.update(status="needs_info", question=q)
        return out
    original = sites
    sites, w, rejected = _apply_corrections(sites, corrections)
    evs = [evaluate(t, s) for s in sites if s["site_id"] not in rejected]
    all_qualified = _order([e for e in evs if not e["fails"]], w)
    qualified = all_qualified[:MAX_SHORTLIST]
    # Emerging-site guardrail: keep at least one qualified site with no past trials in the area on the list
    if qualified and not any(e["emerging"] for e in qualified):
        extra = next((e for e in all_qualified[MAX_SHORTLIST:] if e["emerging"]), None)
        if extra:
            extra["guaranteed"] = True
            qualified[-1] = extra
    shown = [(e, "qualified") for e in qualified]
    room = min(MAX_STRETCH, MAX_SHORTLIST - len(qualified))
    if room > 0:
        shown += [(e, "stretch") for e in _order([e for e in evs if is_stretch(e)], w)[:room]]
    if not qualified:
        out["status"] = "no_match"
        counts = Counter(f["constraint"] for e in evs for f in e["fails"])
        out["top_eliminating_constraint"] = counts.most_common(1)[0][0] if counts else None
    ordered = [e for e, _ in shown]
    out["shortlist"] = [_card(e, i + 1, lab, w, ordered, t) for i, (e, lab) in enumerate(shown)]
    ids = {e["site_id"] for e in ordered}
    out["filtered_out"] = [{"site_id": e["site_id"], "reason": "; ".join(f["reason"] for f in e["fails"])}
                           for e in evs if e["fails"] and e["site_id"] not in ids]
    out["filtered_out"] += [{"site_id": k, "reason": f"Rejected by study manager: {v}"} for k, v in rejected.items()]
    out["data_warnings"] = [m for e in evs if e["site_id"] in ids for m in e["warnings"]]
    if corrections and _diff:
        before = [c["site_id"] for c in rank(t, original, None, False)["shortlist"]]
        out["changes_from_previous"] = describe_changes(before, [c["site_id"] for c in out["shortlist"]])
    return out


def describe_changes(before, after):
    changes = [f"{s} removed from the shortlist (was rank {before.index(s) + 1})" for s in before if s not in after]
    for i, s in enumerate(after):
        if s not in before:
            changes.append(f"{s} added at rank {i + 1}")
        elif before.index(s) != i:
            changes.append(f"{s} moved from rank {before.index(s) + 1} to rank {i + 1}")
    return changes or ["No change in order"]


def prefilter(t, sites):
    """Code pre-filter for scale: keep sites that fail at most one hard constraint.
    Returns (kept_sites, filtered_out entries for the rest)."""
    if trial_problem(t):
        return sites, []
    kept, dropped = [], []
    for s in sites:
        ev = evaluate(t, s)
        if not ev["fails"] or is_stretch(ev):
            kept.append(s)
        else:
            dropped.append({"site_id": s["site_id"], "reason": "; ".join(f["reason"] for f in ev["fails"])})
    return kept, dropped
