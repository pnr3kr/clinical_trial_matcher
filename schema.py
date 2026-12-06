"""Output schema (spec section 6) and validation.

Three fields extend the spec's example so the section 7 behaviours have somewhere to live:
question (needs_info), top_eliminating_constraint (no_match), changes_from_previous (re-rank).
"""
import jsonschema

_STR_LIST = {"type": "array", "items": {"type": "string"}}
_NULL_STR = {"type": ["string", "null"]}

CARD = {
    "type": "object",
    "properties": {
        "rank": {"type": "integer"},
        "employee_id": {"type": "string"},
        "match_score": {"type": "integer"},
        "factor_scores": {
            "type": "object",
            "properties": {k: {"type": "integer"} for k in ("skills", "availability", "past_work")},
            "required": ["skills", "availability", "past_work"],
            "additionalProperties": False,
        },
        "label": {"type": "string", "enum": ["qualified", "stretch"]},
        "explanation": {"type": "string"},
        "evidence": _STR_LIST,
        "gaps_or_risks": _STR_LIST,
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "additionalProperties": False,
}
CARD["required"] = list(CARD["properties"])

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "role_id": {"type": "string"},
        "status": {"type": "string", "enum": ["ok", "needs_info", "no_match"]},
        "shortlist": {"type": "array", "items": CARD},
        "filtered_out": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"employee_id": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["employee_id", "reason"],
                "additionalProperties": False,
            },
        },
        "data_warnings": _STR_LIST,
        "question": _NULL_STR,
        "top_eliminating_constraint": _NULL_STR,
        "changes_from_previous": _STR_LIST,
    },
    "additionalProperties": False,
}
OUTPUT_SCHEMA["required"] = list(OUTPUT_SCHEMA["properties"])


def validate(out, role, employees):
    """Return a list of problems (empty if the output is valid)."""
    errs = [f"schema: {e.message} at {list(e.absolute_path)}"
            for e in jsonschema.Draft202012Validator(OUTPUT_SCHEMA).iter_errors(out)]
    if errs:
        return errs
    ids = {e["employee_id"] for e in employees}
    sl = out["shortlist"]
    if out["role_id"] != role["role_id"]:
        errs.append(f"role_id {out['role_id']} does not match {role['role_id']}")
    if len(sl) > 5:
        errs.append("more than 5 candidates in shortlist")
    if [c["rank"] for c in sl] != list(range(1, len(sl) + 1)):
        errs.append("ranks are not 1..n in order")
    seen = [c["employee_id"] for c in sl]
    if len(set(seen)) != len(seen):
        errs.append("duplicate employee in shortlist")
    filtered = {f["employee_id"] for f in out["filtered_out"]}
    for c in sl:
        eid = c["employee_id"]
        if eid not in ids:
            errs.append(f"{eid}: not in employee data")
        if not 0 <= c["match_score"] <= 100 or any(not 0 <= v <= 100 for v in c["factor_scores"].values()):
            errs.append(f"{eid}: score outside 0-100")
        if not c["evidence"]:
            errs.append(f"{eid}: no evidence entries")
        if c["label"] == "qualified" and eid in filtered:
            errs.append(f"{eid}: listed as qualified and in filtered_out")
    for eid in filtered - ids:
        errs.append(f"{eid}: filtered_out id not in employee data")
    if out["status"] == "needs_info" and (not out["question"] or sl):
        errs.append("needs_info must have one question and no shortlist")
    if out["status"] == "no_match" and any(c["label"] == "qualified" for c in sl):
        errs.append("no_match must not contain qualified candidates")
    if out["status"] == "ok" and not any(c["label"] == "qualified" for c in sl):
        errs.append("status ok with no qualified candidates")
    return errs
