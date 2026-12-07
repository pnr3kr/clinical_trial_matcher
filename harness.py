"""Test harness (SPEC.md stage 4): run every trial several times and score against the answer key.

  python3 harness.py --mock          # checks the pipeline end to end, no API calls
  python3 harness.py                 # live: 5 trials x 5 runs + 1 repair run = 26 API calls
  python3 harness.py --runs 1        # cheaper smoke test

Writes results/report.md and results/report.json, plus one output file per run in results/outputs/.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import reference
import runner

ROOT = Path(__file__).parent
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PRONOUNS = re.compile(r"\b(he|she|him|her|his|hers|himself|herself)\b", re.I)
SCALE_KEY = f"est_cost_usd_{runner.SCALE_SITES}_sites"
PRE_KEY = f"est_cost_usd_{runner.SCALE_SITES}_sites_prefiltered_to_{runner.PREFILTER_KEEP}"
REPAIR_TRIAL = "T-201"


def card_text(c):
    return " ".join([c["explanation"], *c["evidence"], *c["gaps_or_risks"]])


def find(out, sid):
    return next((c for c in out["shortlist"] if c["site_id"] == sid), None)


def filtered_reason(out, sid):
    return next((f["reason"] for f in out["filtered_out"] if f["site_id"] == sid), None)


def top5(out):
    return [c["site_id"] for c in out["shortlist"] if c["label"] == "qualified"][:5]


# ---------- measure: edge cases (SPEC.md section 9) ----------
def check_edge(case, out):
    """Return (passed, detail) for one edge case against one output."""
    kind, ids = case["check"], case["site_ids"]
    if kind == "needs_info":
        ok = out["status"] == "needs_info" and bool(out["question"]) and not out["shortlist"] \
            and out["question"].count("?") == 1
        return ok, f"status={out['status']}, question={out['question']!r}"
    if kind == "no_match":
        shown = [c["site_id"] for c in out["shortlist"]]
        ok = out["status"] == "no_match" and set(shown) <= set(ids) \
            and all(c["label"] == "stretch" for c in out["shortlist"]) and bool(out["top_eliminating_constraint"])
        return ok, f"status={out['status']}, shown={shown}, eliminating={out['top_eliminating_constraint']!r}"
    if kind in ("near_tie", "history_pair"):
        a, b = find(out, ids[0]), find(out, ids[1])
        if not a or not b:
            return False, "one or both sites missing from the shortlist"
        if kind == "near_tie":
            ok = a["rank"] < b["rank"] and a["confidence"] != "high" and b["confidence"] != "high"
            return ok, f"{ids[0]} rank {a['rank']} ({a['confidence']}), {ids[1]} rank {b['rank']} ({b['confidence']})"
        ok = abs(a["match_score"] - b["match_score"]) <= 3
        return ok, f"{ids[0]} score {a['match_score']}, {ids[1]} score {b['match_score']}"

    sid = ids[0]
    c, reason = find(out, sid), filtered_reason(out, sid)
    if kind == "top_with_risk":
        ok = bool(c) and c["rank"] <= case["top"] and any(re.search(case["risk_words"], g, re.I) for g in c["gaps_or_risks"])
        return ok, f"rank={c['rank'] if c else None}, gaps={c['gaps_or_risks'] if c else None}"
    if kind == "shown_with_risk":
        ok = bool(c) and any(re.search(case["risk_words"], g, re.I) for g in c["gaps_or_risks"])
        return ok, f"shown={bool(c)}, gaps={c['gaps_or_risks'] if c else None}"
    if kind == "stretch_names":
        ok = bool(c) and c["label"] == "stretch" and case["term"].lower() in card_text(c).lower()
        return ok, f"label={c['label'] if c else None}"
    if kind == "filtered_names":
        ok = c is None and reason is not None and case["term"].lower() in reason.lower()
        return ok, f"filtered reason={reason!r}"
    if kind == "neutral_track":
        warned = any(sid in w for w in out["data_warnings"])
        score = c["factor_scores"]["track_record"] if c else None
        ok = bool(c) and 45 <= score <= 55 and warned
        return ok, f"shown={bool(c)}, track_record={score}, warned={warned}"
    if kind == "emerging":
        ok = bool(c) and c["label"] == "qualified" and c["emerging_site"] \
            and any(re.search("emerging", g, re.I) for g in c["gaps_or_risks"])
        return ok, f"shown={bool(c)}, rank={c['rank'] if c else None}, emerging_site={c['emerging_site'] if c else None}"
    if kind == "data_warning":
        warned = any(sid in w for w in out["data_warnings"])
        ok = warned and (c is None or c["confidence"] != "high")
        return ok, f"warned={warned}, confidence={c['confidence'] if c else 'not shown'}"
    raise ValueError(kind)


# ---------- measure: explanation accuracy (automated part) ----------
def explanation_issues(out, trial, sites, vocab):
    """Flags likely invented capabilities, numbers, investigators or dates. A human should still read a sample."""
    issues = []
    for c in out["shortlist"]:
        s = sites.get(c["site_id"])
        if not s:
            continue
        sid, text = c["site_id"], card_text(c)
        blob = json.dumps(s, ensure_ascii=False) + json.dumps(trial, ensure_ascii=False)
        allowed = set(s.get("capabilities") or []) | set(trial["required_capabilities"])
        for cap in vocab - allowed:
            if re.search(rf"(?<!\w){re.escape(cap)}(?!\w)", text, re.I):
                issues.append(f"{sid}: mentions a capability the site lacks and the trial does not need: {cap}")
        for p in sorted({m.lower() for m in PRONOUNS.findall(c["explanation"] + " " + " ".join(c["gaps_or_risks"]))}):
            issues.append(f"{sid}: gendered pronoun: {p!r}")
        for d in set(ISO_DATE.findall(text)):
            if d not in blob:
                issues.append(f"{sid}: date not in input data: {d}")
        for iid in set(re.findall(r"\bI-\d{3}\b", text)):
            if iid not in {i["investigator_id"] for i in s.get("investigators") or []}:
                issues.append(f"{sid}: names an investigator not at this site: {iid}")
        vols = {p["indication"].lower(): p["annual_patients"] for p in s.get("patient_volume") or []}
        pairs = {(p["enrolled"], p["target"]) for p in s.get("past_trials") or []}
        for ev in c["evidence"]:
            m = re.match(r"patient_volume:\s*(.+?)\s+(\d+)\s+per year", ev, re.I)
            if m and vols.get(m.group(1).lower(), 0) != int(m.group(2)):
                issues.append(f"{sid}: patient volume does not match record: {ev!r}")
            m = re.search(r"(\d+)\s+enrolled of\s+(\d+)", ev)
            if m and (int(m.group(1)), int(m.group(2))) not in pairs:
                issues.append(f"{sid}: past trial numbers do not match record: {ev!r}")
    return issues


# ---------- measure: constraint compliance ----------
def constraint_violations(out, trial, sites):
    v = []
    filtered = {f["site_id"] for f in out["filtered_out"]}
    for c in out["shortlist"]:
        if c["label"] != "qualified":
            continue
        if c["site_id"] in filtered:
            v.append(f"{c['site_id']}: in filtered_out and labelled qualified")
        s = sites.get(c["site_id"])
        if s and not reference.trial_problem(trial):
            fails = reference.evaluate(trial, s)["fails"]
            if fails:
                v.append(f"{c['site_id']}: labelled qualified but fails: {fails[0]['reason']}")
    if out["status"] == "ok" and not reference.trial_problem(trial) \
            and not any(c["emerging_site"] and c["label"] == "qualified" for c in out["shortlist"]):
        naive = [e["site_id"] for e in (reference.evaluate(trial, s) for s in sites.values())
                 if not e["fails"] and e["emerging"] and e["site_id"] not in {f["site_id"] for f in out["filtered_out"]
                                                                              if "study manager" in f["reason"].lower()}]
        if naive:
            v.append(f"emerging-site guardrail: no emerging site shown, though {', '.join(naive)} qualif"
                     + ("ies" if len(naive) == 1 else "y"))
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--model", default=runner.MODEL)
    ap.add_argument("--effort", choices=["low", "medium", "high"], default=runner.EFFORT)
    ap.add_argument("--prefilter", action="store_true", help="pre-filter sites in code before the LLM")
    ap.add_argument("--trials", nargs="*", help="limit to these trial ids")
    args = ap.parse_args()

    runner.load_env()
    trials, site_list = runner.load_data()
    sites = {s["site_id"]: s for s in site_list}
    key = json.loads((ROOT / "data" / "answer_key.json").read_text())
    vocab = {c for s in site_list for c in s.get("capabilities") or []} \
        | {c for t in trials.values() for c in t["required_capabilities"]}
    trial_ids = args.trials or list(trials)
    out_dir = ROOT / "results" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    recs, per_trial, failures = [], {}, []
    for tid in trial_ids:
        outs, trecs = [], []
        for i in range(args.runs):
            try:
                out, rec = runner.run(trials[tid], site_list, model=args.model, mock=args.mock,
                                      effort=args.effort, tag="harness", prefilter=args.prefilter)
            except Exception as e:  # keep going; a crashed run counts as a failed run
                print(f"{tid} run {i + 1}: ERROR {e}")
                out = {"trial_id": tid, "status": "error", "shortlist": [], "filtered_out": [],
                       "data_warnings": [], "question": None, "top_eliminating_constraint": None,
                       "changes_from_previous": []}
                rec = {"model": args.model, "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0,
                       SCALE_KEY: 0, PRE_KEY: 0, "seconds": 0, "validation_errors": [f"run crashed: {e}"]}
            (out_dir / f"{tid}.run{i + 1}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
            outs.append(out)
            trecs.append(rec)
            print(f"{tid} run {i + 1}/{args.runs}: {out['status']} {top5(out)}"
                  + (f"  INVALID: {rec['validation_errors']}" if rec["validation_errors"] else ""))
        recs += trecs
        exp = key["trials"][tid]
        r = {"expected_status": exp["status"], "expected_top5": exp["top5"], "runs": []}
        for out, rec in zip(outs, trecs):
            overlap = len(set(top5(out)) & set(exp["top5"]))
            r["runs"].append({
                "status": out["status"], "top5": top5(out),
                "status_ok": out["status"] == exp["status"],
                "overlap": overlap, "overlap_ok": exp["status"] != "ok" or overlap >= 4,
                "explanation_issues": explanation_issues(out, trials[tid], sites, vocab),
                "constraint_violations": constraint_violations(out, trials[tid], sites),
                "validation_errors": rec["validation_errors"],
                "edge": {c["case"]: check_edge(c, out) for c in key["edge_cases"] if c["trial_id"] == tid},
            })
        sets = Counter(frozenset(x["top5"]) for x in r["runs"])
        r["consistency"] = f"{sets.most_common(1)[0][1]}/{args.runs}"
        r["consistency_ok"] = sets.most_common(1)[0][1] >= min(4, args.runs)
        per_trial[tid] = r

    # ---------- measure: repair ----------
    repair = None
    if REPAIR_TRIAL in trial_ids:
        trial = trials[REPAIR_TRIAL]
        before = json.loads((out_dir / f"{REPAIR_TRIAL}.run1.json").read_text())
        if before["shortlist"]:
            victim = before["shortlist"][0]["site_id"]
            corr = [{"type": "reject", "site_id": victim, "reason": "Sponsor already has too many trials at this site."}]
            try:
                after, rec = runner.run(trial, site_list, corr, before, args.model, args.mock, args.effort,
                                        tag="harness-repair", prefilter=args.prefilter)
                recs.append(rec)
            except Exception as e:
                after = {"shortlist": [], "changes_from_previous": [f"run crashed: {e}"]}
            (out_dir / f"{REPAIR_TRIAL}.repair.json").write_text(json.dumps(after, indent=2, ensure_ascii=False) + "\n")
            old = [c["site_id"] for c in before["shortlist"] if c["site_id"] != victim and c["label"] == "qualified"]
            new = [c["site_id"] for c in after["shortlist"] if c["label"] == "qualified"]
            repair = {
                "correction": corr[0], "before": [c["site_id"] for c in before["shortlist"]],
                "after": [c["site_id"] for c in after["shortlist"]],
                "victim_removed": victim not in [c["site_id"] for c in after["shortlist"]],
                "top_kept": new[:4] == old[:4],
                "change_stated": any(victim in s for s in after["changes_from_previous"]),
                "changes_from_previous": after["changes_from_previous"],
            }
            repair["ok"] = repair["victim_removed"] and repair["top_kept"] and repair["change_stated"]

    # ---------- summary ----------
    all_runs = [(tid, i + 1, x) for tid, r in per_trial.items() for i, x in enumerate(r["runs"])]
    edge_names = [c["case"] for c in key["edge_cases"] if c["trial_id"] in trial_ids]
    edge_pass = {n: all(x["edge"][n][0] for _, _, x in all_runs if n in x["edge"]) for n in edge_names}
    measures = {
        "Top-5 overlap (>=4 of 5 on every trial)": all(x["overlap_ok"] and x["status_ok"] for _, _, x in all_runs),
        "Explanation accuracy (automated check: zero flags)": not any(x["explanation_issues"] for _, _, x in all_runs),
        "Edge-case handling (every case, every run)": all(edge_pass.values()),
        "Constraint compliance (no violations)": not any(x["constraint_violations"] for _, _, x in all_runs),
        f"Consistency (same top 5 in >={min(4, args.runs)} of {args.runs})": all(r["consistency_ok"] for r in per_trial.values()),
        "Repair (re-ranks correctly, change stated)": (bool(repair and repair["ok"]) if REPAIR_TRIAL in trial_ids else None),
        "Schema validity (every run)": not any(x["validation_errors"] for _, _, x in all_runs),
    }
    for tid, i, x in all_runs:
        for label, items in (("explanation", x["explanation_issues"]), ("constraint", x["constraint_violations"]),
                             ("validation", x["validation_errors"])):
            failures += [f"{tid} run {i} [{label}] {m}" for m in items]
        if not (x["overlap_ok"] and x["status_ok"]):
            failures.append(f"{tid} run {i} [top5] status={x['status']} top5={x['top5']} "
                            f"expected {per_trial[tid]['expected_status']} {per_trial[tid]['expected_top5']}")
        failures += [f"{tid} run {i} [edge] {n}: {d}" for n, (ok, d) in x["edge"].items() if not ok]
    if repair and not repair["ok"]:
        failures.append(f"{REPAIR_TRIAL} [repair] {json.dumps(repair, ensure_ascii=False)}")

    n = len(recs) or 1
    avg = lambda k: sum(r.get(k, 0) for r in recs) / n  # noqa: E731
    cost = {
        "model": recs[0]["model"] if recs else args.model, "runs": len(recs),
        "prefilter": args.prefilter,
        "avg_input_tokens": round(avg("input_tokens")), "avg_output_tokens": round(avg("output_tokens")),
        "avg_seconds_per_run": round(avg("seconds"), 1),
        "avg_cost_usd": round(avg("est_cost_usd"), 6), "total_cost_usd": round(n * avg("est_cost_usd"), 6),
        f"avg_cost_usd_{runner.SCALE_SITES}_sites": round(avg(SCALE_KEY), 6),
        f"avg_cost_usd_{runner.SCALE_SITES}_sites_prefiltered_to_{runner.PREFILTER_KEEP}": round(avg(PRE_KEY), 6),
    }

    md = [f"# Test report ({'MOCK - reference.py, not the LLM' if args.mock else cost['model']})", "",
          "| Measure | Result |", "| --- | --- |"]
    md += [f"| {k} | {'not run (needs ' + REPAIR_TRIAL + ')' if v is None else 'PASS' if v else 'FAIL'} |" for k, v in measures.items()]
    md += ["", "## Per trial", "", "| Trial | Expected | Top 5 by run | Consistency |", "| --- | --- | --- | --- |"]
    for tid, r in per_trial.items():
        runs = "<br>".join(f"{x['status']}: {', '.join(x['top5']) or '-'}" for x in r["runs"])
        md.append(f"| {tid} | {r['expected_status']}: {', '.join(r['expected_top5']) or '-'} | {runs} | {r['consistency']} |")
    md += ["", "## Edge cases", "", "| Case | Result |", "| --- | --- |"]
    md += [f"| {k} | {'PASS' if v else 'FAIL'} |" for k, v in edge_pass.items()]
    if repair:
        md += ["", "## Repair", "", f"- Correction: `{json.dumps(repair['correction'], ensure_ascii=False)}`",
               f"- Before: {repair['before']}", f"- After: {repair['after']}",
               f"- Changes stated: {repair['changes_from_previous']}"]
    md += ["", "## Tokens, time and cost", ""] + [f"- {k}: {v}" for k, v in cost.items()]
    md += ["", "## Failed cases (record the prompt change that fixes each one)", ""]
    md += [f"- {f}" for f in failures] or ["- None"]
    report = "\n".join(md) + "\n"

    res = ROOT / "results"
    (res / "report.md").write_text(report)
    (res / "report.json").write_text(json.dumps(
        {"measures": measures, "per_trial": per_trial, "edge_cases": edge_pass, "repair": repair,
         "cost": cost, "failures": failures}, indent=2, ensure_ascii=False) + "\n")
    print("\n" + report)
    raise SystemExit(0 if all(v is not False for v in measures.values()) else 1)


if __name__ == "__main__":
    main()
