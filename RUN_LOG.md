# Run log

Test history for the process book (spec sections 10 and 13, stage 6). Model: `claude-haiku-5-5`, priced at $0.10 per million input tokens and $0.50 per million output tokens (Anthropic list price, November 2026).

## 2026-11-17: first live tests

### Round 1: medium effort (model default), 1 run per role

Ranking matched the answer key on all 5 roles. Three measures failed:

| Failure | Cause | Fix |
| --- | --- | --- |
| Evidence `"allocations: none listed"` flagged as an unknown project | Bug in the harness: a true statement about an empty allocations list was treated as an invented project | Harness accepts "none" or "empty" for an empty allocations list |
| Near tie (R-101): E-012 and E-019 both marked high confidence | The model's arithmetic was off: it scored E-019's skills at 66 instead of 78 and gave no credit for nice-to-have skills, so the pair came out 4 points apart instead of about 1 | Prompt: work out each number step by step, never estimate; a worked skills example; compare every pair of neighbouring scores before applying tie-breaks |
| Repair (R-102): E-027 jumped from rank 5 to rank 3 after an unrelated rejection | In the first run the model treated E-027's empty allocations list as missing and scored availability at 50; the re-run correctly scored 100 | Prompt: an empty `allocations` list means fully free; only a missing field means unknown |

### Round 2: medium effort, prompt fixes applied

The near tie passed, but new rule errors appeared elsewhere: Manager and Consultant were treated as one level apart (they are two) for E-013 and E-018, and E-027's empty allocations were again read as missing. The errors moved between runs, which points to the model applying rules inconsistently rather than to a gap in the prompt.

### Round 3: high effort

The first attempt crashed: at high effort the model's thinking used up the 16,000-token output limit before any answer was written. The runner now streams with a 64,000-token limit, and the harness records a crashed run as a failure instead of stopping.

With that fixed, **all 7 measures passed** on 1 run per role. Average cost rose from $0.0053 to $0.0074 per run. High effort is now the default.

### Round 4: full test, high effort, 5 runs per role (26 calls)

| Measure | Result |
| --- | --- |
| Top-3 overlap | PASS: all 5 roles, every run |
| Consistency | PASS: 5/5 on four roles, 4/5 on R-103 |
| Repair | PASS |
| Schema validity | PASS |
| Explanation accuracy | FAIL: 2 flags in 26 runs |
| Edge-case handling | FAIL: stretch case missed in 1 run |
| Constraint compliance | FAIL: 1 violation in 26 runs |

Cost: $0.188 in total, **$0.0072 per run** on average (14,304 input and 11,628 output tokens). Estimate for a 500-employee firm: about 160,000 input tokens and **$0.11 per run**. The prompt passes Haiku's 100,000-token threshold there, so the higher long-prompt rate applies. A pre-filter in code (drop anyone missing a required skill or more than one seniority level away) would cut most of that.

| Failure | Cause | Fix (round 5) |
| --- | --- | --- |
| R-103 run 5: E-018 (Consultant) labelled qualified for a Manager role | Seniority distance misjudged again, now 1 run in 5 | Prompt: number the levels 1 to 4 and subtract, with a worked example |
| R-102 run 3: date 2027-03-29 in E-005's card; the record says 2027-03-31 | The model wrote a date it worked out instead of copying it | Prompt: only write dates that appear in the data, copied exactly |
| R-104 run 1: "skills: Healthcare operations not listed" flagged | Harness bug: a true statement that a skill is absent was read as a wrong level | Harness accepts statements of absence |

## 2026-11-17: readability and pronouns

A demo review found two problems in the explanations:

- **Bare skill numbers** such as "Tableau 4" mean nothing to a reader who doesn't know the 1 to 4 scale. The page now has a "How to read a card" guide and spells levels out in the evidence ("Tableau 4 of 4 (expert)"). The prompt now asks for levels in words with the number, such as "expert Tableau (4/4)".
- **Gendered pronouns.** An explanation called E-003 "he". The data has no gender field, so the model inferred it from the first name, which spec section 8 forbids. The prompt now requires first names or "they", and the harness flags he, she, his, her, him and hers.

### Round 5: round 4 fixes plus readability and pronoun rules, 1 run per role

**All 7 measures passed**, with no gendered pronouns and no flagged dates. Skill levels now read as, for example, "expert Tableau (4/4)". One wording slip remained: E-012's card said "strong Stakeholder reporting (4/4)" where 4/4 is "expert". The number was right; the word was off. Not yet re-run with 5 runs per role. Cost: about $0.0075 per run (14,622 input and 12,490 output tokens).

### Round 6: full test on the round 5 prompt, 5 runs per role (26 calls)

**All 7 measures passed, with no failed cases.**

- Top 3 matched the answer key in all 25 matching runs; consistency was 5/5 on every role.
- No gendered pronouns, no dates outside the data, and no constraint violations.
- Skill-level wording: all 221 "word (n/4)" phrases used the right word for the number. The round 5 slip did not recur.
- One ordering wobble: R-102 run 1 ranked E-008 first, ahead of E-005 and E-006. It was the same top 3 set, so it passes the spec's measure, but the order within the top 3 is not fully stable.

Cost: $0.204 in total, **$0.0078 per run** (14,606 input and 12,767 output tokens). Estimate for a 500-employee firm: **$0.11 per run**.
