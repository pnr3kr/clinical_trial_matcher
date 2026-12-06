"""Runner (spec stage 3): load a role and the employees, call the LLM, validate, log tokens and cost.

  python3 runner.py --role R-101                 # live call (needs ANTHROPIC_API_KEY in env or .env)
  python3 runner.py --role R-101 --mock          # no API call; uses reference.py
  python3 runner.py --role R-102 --corrections my_corrections.json   # PM re-rank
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
EFFORT = "high"  # medium (the model default) made rule-application errors in testing
# USD per million tokens, Anthropic list price as of 2026-11-03. Update if prices change.
# Prompts over `long_over` input tokens are billed at the long rates.
PRICES = {
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "long_over": 100_000, "in_long": 0.50, "out_long": 2.50},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00},
    "mock": {"in": 0.0, "out": 0.0},
}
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
    employees = json.loads((ROOT / "data" / "employees.json").read_text())
    roles = {r["role_id"]: r for r in json.loads((ROOT / "data" / "roles.json").read_text())}
    return roles, employees


def cost_usd(model, input_tokens, output_tokens):
    """cost = (input_tokens * P_in + output_tokens * P_out) / 1,000,000  (spec section 12)."""
    p = PRICES[model]
    long = "long_over" in p and input_tokens > p["long_over"]
    p_in, p_out = (p["in_long"], p["out_long"]) if long else (p["in"], p["out"])
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


def build_user_message(role, employees, corrections=None, previous=None):
    """Prompt parts 2-4: the open role, the employee list, and (on a re-run) the PM's corrections."""
    parts = ["<open_role>\n" + json.dumps(role, indent=1) + "\n</open_role>",
             "<employees>\n" + json.dumps(employees) + "\n</employees>"]
    if corrections:
        prev = [f"{c['rank']}. {c['employee_id']}" for c in (previous or {}).get("shortlist", [])]
        parts.append("<previous_shortlist_order>\n" + "\n".join(prev) + "\n</previous_shortlist_order>")
        parts.append("<pm_corrections>\n" + json.dumps(corrections, indent=1) + "\n</pm_corrections>")
    parts.append("Return the shortlist JSON for this role.")
    return "\n\n".join(parts)


def call_llm(system, user, model, effort=None):
    import anthropic  # imported here so --mock works without the package

    client = anthropic.Anthropic()
    output_config = {"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}}
    if effort:
        output_config["effort"] = effort
    # No temperature: claude-haiku-5-5 rejects non-default sampling values. Consistency comes from
    # the schema-constrained output and the explicit scoring methods in the system prompt.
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


def run(role, employees, corrections=None, previous=None, model=MODEL, mock=False, effort=EFFORT, tag=None):
    """One matching run. Returns (output, log_record). Appends the record to logs/runs.jsonl."""
    system = (ROOT / "prompts" / "system_prompt.md").read_text()
    user = build_user_message(role, employees, corrections, previous)
    t0 = time.time()
    if mock:
        model = "mock"
        out = (reference.rank(role, employees, corrections) if corrections else reference.rank(role, employees))
        in_tok = out_tok = 0
    else:
        out, in_tok, out_tok = call_llm(system, user, model, effort)
    errors = validate(out, role, employees)

    # Estimate for a 500-employee firm: scale the employee share of the prompt, keep the rest fixed.
    emp_share = len(json.dumps(employees)) / (len(system) + len(user))
    in_500 = round(in_tok * (1 - emp_share) + in_tok * emp_share * 500 / len(employees))
    rec = {
        "run_id": uuid.uuid4().hex[:12], "role_id": role["role_id"], "model": model,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input_tokens": in_tok, "output_tokens": out_tok, "n_employees": len(employees),
        "est_cost_usd": round(cost_usd(model, in_tok, out_tok), 6),
        "est_input_tokens_500_employees": in_500,
        "est_cost_usd_500_employees": round(cost_usd(model, in_500, out_tok), 6),
        "seconds": round(time.time() - t0, 1), "status": out.get("status"),
        "validation_errors": errors, "is_rerun": bool(corrections), "tag": tag,
    }
    RUN_LOG.parent.mkdir(exist_ok=True)
    with RUN_LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    if corrections:
        with CORRECTION_LOG.open("a") as f:
            for c in corrections:
                f.write(json.dumps({"run_id": rec["run_id"], "role_id": role["role_id"],
                                    "timestamp": rec["timestamp"], "correction": c,
                                    "changes": out.get("changes_from_previous")}) + "\n")
    return out, rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--role", required=True)
    ap.add_argument("--mock", action="store_true", help="use reference.py instead of the LLM")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--effort", choices=["low", "medium", "high"], default=EFFORT, help="model effort (default: high)")
    ap.add_argument("--corrections", help="JSON file with a list of PM corrections (triggers a re-rank)")
    args = ap.parse_args()

    load_env()
    roles, employees = load_data()
    role = roles[args.role]
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    latest = out_dir / f"{args.role}.latest.json"
    corrections = json.loads(Path(args.corrections).read_text()) if args.corrections else None
    previous = json.loads(latest.read_text()) if corrections and latest.exists() else None

    out, rec = run(role, employees, corrections, previous, args.model, args.mock, args.effort)
    latest.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    print(f"\n[{rec['run_id']}] {rec['model']}  in={rec['input_tokens']} out={rec['output_tokens']} "
          f"cost=${rec['est_cost_usd']:.6f}  (500 employees: ${rec['est_cost_usd_500_employees']:.6f})")
    if rec["validation_errors"]:
        print("VALIDATION ERRORS:", *rec["validation_errors"], sep="\n  ")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
