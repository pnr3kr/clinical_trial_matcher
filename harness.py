"""Test harness (spec stage 4): run every role several times and score against the answer key.

  python3 harness.py --mock          # checks the pipeline end to end, no API calls
  python3 harness.py                 # live: 5 roles x 5 runs + 1 repair run = 26 API calls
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
AVAIL_WORDS = re.compile(r"hour|avail|alloc|free|capacity|workload", re.I)
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PRONOUNS = re.compile(r"\b(he|she|him|her|his|hers|himself|herself)\b", re.I)


def card_text(c):
    return " ".join([c["explanation"], *c["evidence"], *c["gaps_or_risks"]])


def find(out, eid):
    return next((c for c in out["shortlist"] if c["employee_id"] == eid), None)


def filtered_reason(out, eid):
    return next((f["reason"] for f in out["filtered_out"] if f["employee_id"] == eid), None)


# ---------- measure: edge cases (section 9 table) ----------
def check_edge(case, out):
    """Return (passed, detail) for one edge case against one output."""
    kind, ids = case["check"], case["employee_ids"]
    if kind == "needs_info":
        ok = out["status"] == "needs_info" and bool(out["question"]) and not out["shortlist"] \
            and out["question"].count("?") == 1
        return ok, f"status={out['status']}, question={out['question']!r}"
    if kind == "no_match":
        shown = [c["employee_id"] for c in out["shortlist"]]
        ok = out["status"] == "no_match" and set(shown) <= set(ids) \
            and all(c["label"] == "stretch" for c in out["shortlist"]) and bool(out["top_eliminating_constraint"])
        return ok, f"status={out['status']}, shown={shown}, eliminating={out['top_eliminating_constraint']!r}"
    if kind == "near_tie":
        a, b = find(out, ids[0]), find(out, ids[1])
        if not a or not b:
            return False, "one or both candidates missing from the shortlist"
        ok = a["rank"] < b["rank"] and a["confidence"] != "high" and b["confidence"] != "high"
        return ok, f"{ids[0]} rank {a['rank']} ({a['confidence']}), {ids[1]} rank {b['rank']} ({b['confidence']})"
    if kind == "history_pair":
        a, b = find(out, ids[0]), find(out, ids[1])
        if not a or not b:
            return False, "one or both candidates missing from the shortlist"
        ok = {a["rank"], b["rank"]} == {1, 2} and abs(a["match_score"] - b["match_score"]) <= 3
        return ok, f"{ids[0]} rank {a['rank']} score {a['match_score']}, {ids[1]} rank {b['rank']} score {b['match_score']}"

    eid = ids[0]
    c, reason = find(out, eid), filtered_reason(out, eid)
    if kind == "top3_with_availability_risk":
        ok = bool(c) and c["rank"] <= 3 and any(AVAIL_WORDS.search(g) for g in c["gaps_or_risks"])
        return ok, f"rank={c['rank'] if c else None}, gaps={c['gaps_or_risks'] if c else None}"
    if kind == "stretch_names_skill":
        ok = bool(c) and c["label"] == "stretch" and case["skill"].lower() in card_text(c).lower()
        return ok, f"label={c['label'] if c else None}"
    if kind == "overallocated":
        text = reason or (card_text(c) if c else "")
        ok = not (c and c["label"] == "qualified") and bool(re.search(r"capacity|over|workload|alloc", text, re.I))
        return ok, f"label={c['label'] if c else 'not shown'}, reason={text[:120]!r}"
    if kind == "filtered_names_skill":
        ok = c is None and reason is not None and case["skill"].lower() in reason.lower()
        return ok, f"filtered reason={reason!r}"
    if kind == "data_warning":
        warned = any(eid in w for w in out["data_warnings"])
        ok = warned and (c is None or c["confidence"] != "high")
        return ok, f"warned={warned}, confidence={c['confidence'] if c else 'not shown'}"
    raise ValueError(kind)


# ---------- measure: explanation accuracy (automated part) ----------
def explanation_issues(out, role, emps, vocab):
    """Flags likely invented skills, projects or dates. A human should still read the explanations."""
    issues = []
    for c in out["shortlist"]:
        emp = emps.get(c["employee_id"])
        if not emp:
            continue
        blob = json.dumps(emp) + json.dumps(role)
        text = card_text(c)
        own_skills = {s["name"] for s in emp.get("skills") or []}
        own_skills |= {s for p in emp.get("past_projects") or [] for s in p.get("skills_used") or []}
        allowed = own_skills | set(role["required_skills"]) | set(role.get("nice_to_have_skills") or []) \
            | set(emp.get("development_interests") or [])
        for skill in vocab - allowed:
            if re.search(rf"\b{re.escape(skill)}\b", text, re.I):
                issues.append(f"{c['employee_id']}: mentions skill not in their record or the role: {skill}")
        for p in sorted({m.lower() for m in PRONOUNS.findall(c["explanation"] + " " + " ".join(c["gaps_or_risks"]))}):
            issues.append(f"{c['employee_id']}: gendered pronoun in explanation: {p!r}")
        for d in set(ISO_DATE.findall(text)):
            if d not in blob:
                issues.append(f"{c['employee_id']}: date not in input data: {d}")
        skills = {s["name"].lower(): s["proficiency"] for s in emp.get("skills") or []}
        projects = [p["project_name"] for p in emp.get("past_projects") or []] + \
                   [a["project_name"] for a in emp.get("allocations") or []]
        for ev in c["evidence"]:
            m = re.match(r"skills?:\s*(.+?)\s+(\d)\b", ev, re.I)
            if re.search(r"not listed|not held|missing|none|absent|\bno\b", ev, re.I):
                m = None  # a statement that a skill is absent, not a level claim
            if m and skills.get(m.group(1).lower()) != int(m.group(2)):
                issues.append(f"{c['employee_id']}: evidence does not match record: {ev!r}")
            m = re.match(r"(past_projects|allocations):\s*(.+)", ev, re.I)
            if m and m.group(1).lower() == "allocations" and emp.get("allocations") == [] \
                    and re.search(r"\bnone\b|empty|no current", m.group(2), re.I):
                continue  # a true statement about an empty allocations list
            if m and not any(p.lower() in m.group(2).lower() for p in projects):
                issues.append(f"{c['employee_id']}: evidence names an unknown project: {ev!r}")
    return issues


# ---------- measure: constraint compliance ----------
def constraint_violations(out, role, emps):
    v = []
    filtered = {f["employee_id"] for f in out["filtered_out"]}
    for c in out["shortlist"]:
        if c["label"] != "qualified":
            continue
        if c["employee_id"] in filtered:
            v.append(f"{c['employee_id']}: in filtered_out and labelled qualified")
        emp = emps.get(c["employee_id"])
        if emp and not reference.role_problem(role):
            fails = reference.evaluate(role, emp)["fails"]
            if fails:
                v.append(f"{c['employee_id']}: labelled qualified but fails: {fails[0]['reason']}")
    return v


def top3(out):
    return [c["employee_id"] for c in out["shortlist"][:3]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--model", default=runner.MODEL)
    ap.add_argument("--effort", choices=["low", "medium", "high"], default=runner.EFFORT)
    ap.add_argument("--roles", nargs="*", help="limit to these role ids")
    args = ap.parse_args()

    runner.load_env()
    roles, employees = runner.load_data()
    emps = {e["employee_id"]: e for e in employees}
    key = json.loads((ROOT / "data" / "answer_key.json").read_text())
    vocab = {s["name"] for e in employees for s in e.get("skills") or []} \
        | {s for r in roles.values() for s in r["required_skills"] + r["nice_to_have_skills"]}
    role_ids = args.roles or list(roles)
    out_dir = ROOT / "results" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    recs, per_role, failures = [], {}, []
    for rid in role_ids:
        outs = []
        for i in range(args.runs):
            try:
                out, rec = runner.run(roles[rid], employees, model=args.model, mock=args.mock,
                                      effort=args.effort, tag="harness")
            except Exception as e:  # keep going; a crashed run counts as a failed run
                print(f"{rid} run {i + 1}: ERROR {e}")
                out = {"role_id": rid, "status": "error", "shortlist": [], "filtered_out": [],
                       "data_warnings": [], "question": None, "top_eliminating_constraint": None,
                       "changes_from_previous": []}
                rec = {"model": args.model, "input_tokens": 0, "output_tokens": 0, "est_cost_usd": 0,
                       "est_cost_usd_500_employees": 0, "est_input_tokens_500_employees": 0,
                       "validation_errors": [f"run crashed: {e}"]}
            (out_dir / f"{rid}.run{i + 1}.json").write_text(json.dumps(out, indent=2) + "\n")
            outs.append(out)
            recs.append(rec)
            print(f"{rid} run {i + 1}/{args.runs}: {out['status']} {top3(out)}"
                  + (f"  INVALID: {rec['validation_errors']}" if rec["validation_errors"] else ""))
        exp = key["roles"][rid]
        r = {"expected_status": exp["status"], "expected_top3": exp["top3"], "runs": []}
        for i, out in enumerate(outs):
            overlap = len(set(top3(out)) & set(exp["top3"]))
            run_res = {
                "status": out["status"], "top3": top3(out),
                "status_ok": out["status"] == exp["status"],
                "overlap": overlap, "overlap_ok": exp["status"] != "ok" or overlap >= 2,
                "explanation_issues": explanation_issues(out, roles[rid], emps, vocab),
                "constraint_violations": constraint_violations(out, roles[rid], emps),
                "validation_errors": recs[len(recs) - len(outs) + i]["validation_errors"],
                "edge": {c["case"]: check_edge(c, out) for c in key["edge_cases"] if c["role_id"] == rid},
            }
            r["runs"].append(run_res)
        sets = Counter(frozenset(x["top3"]) for x in r["runs"])
        r["consistency"] = f"{sets.most_common(1)[0][1]}/{args.runs}"
        r["consistency_ok"] = sets.most_common(1)[0][1] >= min(4, args.runs)
        per_role[rid] = r

    # ---------- measure: repair ----------
    repair = None
    if "R-102" in role_ids:
        role = roles["R-102"]
        before = json.loads((out_dir / "R-102.run1.json").read_text())
        if before["shortlist"]:
            victim = before["shortlist"][0]["employee_id"]
            corr = [{"type": "reject", "employee_id": victim, "reason": "Client asked for someone new to the account."}]
            after, rec = runner.run(role, employees, corr, before, args.model, args.mock, args.effort, tag="harness-repair")
            recs.append(rec)
            (out_dir / "R-102.repair.json").write_text(json.dumps(after, indent=2) + "\n")
            old = [c["employee_id"] for c in before["shortlist"] if c["employee_id"] != victim]
            new = [c["employee_id"] for c in after["shortlist"]]
            repair = {
                "correction": corr[0], "before": [c["employee_id"] for c in before["shortlist"]], "after": new,
                "victim_removed": victim not in new,
                "order_preserved": new[:len(old)] == old[:len(new)],
                "change_stated": any(victim in s for s in after["changes_from_previous"]),
                "changes_from_previous": after["changes_from_previous"],
            }
            repair["ok"] = repair["victim_removed"] and repair["order_preserved"] and repair["change_stated"]

    # ---------- summary ----------
    all_runs = [(rid, i + 1, x) for rid, r in per_role.items() for i, x in enumerate(r["runs"])]
    edge_names = [c["case"] for c in key["edge_cases"] if c["role_id"] in role_ids]
    edge_pass = {n: all(x["edge"][n][0] for _, _, x in all_runs if n in x["edge"]) for n in edge_names}
    measures = {
        "Top-3 overlap (>=2 of 3 on every role)": all(x["overlap_ok"] and x["status_ok"] for _, _, x in all_runs),
        "Explanation accuracy (automated check: zero flags)": not any(x["explanation_issues"] for _, _, x in all_runs),
        "Edge-case handling (every case, every run)": all(edge_pass.values()),
        "Constraint compliance (no violations)": not any(x["constraint_violations"] for _, _, x in all_runs),
        f"Consistency (same top 3 in >={min(4, args.runs)} of {args.runs})": all(r["consistency_ok"] for r in per_role.values()),
        "Repair (order updates, change stated)": bool(repair and repair["ok"]),
        "Schema validity (every run)": not any(x["validation_errors"] for _, _, x in all_runs),
    }
    for rid, i, x in all_runs:
        for label, items in (("explanation", x["explanation_issues"]), ("constraint", x["constraint_violations"]),
                             ("validation", x["validation_errors"])):
            failures += [f"{rid} run {i} [{label}] {m}" for m in items]
        if not (x["overlap_ok"] and x["status_ok"]):
            failures.append(f"{rid} run {i} [top3] status={x['status']} top3={x['top3']} "
                            f"expected {per_role[rid]['expected_status']} {per_role[rid]['expected_top3']}")
        failures += [f"{rid} run {i} [edge] {n}: {d}" for n, (ok, d) in x["edge"].items() if not ok]
    if repair and not repair["ok"]:
        failures.append(f"R-102 [repair] {json.dumps(repair)}")

    n = len(recs)
    cost = {
        "model": recs[0]["model"], "runs": n,
        "avg_input_tokens": round(sum(r["input_tokens"] for r in recs) / n),
        "avg_output_tokens": round(sum(r["output_tokens"] for r in recs) / n),
        "avg_cost_usd": round(sum(r["est_cost_usd"] for r in recs) / n, 6),
        "total_cost_usd": round(sum(r["est_cost_usd"] for r in recs), 6),
        "avg_cost_usd_500_employees": round(sum(r["est_cost_usd_500_employees"] for r in recs) / n, 6),
        "avg_input_tokens_500_employees": round(sum(r["est_input_tokens_500_employees"] for r in recs) / n),
    }

    md = [f"# Test report ({'MOCK - reference.py, not the LLM' if args.mock else cost['model']})", "",
          "| Measure | Result |", "| --- | --- |"]
    md += [f"| {k} | {'PASS' if v else 'FAIL'} |" for k, v in measures.items()]
    md += ["", "## Per role", "", "| Role | Expected | Top 3 by run | Consistency |", "| --- | --- | --- | --- |"]
    for rid, r in per_role.items():
        runs = "<br>".join(f"{x['status']}: {', '.join(x['top3']) or '-'}" for x in r["runs"])
        md.append(f"| {rid} | {r['expected_status']}: {', '.join(r['expected_top3']) or '-'} | {runs} | {r['consistency']} |")
    md += ["", "## Edge cases", "", "| Case | Result |", "| --- | --- |"]
    md += [f"| {k} | {'PASS' if v else 'FAIL'} |" for k, v in edge_pass.items()]
    if repair:
        md += ["", "## Repair", "", f"- Correction: `{json.dumps(repair['correction'])}`",
               f"- Before: {repair['before']}", f"- After: {repair['after']}",
               f"- Changes stated: {repair['changes_from_previous']}"]
    md += ["", "## Tokens and cost", ""] + [f"- {k}: {v}" for k, v in cost.items()]
    md += ["", "## Failed cases (record the prompt change that fixes each one)", ""]
    md += [f"- {f}" for f in failures] or ["- None"]
    report = "\n".join(md) + "\n"

    res = ROOT / "results"
    (res / "report.md").write_text(report)
    (res / "report.json").write_text(json.dumps(
        {"measures": measures, "per_role": per_role, "edge_cases": edge_pass, "repair": repair,
         "cost": cost, "failures": failures}, indent=2) + "\n")
    print("\n" + report)
    raise SystemExit(0 if all(measures.values()) else 1)


if __name__ == "__main__":
    main()
