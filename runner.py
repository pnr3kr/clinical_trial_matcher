"""Runner (SPEC.md stage 3): load a trial and the sites, call the LLM, validate, log tokens and cost.

  python3 runner.py --trial T-201                  # live call (needs ANTHROPIC_API_KEY in env or .env)
  python3 runner.py --trial T-201 --mock           # no API call; uses reference.py
  python3 runner.py --trial T-201 --prefilter      # drop clearly failing sites in code before the LLM
  python3 runner.py --trial T-201 --corrections fix.json   # study manager re-rank
"""
import argparse
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import reference
from schema import OUTPUT_SCHEMA, validate

ROOT = Path(__file__).parent
MODEL = "claude-haiku-5-5"
EFFORT = "high"  # medium (the model default) made rule-application errors in the staffing version's tests
# USD per million tokens, Anthropic list price as of 2026-11-03. Update if prices change.
# Prompts over `long_over` input tokens are billed at the long rates.
PRICES = {
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "long_over": 100_000, "in_long": 0.50, "out_long": 2.50},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00},
    "mock": {"in": 0.0, "out": 0.0},
}
SCALE_SITES = 1000     # business case: a sponsor's full site database
PREFILTER_KEEP = 50    # sites left for the LLM after a code pre-filter at that scale
RUN_LOG = ROOT / "logs" / "runs.jsonl"
CORRECTION_LOG = ROOT / "logs" / "corrections.jsonl"


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def load_data():
    sites = json.loads((ROOT / "data" / "sites.json").read_text())
    trials = {t["trial_id"]: t for t in json.loads((ROOT / "data" / "trials.json").read_text())}
    return trials, sites


def cost_usd(model, input_tokens, output_tokens):
    """cost = (input_tokens * P_in + output_tokens * P_out) / 1,000,000  (SPEC.md section 12)."""
    p = PRICES[model]
    long = "long_over" in p and input_tokens > p["long_over"]
    p_in, p_out = (p["in_long"], p["out_long"]) if long else (p["in"], p["out"])
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


def build_user_message(trial, sites, corrections=None, previous=None):
    """Prompt parts 2-4: the trial, the site list, and (on a re-run) the study manager's corrections."""
    parts = ["<trial>\n" + json.dumps(trial, indent=1, ensure_ascii=False) + "\n</trial>",
             "<sites>\n" + json.dumps(sites, ensure_ascii=False) + "\n</sites>"]
    if corrections:
        prev = [f"{c['rank']}. {c['site_id']}" for c in (previous or {}).get("shortlist", [])]
        parts.append("<previous_shortlist_order>\n" + "\n".join(prev) + "\n</previous_shortlist_order>")
        parts.append("<study_manager_corrections>\n" + json.dumps(corrections, indent=1, ensure_ascii=False)
                     + "\n</study_manager_corrections>")
    parts.append("Return the shortlist JSON for this trial.")
    return "\n\n".join(parts)


def call_llm(system, user, model, effort=None):
    import anthropic  # imported here so --mock works without the package

    client = anthropic.Anthropic()
    output_config = {"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}}
    if effort:
        output_config["effort"] = effort
    # No temperature: claude-haiku-5-5 rejects non-default sampling values. Consistency comes from
    # the schema-constrained output and the explicit scoring formulas in the system prompt.
    # Streaming with a high max_tokens: thinking at higher effort can exceed 16k tokens.
    with client.messages.stream(
        model=model, max_tokens=64000, system=system,
        messages=[{"role": "user", "content": user}],
        output_config=output_config,
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Model stopped with stop_reason={resp.stop_reason}; no usable output")
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text), resp.usage.input_tokens, resp.usage.output_tokens


def run(trial, sites, corrections=None, previous=None, model=MODEL, mock=False, effort=EFFORT,
        tag=None, prefilter=False):
    """One matching run. Returns (output, log_record). Appends the record to logs/runs.jsonl."""
    system = (ROOT / "prompts" / "system_prompt.md").read_text()
    sent, dropped = reference.prefilter(trial, sites) if prefilter else (sites, [])
    user = build_user_message(trial, sent, corrections, previous)
    t0 = time.time()
    if mock:
        model = "mock"
        out = reference.rank(trial, sent, corrections)
        in_tok = out_tok = 0
    else:
        out, in_tok, out_tok = call_llm(system, user, model, effort)
    have = {f["site_id"] for f in out.get("filtered_out", [])}
    out.setdefault("filtered_out", []).extend(d for d in dropped if d["site_id"] not in have)
    errors = validate(out, trial, sites)

    # Scale estimate: the site list grows with the database; the rest of the prompt does not.
    site_chars = len(json.dumps(sent, ensure_ascii=False))
    site_share = site_chars / (len(system) + len(user))
    per_site = in_tok * site_share / max(1, len(sent))
    fixed = in_tok - per_site * len(sent)
    in_full, in_pre = round(fixed + per_site * SCALE_SITES), round(fixed + per_site * PREFILTER_KEEP)
    rec = {
        "run_id": uuid.uuid4().hex[:12], "trial_id": trial["trial_id"], "model": model,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input_tokens": in_tok, "output_tokens": out_tok,
        "n_sites": len(sites), "n_sites_sent": len(sent), "prefilter": prefilter,
        "est_cost_usd": round(cost_usd(model, in_tok, out_tok), 6),
        f"est_input_tokens_{SCALE_SITES}_sites": in_full,
        f"est_cost_usd_{SCALE_SITES}_sites": round(cost_usd(model, in_full, out_tok), 6),
        f"est_cost_usd_{SCALE_SITES}_sites_prefiltered_to_{PREFILTER_KEEP}": round(cost_usd(model, in_pre, out_tok), 6),
        "seconds": round(time.time() - t0, 1), "status": out.get("status"),
        "validation_errors": errors, "is_rerun": bool(corrections), "tag": tag,
    }
    RUN_LOG.parent.mkdir(exist_ok=True)
    with RUN_LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    if corrections:
        with CORRECTION_LOG.open("a") as f:
            for c in corrections:
                f.write(json.dumps({"run_id": rec["run_id"], "trial_id": trial["trial_id"],
                                    "timestamp": rec["timestamp"], "correction": c,
                                    "changes": out.get("changes_from_previous")}, ensure_ascii=False) + "\n")
    return out, rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", required=True)
    ap.add_argument("--mock", action="store_true", help="use reference.py instead of the LLM")
    ap.add_argument("--prefilter", action="store_true", help="drop sites failing 2+ hard constraints in code first")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--effort", choices=["low", "medium", "high"], default=EFFORT, help="model effort (default: high)")
    ap.add_argument("--corrections", help="JSON file with a list of study manager corrections (triggers a re-rank)")
    args = ap.parse_args()

    load_env()
    trials, sites = load_data()
    trial = trials[args.trial]
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    latest = out_dir / f"{args.trial}.latest.json"
    corrections = json.loads(Path(args.corrections).read_text()) if args.corrections else None
    previous = json.loads(latest.read_text()) if corrections and latest.exists() else None

    out, rec = run(trial, sites, corrections, previous, args.model, args.mock, args.effort, prefilter=args.prefilter)
    latest.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"\n[{rec['run_id']}] {rec['model']}  sites sent={rec['n_sites_sent']}/{rec['n_sites']}  "
          f"in={rec['input_tokens']} out={rec['output_tokens']} cost=${rec['est_cost_usd']:.6f}  "
          f"({SCALE_SITES} sites: ${rec[f'est_cost_usd_{SCALE_SITES}_sites']:.4f}, "
          f"pre-filtered: ${rec[f'est_cost_usd_{SCALE_SITES}_sites_prefiltered_to_{PREFILTER_KEEP}']:.4f})")
    if rec["validation_errors"]:
        print("VALIDATION ERRORS:", *rec["validation_errors"], sep="\n  ")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
