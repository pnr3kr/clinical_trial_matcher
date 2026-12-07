# Run log

Test history for the process book. Model: `claude-haiku-5-5` at high effort, priced at $0.10 per million input tokens and $0.50 per million output tokens (Anthropic list price, rising to $0.50 / $2.50 above 100k input tokens).

## 2026-12-06: build and mock tests

- `python3 harness.py --mock` (reference scorer in place of the model): every measure passes, with and without `--prefilter`. This checks the plumbing and the answer key, not the model.
- Web interface checked in mock mode: review panel, match, cards, sliders, select, reject and re-rank, business case calculator, the `T-204` no-match banner and the `T-205` needs-info question.
- Fixed while building the data: S-029 tied S-001 at the top of T-201 and won on the tie-break, which made the expected order unstable. S-029's start-up data was made slower.

## 2026-12-06: live tests

### Round 1: 1 run per trial plus the repair test (6 calls, $0.07)

Every ranking matched the answer key and every edge case passed. One measure failed:

| Failure | Cause | Fix |
| --- | --- | --- |
| T-202: S-007's risks named investigator I-010 | The model compared S-007's investigator with I-010, who works at S-010. Not invented, but confusing on a card about S-007 | Prompt: a card describes only its own site; never quote another site's investigators or numbers. Saying a site is within 3 points of a neighbour or won a tie-break is still allowed |

T-202 re-run after the fix: no flags.

Harness fix: when `--trials` leaves out T-201, the repair test is now reported as "not run" instead of FAIL.

### Round 2: full test, 5 runs per trial plus the repair test (26 calls)

| Measure | Result |
| --- | --- |
| Top-5 overlap (at least 4 of 5 on every trial) | PASS |
| Explanation accuracy (automated check: zero flags) | PASS |
| Edge-case handling (every case, every run) | PASS |
| Constraint compliance (no violations) | PASS |
| Consistency (same top 5 in at least 4 of 5 runs) | PASS |
| Repair (re-ranks correctly, change stated) | PASS |
| Schema validity (every run) | PASS |

- All 25 runs returned the answer key's top 5 in the same order. T-204 was `no_match` and T-205 was `needs_info` in all 5 runs.
- Repair: after S-001 was rejected, the rest moved up one rank in order, S-025 joined at rank 10, and every change was stated.
- Cost: about 18,100 input and 18,100 output tokens per run, 64 seconds and $0.011 per run, $0.28 for the whole test.
- Scale estimate: about $0.25 per run if all 1,000 sites of a large sponsor's database were sent, about $0.012 with the code pre-filter sending 50.

## 2026-12-07: emerging-site guardrail

New rule (pitch consequence scanning, bias toward large, well-known sites): an emerging site is a site with no past trials in the trial's therapeutic area. When any qualified emerging site exists, at least one must be on the shortlist; if none makes the top 10 on score, the best one takes the 10th qualified slot. Cards carry a new `emerging_site` field, and the interface shows an "Emerging site" badge with the disclaimer "limited trial history, potential match".

- Data: S-024 (no Cardiology history) now sees 120 instead of 240 heart failure patients a year, so it scores 45 and ranks 11th in T-201 on score alone. The guardrail puts it at rank 10 in place of S-025 (52).
- Checks added: an edge case (S-024 shown at rank 10 as an emerging site in T-201), a compliance check (no `ok` shortlist may omit every qualified emerging site), and validation that `emerging_site` matches the data.
- Mock harness: every measure passes, with and without `--prefilter`.

### Full live test, 5 runs per trial plus the repair test (26 calls)

All 7 measures passed, and the new edge case passed in all 5 T-201 runs: S-024 at rank 10 with the emerging-site note. Repair: after S-001 was rejected, ten qualified sites remained, so S-025 returned at rank 9 and S-024 stayed at rank 10 on score, as the rule expects.

Cost: about 18,600 input and 17,700 output tokens, 64 seconds and $0.0107 per run; $0.28 for the whole test. About $0.25 per run at 1,000 sites, $0.0115 pre-filtered to 50.
