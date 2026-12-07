# Clinical Trial Site Matcher

Prototype for DS5320 P4. An LLM agent helps a sponsor's study manager pick hospitals and research sites for a new clinical trial. It reads one trial's requirements and 30 synthetic site profiles, ranks up to 10 sites to send a feasibility questionnaire to, explains each ranking with evidence from the data, and lists every site it ruled out and why. The study manager makes the final decision; the agent never contacts a site.

`SPEC.md` is the full design: the problem, the sourced time and cost figures, the matching factors, the edge cases and the in-house vs product business case. `RUN_LOG.md` holds the test history.

All site names, investigators and numbers are invented. There is no patient-level data anywhere in the project.

## Setup (about 5 minutes)

You need Python 3.10 or newer and the API key, which Tristen sends you privately.

1. Get the code:

   ```bash
   git clone https://github.com/pnr3kr/clinical_trial_matcher.git
   cd clinical_trial_matcher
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

To click around without calling the model (instant and free, good for rehearsing), start it in mock mode. Mock mode uses the rule-based stand-in in `reference.py`, so the explanations are plain and formulaic and the cost figures show $0:

```bash
python3 app.py --mock
```

A demo walk-through:

1. **Trial request.** Pick `T-201` (heart failure, Phase III) from the dropdown, or fill in a new trial, then click **Review requirements**. The page shows back exactly what the agent will match on, including the per-site target (target enrollment ÷ sites needed) and the minimum patient volume (5 times that). Edit anything, then click **Run match**. A live match takes about 30 to 90 seconds.
2. **Shortlist.** Sites you select collect in the collapsible **Selected sites** section at the top. One card per site: rank, match score, the four factor scores (patient access, track record, start-up speed, investigator fit), the explanation, risks, a confidence badge, and the evidence behind each claim. Sites that miss exactly one requirement have a red **Stretch** label. "How to read a card" explains the numbers.
3. **Card actions.** **Select for feasibility** only marks your choice; it contacts nobody. **Reject** asks for a reason, then the agent re-ranks without that site and lists what changed. **Ask for more info** either saves a question for the site or sends what you know to the agent as a correction.
4. **Weights.** The sliders re-rank instantly from the agent's factor scores, with no new model call. **Ask the agent to re-rank with these weights** sends them to the model instead.
5. **Filtered out.** Every site that failed a hard requirement, with the reason.
6. **Warnings.** Try `T-204` (Huntington's: no site qualifies, so the agent says so and shows stretch sites only) and `T-205` (no target enrollment: the agent asks one question instead of ranking).
7. **Send a correction to the agent.** Free text, for example "S-011 just closed two of its heart failure trials." The agent re-ranks and says what changed.
8. **Business case.** Time and cost of this run, the estimated cost if the sponsor had 1,000 sites in its database (with and without a code pre-filter), and a calculator: enter the manual shortlisting time and trials per year to get hours saved per year and model cost per year. Sources are linked.

Every action is logged: study manager actions in `logs/actions.jsonl`, corrections in `logs/corrections.jsonl`, and model calls with tokens and cost in `logs/runs.jsonl`.

## Running from the terminal

**Match one trial** and print the shortlist JSON:

```bash
python3 runner.py --trial T-201
```

Trials are `T-201` to `T-205` (see `data/trials.json`). The result is also saved to `outputs/T-201.latest.json`.

**Re-rank after a correction.** Write the corrections to a JSON file, for example `fix.json`:

```json
[{"type": "reject", "site_id": "S-001", "reason": "Too many competing heart failure trials."}]
```

Run the trial first, then re-run it with the corrections. The agent re-ranks and lists what changed:

```bash
python3 runner.py --trial T-201
```

```bash
python3 runner.py --trial T-201 --corrections fix.json
```

Another correction type: changing the weights, `{"type": "set_weights", "weights": {"patient_access": 50, "track_record": 20, "startup_speed": 20, "investigator_fit": 10}}`. Free-text corrections also work; the model reads them as text.

**Pre-filter.** `--prefilter` (on `runner.py`, `harness.py` and `app.py`) drops sites that fail two or more hard requirements in code before the model sees them, which is how the agent would scale to thousands of sites. Dropped sites are still listed in "Filtered out".

**Run the full test suite** (spec section 11): every trial 5 times plus one repair test:

```bash
python3 harness.py
```

For a quicker check, one run per trial:

```bash
python3 harness.py --runs 1
```

**Without an API key**, `--mock` swaps the model for the rule-based reference scorer, so you can check that the plumbing works:

```bash
python3 harness.py --mock
```

## Reading the results

- `results/report.md`: pass or fail for each measure (top-5 overlap, explanation accuracy, edge cases, hard-constraint compliance, consistency, repair, schema validity), the top 5 per trial per run, each edge case, the repair test, token and cost summary, and every failed case.
- `results/outputs/`: the raw JSON from every run.
- `logs/runs.jsonl`: one line per API call with run id, trial id, model, timestamp, tokens, sites sent, cost, and the estimated cost at 1,000 sites.

These folders are created when you run things and are not committed.

## Files

| File | What it is |
| --- | --- |
| `SPEC.md` | The design spec, with sourced figures and the business case |
| `app.py`, `static/index.html` | The web interface: a small local server and a single page |
| `prompts/system_prompt.md` | The matching prompt: role, hard requirements, scoring formulas, guardrails, output schema |
| `data/sites.json`, `data/trials.json` | 30 sites and 5 trials, all synthetic |
| `data/answer_key.json` | Expected status and top 5 per trial, the edge cases, and the purpose of every site record |
| `data/build_dataset.py` | Regenerates the three data files |
| `runner.py` | Calls the model, validates the output, logs tokens and cost |
| `schema.py` | The output JSON schema and extra validation rules |
| `harness.py` | Test harness that scores runs against the answer key |
| `reference.py` | Rule-based version of the matching logic, used for the answer key, the compliance check, the pre-filter and `--mock` |
| `RUN_LOG.md` | Test history: failures found, the fix for each, and costs |

## How a match is decided

Hard requirements (fail one and the site is filtered out; fail exactly one and it can be a stretch site when fewer than 10 sites qualify):

- every required capability (for example echocardiography, PET imaging, a -80°C freezer)
- in one of the trial's regions
- at least one investigator in the trial's therapeutic area
- sees at least 5 times the per-site target of patients with the disease each year
- no open FDA warning letter

Qualified sites are scored 0 to 100 on four factors, combined with default weights:

| Factor | Weight | Based on |
| --- | --- | --- |
| Patient access | 35 | Patients a year with the disease, discounted for competing trials at the site |
| Track record | 30 | Past trials in the area: enrolled vs target, screen failure and dropout rates |
| Start-up speed | 20 | Past activation time, contract turnaround, central IRB |
| Investigator fit | 15 | Trials completed by the best matching investigator, minus a penalty for a heavy current load |

At least one qualified emerging site (no past trials in the trial's therapeutic area) is always kept on the shortlist, labelled "Emerging site: limited trial history, potential match", so capable newer sites are not shut out by well-known ones.

When two sites are within 3 points, the one that helps the trial's enrollment goal (for example share of patients aged 70+) ranks first, then the faster starter. The exact formulas are in `reference.py` and the prompt.

## Planted edge cases

| Edge case | Trial | Site(s) | Expected behaviour |
| --- | --- | --- | --- |
| Strong site, crowded patient pool | T-201 | S-005 | Top 3, with competing trials named as a risk |
| Stretch site | T-202 | S-013 | Labelled stretch, naming the missing freezer |
| Near tie | T-201 | S-008, S-003 | S-008 first (helps the 70+ goal); neither high confidence |
| Overloaded investigator | T-201 | S-011 | Shown, with investigator workload named as a risk |
| Right area, missing equipment | T-201 | S-022 | Filtered out for missing cardiopulmonary exercise testing |
| Open FDA warning letter | T-201 | S-017 | Filtered out, reason given |
| No past trials in the area | T-201 | S-024 | Track record neutral (50), with a warning |
| Emerging-site guardrail | T-201 | S-024 | Ranks 11th on score but is kept at rank 10 as an emerging site (no past trials in the area), with a disclaimer |
| Incomplete profile | T-202 | S-027 | Data warning; confidence lowered |
| No site qualifies | T-204 | S-004, S-021, S-023, S-015, S-016, S-028 | `no_match`, stretch sites only |
| Missing target enrollment | T-205 | none | `needs_info` with one question |
| History bias (extra) | T-203 | S-015, S-016 | Identical except for number of past trials; scores within 3 points |

## Decisions and deviations from the spec

- **Model:** `claude-haiku-5-5` at **high** effort, chosen because the staffing version of this prototype showed rule errors at medium effort.
- **No temperature setting.** Haiku 5.5 rejects custom temperature values. Consistency comes from exact scoring formulas in the prompt and a schema-enforced output.
- **Stretch sites** are added when fewer than 10 sites qualify (the shortlist size), not when fewer than `sites_needed` qualify. Most trials need 20 to 60 sites, so the spec's rule would have added stretch sites to almost every shortlist.
- **Structured enrollment goal.** Two fields were added to the trial, `enrollment_goal_field` and `enrollment_goal_min`, so the tie-break can be checked by code. The free-text `enrollment_goals` stays for context.
- **Unlisted indication.** A site that doesn't list the trial's disease in its patient volume counts as 0 patients with no warning. A data warning appears only when the whole patient volume field is missing.
- **The answer key is a draft** produced by `reference.py`. Please check it against your own ranking.
- **The explanation-accuracy check is partly automated.** It flags invented capabilities, unknown investigator ids, gendered pronouns, dates and patient numbers not in the data. Someone should still read a sample of explanations.
