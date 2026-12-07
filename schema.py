"""Output schema (SPEC.md section 6) and validation."""
import jsonschema

FACTOR_KEYS = ("patient_access", "track_record", "startup_speed", "investigator_fit")
MAX_SHORTLIST = 10
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_NULL_STR = {"type": ["string", "null"]}

CARD = {
    "type": "object",
    "properties": {
        "rank": {"type": "integer"},
        "site_id": {"type": "string"},
        "match_score": {"type": "integer"},
        "factor_scores": {
            "type": "object",
            "properties": {k: {"type": "integer"} for k in FACTOR_KEYS},
            "required": list(FACTOR_KEYS),
            "additionalProperties": False,
        },
        "label": {"type": "string", "enum": ["qualified", "stretch"]},
        "explanation": {"type": "string"},
        "evidence": _STR_LIST,
        "gaps_or_risks": _STR_LIST,
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "emerging_site": {"type": "boolean"},
    },
    "additionalProperties": False,
}
CARD["required"] = list(CARD["properties"])

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "trial_id": {"type": "string"},
        "status": {"type": "string", "enum": ["ok", "needs_info", "no_match"]},
        "shortlist": {"type": "array", "items": CARD},
        "filtered_out": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"site_id": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["site_id", "reason"],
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


def validate(out, trial, sites):
    """Return a list of problems (empty if the output is valid)."""
    errs = [f"schema: {e.message} at {list(e.absolute_path)}"
            for e in jsonschema.Draft202012Validator(OUTPUT_SCHEMA).iter_errors(out)]
    if errs:
        return errs
    ids = {s["site_id"] for s in sites}
    sl = out["shortlist"]
    if out["trial_id"] != trial["trial_id"]:
        errs.append(f"trial_id {out['trial_id']} does not match {trial['trial_id']}")
    if len(sl) > MAX_SHORTLIST:
        errs.append(f"more than {MAX_SHORTLIST} sites in shortlist")
    if [c["rank"] for c in sl] != list(range(1, len(sl) + 1)):
        errs.append("ranks are not 1..n in order")
    seen = [c["site_id"] for c in sl]
    if len(set(seen)) != len(seen):
        errs.append("duplicate site in shortlist")
    filtered = {f["site_id"] for f in out["filtered_out"]}
    for c in sl:
        sid = c["site_id"]
        if sid not in ids:
            errs.append(f"{sid}: not in site data")
        if not 0 <= c["match_score"] <= 100 or any(not 0 <= v <= 100 for v in c["factor_scores"].values()):
            errs.append(f"{sid}: score outside 0-100")
        if not c["evidence"]:
            errs.append(f"{sid}: no evidence entries")
        if sid in ids:
            s = next(x for x in sites if x["site_id"] == sid)
            naive = not any(p["therapeutic_area"] == trial.get("therapeutic_area") for p in s.get("past_trials") or [])
            if c["emerging_site"] != naive:
                errs.append(f"{sid}: emerging_site should be {str(naive).lower()}")
        if c["label"] == "qualified" and sid in filtered:
            errs.append(f"{sid}: listed as qualified and in filtered_out")
    for sid in filtered - ids:
        errs.append(f"{sid}: filtered_out id not in site data")
    if out["status"] == "needs_info" and (not out["question"] or sl):
        errs.append("needs_info must have one question and no shortlist")
    if out["status"] == "no_match" and any(c["label"] == "qualified" for c in sl):
        errs.append("no_match must not contain qualified sites")
    if out["status"] == "ok" and not any(c["label"] == "qualified" for c in sl):
        errs.append("status ok with no qualified sites")
    return errs
