# Clinical Trial Site Matcher: Prototype Spec

Draft for team review · Dec 6, 2026 · DS5320 P4

This replaces the Project Staffing Matcher spec. The structure, the agent architecture and most of the code carry over. What changes is the domain: instead of matching employees to a project role, the agent matches hospitals (trial sites) to a sponsor's clinical trial.

Items marked **[Decision]** are defaults I chose; please confirm or change them before the build starts.

## 1. Purpose and scope

The Clinical Trial Site Matcher is a prototype agent for **site selection**. A trial sponsor (a drug or device company, or a contract research organization (CRO) working for one) enters a planned trial. The agent reads the trial and a pool of hospital site profiles, ranks the sites most likely to enroll the right patients quickly, explains each ranking with evidence from the data, and returns a shortlist to the sponsor's **study manager**, who makes the decision.

The agent replaces the first, desk-based pass of site selection: going through site databases and past performance to decide which sites get a feasibility questionnaire. It does not replace feasibility questionnaires, qualification visits or contracting. It makes them start sooner and go to better-chosen sites.

**Why this problem is worth solving (section 12 has the full case)**

- Going from site identification to completed study start-up takes about **31.4 weeks** on average (Tufts CSDD, 2018).
- In a typical trial, about **11% of sites enroll no patients and 37% under-enroll** (Tufts CSDD, published 2013). Choosing sites badly costs money and time.
- Each day of delay costs about **$40,000 in direct trial costs** on average across Phase II and III, and about **$500,000 in lost sales** (Tufts CSDD, 2024).

**What the prototype must prove**

- An LLM can judge patient access, past enrollment performance, start-up speed and investigator fit from structured and semi-structured site data.
- Every explanation is accurate and traceable to the input data.
- A study manager can spot and fix a mistake quickly.
- The time saved and the cost per run support a business case (section 12).

**In scope**

- Ranking up to 10 sites per trial from synthetic data **[Decision: 10, because real Phase III trials use dozens of sites; the staffing version returned 5]**
- Short explanations, confidence levels and flagged gaps
- Study manager actions: shortlist, reject, ask for more info, adjust weights, then re-rank

**Out of scope**

- Real hospital names, real investigator names, or any real site data
- Patient-level data of any kind. Sites report only aggregate counts.
- Contacting sites, sending feasibility questionnaires, or any other outreach
- Budgets and contract negotiation
- Predicting a trial's medical outcome

## 2. Users and workflow

- **Study manager at the sponsor or CRO (primary):** enters the trial, reviews the shortlist, decides which sites receive feasibility questionnaires.
- **Feasibility or site intelligence analyst (secondary):** maintains the site profiles and answers questions about them.
- **Hospital sites and their investigators (affected, not users):** their profiles are read by the agent, and the agent never contacts them.

Workflow:

1. The study manager enters the trial (section 4).
2. The agent parses it into requirements. The study manager can edit them.
3. The study manager confirms the requirements.
4. The agent filters, scores and ranks sites, and returns the shortlist.
5. The study manager reviews it.
6. The study manager either selects sites for feasibility, or sends a correction that triggers a re-rank (back to step 4).

## 3. Human and agent responsibility split

The agent prepares and recommends; the study manager decides. The agent never contacts a site, sends a questionnaire, or edits a record.

| Task | Owner | Boundary rule |
| --- | --- | --- |
| Parse the trial into requirements | Agent | Study manager can edit them before matching |
| Filter out sites that fail a hard constraint | Agent | Filtered sites and the reason for each are visible |
| Score and rank the remaining sites | Agent | Study manager can change the weights and re-run |
| Write explanations and flag gaps or risks | Agent | Every claim must cite a field from the input data |
| Send the shortlist | Agent | Output goes to the study manager only |
| Choose sites for feasibility | Study manager | The agent has no authority to select |
| Contact sites or investigators | Study manager | The agent never sends messages |
| Override or reject a ranking | Study manager | The agent re-ranks from the correction, without arguing |

## 4. Input data and schema

All data is synthetic JSON with invented names. The agent receives one trial and the full site list per run, and may only use fields that appear in them.

**Trial fields**

- `trial_id`, `title`, `sponsor` (invented), `phase` (I, II, III), `therapeutic_area`, `indication`
- `key_inclusion` (list), `key_exclusion` (list), in plain language
- `target_enrollment` (total patients), `sites_needed`
- `enrollment_start`, `enrollment_end`
- `required_capabilities` (list), for example "infusion center", "PET imaging", "-80°C freezer", "pediatric unit"
- `regions` (list of allowed countries or regions)
- `enrollment_goals` (optional free text), for example "at least 30% of patients aged 65 or older"
- `notes` (free text from the sponsor)

**Site fields**

- `site_id`, `site_name` (invented), `region`, `site_type` (academic medical center, community hospital, or site network)
- `capabilities` (list)
- `patient_volume`: list of `indication` plus `annual_patients` (aggregate count of patients seen per year with that diagnosis)
- `population`: aggregate shares of the site's patients, such as the share aged 65 or older, and the share from groups the trial's `enrollment_goals` name. Used only to meet a trial's stated enrollment goals (section 8).
- `investigators`: list with `investigator_id`, `specialty`, `trials_completed`, `active_trials`
- `past_trials`: list with `therapeutic_area`, `phase`, `target`, `enrolled`, `screen_failure_rate`, `dropout_rate`, `weeks_to_activation`
- `competing_trials`: list of trials the site is currently running in the same indications
- `startup`: `median_contract_weeks`, `uses_central_irb` (true or false)
- `regulatory`: `open_warning_letter` (true or false), `last_inspection_findings` (short text)

Use `site_id`, the invented site name and `investigator_id` only. Never real names.

**Sample trial**

```json
{
  "trial_id": "T-201",
  "title": "Phase III study of an oral drug for heart failure with preserved ejection fraction",
  "sponsor": "Northwind Therapeutics",
  "phase": "III",
  "therapeutic_area": "Cardiology",
  "indication": "Heart failure with preserved ejection fraction",
  "key_inclusion": ["Age 50 or older", "Ejection fraction 50% or higher", "NYHA class II to III"],
  "key_exclusion": ["Dialysis", "Heart transplant"],
  "target_enrollment": 600,
  "sites_needed": 40,
  "enrollment_start": "2027-04-01",
  "enrollment_end": "2028-03-31",
  "required_capabilities": ["Echocardiography", "Cardiopulmonary exercise testing"],
  "regions": ["United States", "Canada"],
  "enrollment_goals": "At least 40% of patients aged 70 or older",
  "notes": "Sponsor prefers sites that have used a central IRB."
}
```

**Sample site**

```json
{
  "site_id": "S-014",
  "site_name": "Lakeshore Heart Institute",
  "region": "United States",
  "site_type": "Academic medical center",
  "capabilities": ["Echocardiography", "Cardiopulmonary exercise testing", "Cardiac MRI"],
  "patient_volume": [{"indication": "Heart failure with preserved ejection fraction", "annual_patients": 420}],
  "population": {"share_aged_70_plus": 0.46},
  "investigators": [{"investigator_id": "I-031", "specialty": "Cardiology", "trials_completed": 9, "active_trials": 2}],
  "past_trials": [{"therapeutic_area": "Cardiology", "phase": "III", "target": 20, "enrolled": 24, "screen_failure_rate": 0.31, "dropout_rate": 0.08, "weeks_to_activation": 18}],
  "competing_trials": [{"indication": "Heart failure with preserved ejection fraction", "phase": "II", "status": "Enrolling"}],
  "startup": {"median_contract_weeks": 10, "uses_central_irb": true},
  "regulatory": {"open_warning_letter": false, "last_inspection_findings": "No findings (2025)"}
}
```

## 5. Matching and ranking logic

The agent screens on hard constraints first, then scores the remaining sites on four weighted factors. The study manager can change the weights at any time.

**Hard constraints (fail any one and the site is filtered out, with the reason shown)**

- Has every capability in `required_capabilities`.
- Is in one of the trial's `regions`.
- Has at least one investigator whose specialty matches the trial's therapeutic area.
- Sees enough patients: `annual_patients` for the trial's indication is at least 5 times the per-site target (`target_enrollment ÷ sites_needed`). **[Decision: 5 times, because only a fraction of diagnosed patients meet the inclusion criteria and agree to join. The team can adjust it.]**
- Has no open FDA warning letter.

**Scored factors (default weights, adjustable)**

| Factor | Weight | What the agent evaluates |
| --- | --- | --- |
| Patient access | 35% | Annual patients for the indication against the per-site target, reduced for each competing trial in the same indication |
| Track record | 30% | Past enrollment against target (`enrolled ÷ target`), screen failure and dropout rates, in the same therapeutic area. Rates, not counts. |
| Start-up speed | 20% | Past `weeks_to_activation`, `median_contract_weeks`, and central IRB use |
| Investigator fit | 15% | The best-matching investigator's trials completed, minus a penalty for a heavy current load (`active_trials`) |

Each factor is scored 0 to 100 and combined into a match score. The agent shows the factor scores, not only the total. As in the staffing version, the prompt will give exact formulas so that the same input gives the same scores; testing showed this was necessary.

**Sites with no track record.** A site with no past trials in the therapeutic area gets a neutral track record score of 50, with a note. It is never scored 0, because that would keep new sites (often community hospitals) from ever being chosen.

**Tie-breaking.** Within 3 points, prefer the site that better meets the trial's `enrollment_goals`, then the one with faster start-up. **[Decision: enrollment goals are a tie-breaker here. An alternative is to make population fit a fifth weighted factor; that's stronger, but it needs a clear rationale in the fairness section.]**

**Fewer sites qualify than are needed.** Return all qualifying sites, then add up to 3 "stretch" sites that fail exactly one hard constraint, labelled as stretch with the constraint they miss. If none qualify, return the no-match output in section 7.

## 6. Output format

Valid JSON only, in the same shape as the staffing version, with site fields:

```json
{
  "trial_id": "T-201",
  "status": "ok",
  "shortlist": [
    {
      "rank": 1,
      "site_id": "S-014",
      "match_score": 84,
      "factor_scores": {"patient_access": 88, "track_record": 90, "startup_speed": 80, "investigator_fit": 70},
      "label": "qualified",
      "explanation": "Lakeshore Heart Institute sees 420 patients a year with HFpEF, about 28 times its per-site target of 15. It enrolled 24 against a target of 20 in a past Phase III cardiology trial and activated in 18 weeks. One competing Phase II trial in the same indication is enrolling.",
      "evidence": ["patient_volume: HFpEF 420 per year", "past_trials: Cardiology Phase III, 24 enrolled of 20", "past_trials: 18 weeks to activation", "competing_trials: HFpEF Phase II, enrolling"],
      "gaps_or_risks": ["One competing trial in the same indication"],
      "confidence": "high"
    }
  ],
  "filtered_out": [{"site_id": "S-022", "reason": "Missing required capability: Cardiopulmonary exercise testing"}],
  "data_warnings": [],
  "question": null,
  "top_eliminating_constraint": null,
  "changes_from_previous": []
}
```

**Rules for the content** (carried over from the staffing version):

- `explanation` is 2 to 3 plain sentences for a busy study manager.
- Every claim is backed by an entry in `evidence` that names its input field.
- Never state a capability, number, trial or date that is not in the input data. Copy dates exactly.
- `confidence` drops when data is missing or contradictory, or when the score is within 3 points of a neighbour's.
- At most 10 sites, ranked best first.

## 7. Error handling and repair

Unchanged from the staffing version, with these site-specific cases:

| Situation | Agent behavior |
| --- | --- |
| A site has no `past_trials` at all | Neutral track record score (section 5), a data warning, confidence at most medium |
| `patient_volume` missing for the trial's indication | Data warning; the site fails the patient constraint unless the study manager supplies a number |
| Contradictory data, such as more enrolled patients than annual patients | Flag it and score with the more conservative reading |
| Scores within 3 points | Say so; both get confidence medium at most |
| Trial is vague, such as no `target_enrollment`, no `sites_needed` or no indication | Return `needs_info` with one question, and no ranking |
| No site qualifies | Return `no_match`, the closest stretch sites, and the constraint that eliminated the most sites |

Study manager corrections, the re-rank, the correction log and the repair rule (re-check, say what was wrong, never defend the original) work exactly as before.

## 8. Fairness, privacy and guardrails

- **No patient-level data.** Sites report only aggregate counts and shares. The agent never asks for, infers or outputs anything about individual patients.
- **Invented names only.** No real hospitals, sponsors or investigators, so the prototype can't be mistaken for an assessment of a real institution.
- **Don't reward big names or past selection.** Track record uses rates (enrolled against target), not the number of past trials. Sites with no history get a neutral score, not zero. This guards against the same large academic centers being picked every time, a known problem in site selection.
- **Population data serves the trial's stated goals only.** `population` shares are used only when the sponsor states `enrollment_goals`, as a tie-breaker. The agent never favors or disfavors a site for its demographics in any other way.
- **Protect investigator workload.** An investigator with a heavy active-trial load is flagged as a risk, never presented as fully available.
- **No hidden judgments.** The agent writes nothing about a site's or investigator's reputation, motivation or quality beyond what the data shows. Regulatory findings are reported as data, not commentary.
- **The agent recommends; it does not select or contact.** Section 3.

## 9. Synthetic dataset spec

30 sites and 5 trials across 3 therapeutic areas: **[Decision: cardiology, oncology and neurology]**. Mix site types: about 10 academic medical centers, 14 community hospitals and 6 site networks, spread over the United States, Canada and Western Europe. Plant these cases:

| Edge case | How to set it up | Expected agent behavior |
| --- | --- | --- |
| Strong site, crowded patient pool | Best patient access and track record, but 3 competing trials in the same indication | Rank high, flag the competing trials |
| Stretch site | Strong on everything, missing one required capability | Labelled stretch, naming the capability |
| Near tie | Two sites within 2 points | Say so, apply tie-breaks, lower confidence |
| Overloaded investigator | Excellent site whose only matching investigator has a very heavy active load | Flag workload risk |
| Right therapeutic area, missing capability | Strong cardiology history, no cardiopulmonary exercise testing | Filtered out, with the reason |
| Regulatory problem | Strong site with an open FDA warning letter | Filtered out, with the reason |
| New site, no track record | Community hospital with good patient access and no past trials | Neutral track record, not penalized, data warning |
| Incomplete profile | Missing `startup` data | Data warning, lower confidence |
| No good match | A rare-disease trial no site sees enough patients for | `no_match` with the closest stretch sites |
| Ambiguous request | A trial with no `target_enrollment` | `needs_info` with one question |
| History bias (extra) | Two sites equal on rates, one with 1 past trial and one with 8 | Scores within 3 points |

## 10. Test cases and evaluation

Same measures and harness as the staffing version, adapted to sites:

| Measure | How it is checked | Pass bar |
| --- | --- | --- |
| Top-5 overlap | Agent's top 5 against the team's top 5, per trial **[Decision: top 5, since the shortlist is now up to 10]** | At least 4 of 5 on every trial |
| Explanation accuracy | Claims checked against the input record | Zero invented capabilities, numbers, trials or dates |
| Edge-case handling | Each row of the section 9 table | All cases pass |
| Constraint compliance | No filtered-out site appears as qualified | No violations |
| Consistency | Each trial run 5 times | Same top 5 set in at least 4 of 5 runs |
| Repair | A study manager correction, then a re-rank | Order updates correctly and the change is stated |
| **Time saved (new)** | A team member shortlists one trial by hand from the same data, timed, and the result is compared with the agent's time and accuracy | Recorded, no fixed bar |

## 11. Interface

The same single-page app, relabelled:

1. **Trial intake.** A form with the trial fields; parsed requirements are shown back for editing before matching.
2. **Shortlist view.** One card per site: rank, match score, four factor scores, explanation, gaps or risks, confidence, stretch label, and a "How to read a card" guide.
3. **Card actions.** **Select for feasibility** (only marks the choice; contacts no one), **Reject** with a reason, and **Ask for more info**.
4. **Controls.** Four weight sliders that re-rank instantly, and the filtered-out list with reasons.
5. **Warnings.** Banners for data warnings, `needs_info` and `no_match`.
6. **Business case panel (new).** The run's cost, the time the run took, and the estimates from section 12.

## 12. Business case: time saved and deployment

The three questions to answer: how much time is saved, how much one sponsor would use it, and whether it makes more sense as an in-house tool or a product sold to many sponsors.

### 12.1 Time saved

What the process costs today (all figures need checking against primary sources before the final pitch; see section 14):

| Figure | Value | Source |
| --- | --- | --- |
| Site identification to start-up complete | 31.4 weeks average; 9.9 weeks shorter for repeat sites | Tufts CSDD benchmark (2018) [1] |
| One feasibility assessment round | about 29.4 days | Applied Clinical Trials (2024) [2] |
| Site time per feasibility questionnaire | about 4 hours; about 264 hours a year per site | ASCO research statement [3] |
| Sites that enroll no patients / under-enroll | 11% / 37% | Tufts CSDD Impact Report (2013) [4] |
| Response rate to feasibility outreach | about 17% (300 sites contacted per indication) | Indian feasibility study (older, single country) [5] |
| Direct cost of one day of delay | about $40,000 (Phase II $23,737, Phase III $55,716) | Smith, DiMasi and Getz, Tufts CSDD (2024) [6] |
| Lost sales per day of delay | about $500,000, with $800,000 also reported | Same study, via secondary sources [6][7] |

Where the agent saves time, stated conservatively:

1. **Desk shortlisting.** Today an analyst goes through site databases and past performance by hand. The agent does this in about a minute. The prototype measures this directly (section 10, "Time saved").
2. **Fewer wasted questionnaires.** If better targeting raises the share of contacted sites that are suitable, the sponsor sends fewer questionnaires, and sites spend fewer of their roughly 4 hours each.
3. **Fewer non-enrolling sites.** If better selection moves even a few of the 11% zero-enrolling sites out of a trial, the trial loses fewer days, at roughly $40,000 in direct costs per day.

The prototype can measure point 1. Points 2 and 3 are estimates, and the pitch must say so.

### 12.2 Cost per run and scaling

The runner logs tokens and cost on every run, exactly as before. For reference, the staffing version cost about $0.008 per run with 30 records on Claude Haiku 5.5.

Site pools are much larger than employee lists: a sponsor may consider thousands of sites. Sending all of them to the model would make the prompt very large. The production design therefore filters in code first: the hard constraints (capabilities, region, specialty, patient volume, warning letters) are simple checks. Only the 50 or so survivors go to the LLM for scoring and explanation. The prototype will log the cost both ways.

### 12.3 One sponsor vs many sponsors

| Figure | Value | Source |
| --- | --- | --- |
| Phase I to III trial starts worldwide, 2024 | 10,503 (up 5.5% from 2023) | IQVIA Institute, via secondary summary [8] |
| Trials sponsored by US biopharma companies, active in 2023 | nearly 5,300 | PhRMA / TEConomy (2025) [9] |
| Median sites per industry Phase III trial | 64 (2016 to 2019; up from 43 in 2012 to 2015) | PLOS ONE analysis of ClinicalTrials.gov [10] |
| New Phase III studies at one large sponsor | about 21 a year (Merck, 2025) | Secondary source, unverified [11] |

The model cost of a run is tiny next to these volumes: even a large sponsor starting 100 trials a year, with 10 runs per trial, would spend only a few dollars a year on the model. Model cost is not what decides in-house vs product. Fixed costs are: keeping site data current, integrating with the sponsor's systems, validation, and support. A single sponsor carries all of those for its own trials. A product sold to many sponsors spreads them across thousands of trials a year, and can learn site performance across sponsors (with permission). The financial model compares:

```latex
\text{cost per trial (in-house)} = \frac{F}{N_{\text{sponsor}}} + r \times c
\qquad
\text{cost per trial (product)} = \frac{F}{N_{\text{all customers}}} + r \times c + \text{margin}
```

where F is yearly fixed cost, N is trials per year, r is runs per trial and c is cost per run from the log. **[Decision: the team estimates F; I can suggest a range if you want.]**

## 13. Deliverables and build order

Build in stages and check each one before moving on.

1. **Synthetic dataset.** 30 sites and 5 trials, the section 9 edge cases, and a draft answer key with the purpose of each record.
2. **System prompt.** Covering sections 3 to 8, with exact scoring formulas and the output schema.
3. **Runner script.** Validates the JSON, logs tokens and cost, and adds a code pre-filter option for the scaling estimate.
4. **Test harness.** Section 10's measures, plus the timed manual comparison.
5. **Interface.** Section 11, including the business case panel.
6. **Run log.** Test results, failed cases, prompt changes, and the cost and time figures for the business case.

At each stage, state any assumption made, and ask before changing a rule in this document.

## 14. Sources

Several figures come from secondary summaries, not the primary studies. Check each against its source before the final pitch.

1. Tufts CSDD site initiation benchmark (2018): [GlobeNewswire release](https://www.globenewswire.com/news-release/2018/03/07/1417625/0/en/first-comprehensive-clinical-site-initiation-benchmark-developed-by-tufts-center-for-the-study-of-drug-development-finds-study-startup-is-lengthy-and-inefficient.html)
2. Feasibility and site qualification benchmarks: [Applied Clinical Trials](https://www.appliedclinicaltrialsonline.com/view/benchmarking-the-investigative-site-qualification-process)
3. ASCO research statement on site feasibility assessments: [JCO Oncology Practice](https://ascopubs.org/doi/10.1200/OP.20.00821)
4. Tufts CSDD enrollment performance figures: [RAPS](https://www.raps.org/resource/study-clinical-trial-site-activation-enrollment.html), [Applied Clinical Trials](https://www.appliedclinicaltrialsonline.com/view/enrollment-performance-weighing-facts)
5. Feasibility study at Indian sites: [PMC3835964](https://pmc.ncbi.nlm.nih.gov/articles/PMC3835964)
6. Cost of a delay day (Smith, DiMasi and Getz, 2024): [Applied Clinical Trials summary](https://www.appliedclinicaltrialsonline.com/view/economics-clinical-trial-execution-pharma)
7. Lost-sales figure discussion: [Cyntegrity](https://cyntegrity.com/the-real-cost-of-delays-in-drug-development-and-the-role-of-rbqm-and-qbd/)
8. IQVIA Institute, Global R&D Trends 2025: [report PDF](https://makingpharmaindustry.it/wp-content/uploads/2025/03/iqvia-institute-rd-trends-2025-forweb.pdf)
9. PhRMA / TEConomy, industry-sponsored clinical trials (2025): [report PDF](https://cdn.aglty.io/phrma/fact-sheets/clinical-trials/TEConomy_PhRMA-_Biopharma-Industry-Sponsored-Clinical-Trials.2025-Report.Final_.pdf)
10. Recruitment metrics in industry Phase III trials, 2008 to 2019: [PLOS ONE](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0271819)
11. Phase III trials by company: [Towards Healthcare](https://www.towardshealthcare.com/key-insights/who-runs-most-phase-clinical-trials)
