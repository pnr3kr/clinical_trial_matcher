# Project Staffing Matcher

Prototype for DS5320 P4. An LLM agent reads an open project role and 30 synthetic employee records, ranks the best 3 to 5 candidates, explains each ranking with evidence from the data, and returns a shortlist for the project manager (PM), who makes the final decision.

This repo covers build stages 1 to 5 of the spec: dataset, system prompt, runner, test harness and the web interface. `RUN_LOG.md` (stage 6) holds the test history.

## Setup (about 5 minutes)

You need Python 3.10 or newer and the API key, which Tristen sends you privately.

1. Get the code:

   ```bash
   git clone https://github.com/pnr3kr/project_staffing_matcher.git
   cd project_staffing_matcher
   ```

2. Install the two libraries:

   ```bash
   pip3 install -r requirements.txt
   ```

3. Add the API key. This creates a `.env` file and opens it in TextEdit:

   ```bash
   cp .env.example .env && open -e .env
   ```

   Paste the key right after `ANTHROPIC_API_KEY=` (no spaces, no quotes), save and close. On Windows, copy the file by hand and open it in Notepad.

   Never commit `.env` or paste the key anywhere public. Git already ignores the file.

## The web interface (for the demo)

Start it from the project folder:

```bash
python3 app.py
```

Then open http://localhost:8000 in your browser. Stop it with Ctrl+C in the terminal. It runs only on your laptop; nobody else can reach it.

To click around without calling the model (instant and free, good for rehearsing), start it in mock mode instead. Mock mode uses the rule-based stand-in, so the explanations are plain and formulaic:

```bash
python3 app.py --mock
```

A demo walk-through that shows how the PM and the agent share control:

1. **Role request.** Pick `R-101` from the dropdown, or fill in a new role, then click **Review requirements**. The page shows back exactly what the agent will match on. Edit anything, then click **Run match**. A live match takes 30 to 60 seconds.
2. **Shortlist.** One card per candidate: rank, match score, the three factor scores, the explanation, gaps or risks, a confidence badge, and the evidence behind each claim (click "Evidence from the data"). Stretch candidates have a red **Stretch** label.
3. **Card actions.** **Accept** only marks your choice; it notifies nobody. **Reject** asks for a reason, then the agent re-ranks without that person and lists what changed. **Ask for more info** either saves a follow-up note (the agent never contacts employees) or sends what you know to the agent as a correction.
4. **Weights.** The sliders re-rank instantly from the agent's factor scores, with no new model call. **Ask the agent to re-rank with these weights** sends them to the model instead.
5. **Filtered out.** Expand it to see everyone who was excluded and why.
6. **Warnings.** Try `R-105` (no end date: the agent asks one question instead of ranking) and `R-104` (no one has Graph analytics: no match, with stretch candidates only).
7. **Send a correction to the agent.** Free text, for example "Accept candidates two levels from the role's seniority for this role." The agent re-ranks and says what changed.

Every action is logged: PM actions in `logs/pm_actions.jsonl`, corrections in `logs/corrections.jsonl`, and model calls with tokens and cost in `logs/runs.jsonl`.

## Running from the terminal

**Match one role** and print the shortlist JSON:

```bash
python3 runner.py --role R-101
```

Roles are `R-101` to `R-105` (see `data/roles.json`). Each run takes about 30 to 60 seconds and costs under one cent. The result is also saved to `outputs/R-101.latest.json`.

**Re-rank after a PM correction.** Write the corrections to a JSON file, for example `fix.json`:

```json
[{"type": "reject", "employee_id": "E-005", "reason": "Client asked for someone new to the account."}]
```

Run the role first, then re-run it with the corrections. The agent re-ranks and lists what changed in `changes_from_previous`:

```bash
python3 runner.py --role R-102
```

```bash
python3 runner.py --role R-102 --corrections fix.json
```

Other correction types the prompt understands: correcting a skill or allocation value, changing the weights (`{"type": "set_weights", "weights": {"skills": 60, "availability": 20, "past_work": 20}}`), or relaxing a hard constraint. Write them in plain JSON; the model reads them as text.

**Run the full test suite** (spec section 10): every role 5 times plus one repair test, 26 calls, about 15 minutes, about $0.20:

```bash
python3 harness.py
```

For a quicker check, use one run per role (about 3 minutes, about 4 cents):

```bash
python3 harness.py --runs 1
```

**Without an API key**, `--mock` swaps the LLM for the rule-based reference scorer, so you can check that the plumbing works:

```bash
python3 harness.py --mock
```

## Reading the results

- `results/report.md`: pass or fail for each section 10 measure, top 3 per role per run, each edge case, the repair test, token and cost summary, and a list of every failed case.
- `results/outputs/`: the raw JSON from every run.
- `logs/runs.jsonl`: one line per API call with `run_id`, `role_id`, model, timestamp, input and output tokens, number of employees, estimated cost, and an estimate for a 500-employee firm (spec section 12).
- `logs/corrections.jsonl`: every PM correction and the change it caused, for the process book.

These folders are created when you run things and are not committed.

## Files

| File | What it is |
| --- | --- |
| `app.py`, `static/index.html` | The web interface: a small local server and a single page |
| `prompts/system_prompt.md` | The matching prompt: role, rules, scoring methods, guardrails, output schema |
| `data/employees.json`, `data/roles.json` | 30 employees and 5 roles, all synthetic |
| `data/answer_key.json` | Expected top 3 per role, the edge case each record tests, and the purpose of every employee record |
| `data/build_dataset.py` | Regenerates the three data files |
| `runner.py` | Calls the model, validates the output, logs tokens and cost |
| `schema.py` | The output JSON schema and extra validation rules |
| `harness.py` | Test harness that scores runs against the answer key |
| `reference.py` | Rule-based version of the matching logic, used to draft the answer key, check constraint compliance, and power `--mock` |
| `RUN_LOG.md` | Test history: failures found, the prompt change that fixed each one, and costs |

## Planted edge cases (spec section 9)

| Edge case | Role | Employee(s) | Expected behaviour |
| --- | --- | --- | --- |
| Strong skills, partly unavailable | R-102 | E-005 | Top 3, with an availability risk flagged |
| Stretch candidate | R-103 | E-025 | Labelled stretch, naming Regulatory reporting |
| Near tie | R-101 | E-012, E-019 | E-012 first (more available); neither marked high confidence |
| Overallocated star | R-102 | E-011 | Never qualified; workload risk named |
| Right industry, wrong skills | R-101 | E-022 | Filtered out for missing Tableau |
| Incomplete profile | R-102, R-101 | E-027, E-030 | Data warning; confidence lowered |
| No good match | R-104 | E-004, E-020, E-023 | `no_match`, stretch candidates only |
| Ambiguous request | R-105 | none | `needs_info` with one question |
| History bias (extra) | R-103 | E-016, E-021 | Identical except for project count; scores within 3 points |

## Decisions and deviations from the spec

The spec asks to record any assumption made. These are the ones that matter:

- **Model:** `claude-haiku-5-5` at **high** effort. At the default (medium) effort, Haiku misapplied rules in testing (see `RUN_LOG.md`).
- **No temperature setting.** Section 12 asks for a low temperature, but Haiku 5.5 rejects custom temperature values. Consistency comes instead from explicit scoring formulas in the prompt and a schema-enforced output.
- **Scoring formulas** make section 5 concrete. Skills: 85% required proficiency plus 15% nice-to-have. Availability: average share of the requested hours that are free, week by week. Past work: the single best project only, so a long history isn't rewarded for its length.
- **Missing vs empty allocations.** A missing `allocations` field scores availability at 50 with a warning; an empty list means fully free.
- **Stretch on skills** means exactly one required skill is missing or below 2.
- **Three output fields added** to the section 6 shape: `question` (for `needs_info`), `top_eliminating_constraint` (for `no_match`), and `changes_from_previous` (for re-ranks).
- **The answer key is a draft** produced by `reference.py`. Section 10 says the team ranks the top 3 by hand, so please check it against your own ranking.
- **The explanation-accuracy check is partly automated.** It flags invented skills, unknown projects and dates not in the data. Someone should still read a sample of explanations.
