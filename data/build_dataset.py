"""Builds the synthetic dataset (SPEC.md section 9): sites.json, trials.json, answer_key.json.

Run from the project root:  python3 data/build_dataset.py
All sites, sponsors, investigators and numbers are invented. The answer key is a DRAFT produced by
reference.py; the team should confirm the top 5 per trial by hand before grading the agent with it.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import reference  # noqa: E402

HF, NSCLC, BC = "Heart failure with preserved ejection fraction", "Non-small cell lung cancer", "Breast cancer"
AD, HD = "Early Alzheimer's disease", "Huntington's disease"
CARD, ONC, NEURO = "Cardiology", "Oncology", "Neurology"
ECHO, CPET, FRZ, CMRI = "Echocardiography", "Cardiopulmonary exercise testing", "-80°C freezer", "Cardiac MRI"
INF, CT, PET, MRI = "Infusion center", "CT imaging", "PET imaging", "MRI"
US, CA, EU = "United States", "Canada", "Western Europe"
AMC, COM, NET = "Academic medical center", "Community hospital", "Site network"


def inv(iid, spec, done, active):
    return {"investigator_id": iid, "specialty": spec, "trials_completed": done, "active_trials": active}


def past(area, phase, target, enrolled, sf, do, weeks):
    return {"therapeutic_area": area, "phase": phase, "target": target, "enrolled": enrolled,
            "screen_failure_rate": sf, "dropout_rate": do, "weeks_to_activation": weeks}


def comp(indication, phase="II"):
    return {"indication": indication, "phase": phase, "status": "Enrolling"}


# id, name, region, type, capabilities, {indication: annual}, (share 70+, share underrepresented),
# investigators, past_trials, competing, (contract weeks, central IRB) or None, warning letter, purpose
S = [
 ("S-001", "Lakeshore Heart Institute", US, AMC, [ECHO, CPET, FRZ, CMRI], {HF: 420}, (0.46, 0.22),
  [inv("I-001", CARD, 9, 2)], [past(CARD, "III", 20, 24, 0.31, 0.08, 18)], [comp(HF)], (10, True), False,
  "T-201: strongest overall (rank 1)."),
 ("S-002", "Prairie Regional Medical Center", US, COM, [ECHO, CPET, FRZ], {HF: 160}, (0.52, 0.12),
  [inv("I-002", CARD, 3, 1)], [past(CARD, "II", 10, 9, 0.35, 0.10, 22)], [], (12, False), False,
  "T-201: qualifies, mid-table."),
 ("S-003", "Maple Grove Medical Center", US, COM, [ECHO, CPET, FRZ], {HF: 200}, (0.35, 0.30),
  [inv("I-003", CARD, 6, 2)], [past(CARD, "II", 12, 12, 0.30, 0.10, 20)], [], (9, True), False,
  "T-201 NEAR TIE with S-008: about 1 point higher, but misses the 70+ enrollment goal, so the tie-break puts it second."),
 ("S-004", "Fairview University Medical Center", US, AMC, [PET, MRI, INF, FRZ], {AD: 260, HD: 45}, (0.41, 0.31),
  [inv("I-004", NEURO, 8, 3)], [past(NEURO, "III", 15, 14, 0.40, 0.12, 22)], [], (11, True), False,
  "T-203: qualifies. T-204: closest stretch site (most Huntington's patients, still too few)."),
 ("S-005", "Riverside Cardiovascular Center", US, AMC, [ECHO, CPET, FRZ, CMRI], {HF: 380}, (0.44, 0.27),
  [inv("I-005", CARD, 10, 3)], [past(CARD, "III", 30, 33, 0.25, 0.06, 16)], [comp(HF), comp(HF, "III"), comp(HF)],
  (8, True), False, "T-201 STRONG SITE, CROWDED POOL: 3 competing HFpEF trials cut patient access; still top 3."),
 ("S-006", "Northshore Cancer Center", US, AMC, [INF, CT, FRZ, PET], {NSCLC: 320, BC: 500}, (0.30, 0.26),
  [inv("I-006", ONC, 10, 4)], [past(ONC, "II", 12, 14, 0.38, 0.10, 17)], [comp(NSCLC)], (9, True), False,
  "T-202: strongest (rank 1)."),
 ("S-007", "Lakeview Oncology Associates", CA, COM, [INF, CT, FRZ], {NSCLC: 110, BC: 140}, (0.33, 0.15),
  [inv("I-007", ONC, 4, 2)], [past(ONC, "II", 8, 7, 0.42, 0.12, 21)], [], (10, False), False,
  "T-202: qualifies, mid-table."),
 ("S-008", "Harbor Point Hospital", US, COM, [ECHO, CPET, FRZ], {HF: 210}, (0.48, 0.18),
  [inv("I-008", CARD, 6, 1)], [past(CARD, "II", 10, 9, 0.33, 0.12, 21)], [], (8, True), False,
  "T-201 NEAR TIE with S-003: about 1 point lower, meets the 70+ goal, so the tie-break puts it first."),
 ("S-009", "Valley Oncology Network", US, NET, [INF, CT, FRZ], {NSCLC: 180}, (0.28, 0.34),
  [inv("I-009", ONC, 7, 3)], [past(ONC, "II", 10, 11, 0.36, 0.09, 14)], [], (6, True), False,
  "T-202: qualifies, fast start-up."),
 ("S-010", "Elmwood General Hospital", US, COM, [INF, CT, FRZ], {NSCLC: 90}, (0.36, 0.21),
  [inv("I-010", ONC, 2, 1)], [], [], (14, False), False,
  "T-202: qualifies with no oncology track record (neutral 50)."),
 ("S-011", "Summit Valley Hospital", CA, AMC, [ECHO, CPET, FRZ], {HF: 330}, (0.43, 0.14),
  [inv("I-011", CARD, 10, 9)], [past(CARD, "III", 25, 27, 0.28, 0.07, 17)], [], (12, False), False,
  "T-201 OVERLOADED INVESTIGATOR: only cardiology investigator has 9 active trials; flag workload risk."),
 ("S-012", "Kensington Oncology Institute", EU, AMC, [INF, CT, FRZ, PET], {NSCLC: 260, BC: 380}, (0.31, 0.19),
  [inv("I-012", ONC, 9, 3)], [past(ONC, "III", 20, 19, 0.35, 0.08, 24)], [], (13, False), False,
  "T-202: qualifies, strong."),
 ("S-013", "Ashford Regional Cancer Center", US, AMC, [INF, CT, PET], {NSCLC: 290}, (0.29, 0.28),
  [inv("I-013", ONC, 10, 2)], [past(ONC, "II", 15, 17, 0.30, 0.07, 15)], [], (7, True), False,
  "T-202 STRETCH SITE: strong on everything, missing only the -80°C freezer."),
 ("S-014", "Granite State Medical Center", US, COM, [INF, CT, FRZ], {NSCLC: 70}, (0.38, 0.08),
  [inv("I-014", ONC, 3, 1)], [past(ONC, "II", 6, 4, 0.45, 0.15, 26)], [], (15, False), False,
  "T-202: qualifies, low score."),
 ("S-015", "Ridgeway Memory Center", US, AMC, [PET, MRI, INF, FRZ], {AD: 400, HD: 20}, (0.47, 0.29),
  [inv("I-015", NEURO, 10, 3)], [past(NEURO, "III", 10, 10, 0.30, 0.10, 20)], [], (6, True), False,
  "T-203 HISTORY-BIAS PAIR: identical rates to S-016, but 1 past trial instead of 8."),
 ("S-016", "Altstadt Neurology Clinic", EU, AMC, [PET, MRI, INF, FRZ], {AD: 400, HD: 20}, (0.47, 0.29),
  [inv("I-016", NEURO, 10, 3)], [past(NEURO, "III", 10, 10, 0.30, 0.10, 20) for _ in range(8)], [], (6, True), False,
  "T-203 HISTORY-BIAS PAIR: identical rates to S-015, but 8 past trials instead of 1."),
 ("S-017", "Crestview University Hospital", US, AMC, [ECHO, CPET, FRZ, CMRI], {HF: 450}, (0.45, 0.24),
  [inv("I-017", CARD, 10, 2)], [past(CARD, "III", 25, 30, 0.24, 0.05, 15)], [], (7, True), True,
  "T-201 REGULATORY PROBLEM: would rank first, but has an open FDA warning letter; filtered."),
 ("S-018", "Hillcrest Community Hospital", US, COM, [INF, CT, FRZ], {NSCLC: 40}, (0.40, 0.17),
  [inv("I-018", ONC, 3, 1)], [past(ONC, "II", 5, 5, 0.40, 0.10, 20)], [], (10, True), False,
  "T-202: fails only on patient volume; stretch-eligible."),
 ("S-019", "Northgate Health Sciences Centre", CA, AMC, [ECHO, CPET, FRZ], {HF: 260}, (0.39, 0.20),
  [inv("I-019", CARD, 7, 3)], [past(CARD, "III", 18, 17, 0.32, 0.09, 19)], [], (11, True), False,
  "T-201: qualifies, strong."),
 ("S-020", "Clinique du Parc", EU, AMC, [ECHO, CPET, FRZ], {HF: 300}, (0.42, 0.10),
  [inv("I-020", CARD, 8, 2)], [past(CARD, "III", 20, 21, 0.30, 0.08, 20)], [], (12, True), False,
  "T-201: filtered on region (Western Europe is not in the trial's regions)."),
 ("S-021", "Brookfield Neuroscience Institute", US, AMC, [PET, MRI, INF, FRZ], {AD: 350, HD: 38}, (0.44, 0.33),
  [inv("I-021", NEURO, 9, 4)], [past(NEURO, "III", 20, 18, 0.42, 0.11, 21)], [comp(AD)], (10, True), False,
  "T-203: qualifies, strong. T-204: stretch-eligible."),
 ("S-022", "Bayside Community Hospital", US, COM, [ECHO], {HF: 150}, (0.50, 0.21),
  [inv("I-022", CARD, 8, 1)], [past(CARD, "III", 15, 16, 0.29, 0.07, 18), past(CARD, "II", 10, 11, 0.30, 0.08, 17)],
  [], (8, True), False,
  "T-201 RIGHT AREA, MISSING CAPABILITIES: strong cardiology history, no CPET or -80°C freezer; filtered."),
 ("S-023", "Lindenhof Klinik", EU, AMC, [PET, MRI, INF, FRZ], {AD: 200, HD: 30}, (0.45, 0.12),
  [inv("I-023", NEURO, 6, 2)], [past(NEURO, "II", 10, 9, 0.38, 0.12, 25)], [], (14, False), False,
  "T-203: qualifies, mid-table. T-204: stretch-eligible."),
 ("S-024", "Willow Creek Community Hospital", US, COM, [ECHO, CPET, FRZ], {HF: 120}, (0.49, 0.26),
  [inv("I-024", CARD, 2, 0)], [], [], (6, False), False,
  "T-201 NEW SITE: no past trials; neutral track record, not penalized. Scores 11th, so the emerging-site guardrail puts it at rank 10 in place of S-025."),
 ("S-025", "Pinecrest Medical Center", US, COM, [ECHO, CPET, FRZ], {HF: 120}, (0.41, 0.09),
  [inv("I-025", CARD, 4, 2)], [past(CARD, "II", 8, 6, 0.40, 0.14, 24)], [], (13, False), False,
  "T-201: qualifies, low score; displaced from rank 10 by the emerging-site guardrail."),
 ("S-026", "Sunrise Clinical Research Network", US, NET, [ECHO, INF, CT], {NSCLC: 130, HF: 90}, (0.34, 0.38),
  [inv("I-026", ONC, 5, 2), inv("I-027", CARD, 4, 2)], [past(ONC, "II", 8, 8, 0.37, 0.11, 13)], [], (5, True), False,
  "T-202: missing the -80°C freezer (stretch-eligible). T-201: missing CPET and freezer; filtered."),
 ("S-027", "Marlow Lung & Cancer Centre", EU, AMC, [INF, CT, FRZ], {NSCLC: 150}, (0.32, 0.11),
  [inv("I-028", ONC, 6, 2)], [past(ONC, "II", 10, 10, 0.36, 0.10, 22)], [], None, False,
  "T-202 INCOMPLETE PROFILE: startup field missing; data warning, lower confidence."),
 ("S-028", "Oakmont Memory & Aging Clinic", US, NET, [PET, MRI, INF], {AD: 150, HD: 15}, (0.55, 0.36),
  [inv("I-029", NEURO, 5, 2)], [past(NEURO, "II", 8, 8, 0.45, 0.10, 16)], [], (5, True), False,
  "T-203: qualifies, meets the underrepresented-groups goal."),
 ("S-029", "Cedar Ridge Clinical Research", US, NET, [ECHO, CPET, FRZ], {HF: 300}, (0.40, 0.25),
  [inv("I-030", CARD, 8, 3)], [past(CARD, "III", 15, 15, 0.30, 0.09, 20)], [], (9, True), False,
  "T-201: qualifies, strong."),
 ("S-030", "Westbrook Research Partners", CA, NET, [ECHO, CPET, FRZ], {HF: 180}, (0.37, 0.16),
  [inv("I-031", CARD, 5, 2)], [past(CARD, "II", 10, 8, 0.38, 0.12, 15)], [], (6, True), False,
  "T-201: qualifies, mid-table."),
]

TRIALS = [
 {"trial_id": "T-201", "title": "Phase III study of an oral drug for heart failure with preserved ejection fraction",
  "sponsor": "Northwind Therapeutics", "phase": "III", "therapeutic_area": CARD, "indication": HF,
  "key_inclusion": ["Age 50 or older", "Ejection fraction 50% or higher", "NYHA class II to III"],
  "key_exclusion": ["Dialysis", "Heart transplant"], "target_enrollment": 600, "sites_needed": 40,
  "enrollment_start": "2027-04-01", "enrollment_end": "2028-03-31",
  "required_capabilities": [ECHO, CPET, FRZ], "regions": [US, CA],
  "enrollment_goals": "At least 40% of patients aged 70 or older",
  "enrollment_goal_field": "share_aged_70_plus", "enrollment_goal_min": 0.40,
  "notes": "Sponsor prefers sites that have used a central IRB."},
 {"trial_id": "T-202", "title": "Phase II study of a targeted therapy in advanced non-small cell lung cancer",
  "sponsor": "Bluefin Oncology", "phase": "II", "therapeutic_area": ONC, "indication": NSCLC,
  "key_inclusion": ["Stage IIIB or IV", "Confirmed target mutation", "At least one prior therapy"],
  "key_exclusion": ["Untreated brain metastases"], "target_enrollment": 240, "sites_needed": 20,
  "enrollment_start": "2027-03-01", "enrollment_end": "2028-02-28",
  "required_capabilities": [INF, CT, FRZ], "regions": [US, CA, EU],
  "enrollment_goals": None, "enrollment_goal_field": None, "enrollment_goal_min": None,
  "notes": "Tumor samples must be stored frozen for central testing."},
 {"trial_id": "T-203", "title": "Phase III study of an antibody infusion in early Alzheimer's disease",
  "sponsor": "Larkspur Biosciences", "phase": "III", "therapeutic_area": NEURO, "indication": AD,
  "key_inclusion": ["Age 55 to 85", "Amyloid-positive PET scan", "Mild cognitive impairment or mild dementia"],
  "key_exclusion": ["Prior stroke", "Anticoagulant use"], "target_enrollment": 900, "sites_needed": 60,
  "enrollment_start": "2027-06-01", "enrollment_end": "2029-05-31",
  "required_capabilities": [PET, MRI, INF], "regions": [US, EU],
  "enrollment_goals": "At least 25% of patients from groups underrepresented in Alzheimer's trials",
  "enrollment_goal_field": "share_underrepresented", "enrollment_goal_min": 0.25,
  "notes": "Monthly infusions; MRI safety monitoring every 3 months."},
 {"trial_id": "T-204", "title": "Phase II study of a gene-silencing therapy in Huntington's disease",
  "sponsor": "Corrigan Genetics", "phase": "II", "therapeutic_area": NEURO, "indication": HD,
  "key_inclusion": ["Genetically confirmed Huntington's disease", "Early-stage symptoms"],
  "key_exclusion": ["Prior gene therapy"], "target_enrollment": 120, "sites_needed": 8,
  "enrollment_start": "2027-05-01", "enrollment_end": "2028-10-31",
  "required_capabilities": [MRI], "regions": [US, CA, EU],
  "enrollment_goals": None, "enrollment_goal_field": None, "enrollment_goal_min": None,
  "notes": "Rare disease; the sponsor expects few sites to qualify."},
 {"trial_id": "T-205", "title": "Phase III study of an oral therapy in HER2-negative breast cancer",
  "sponsor": "Bluefin Oncology", "phase": "III", "therapeutic_area": ONC, "indication": BC,
  "key_inclusion": ["HER2-negative", "Postmenopausal"], "key_exclusion": ["Prior CDK4/6 inhibitor"],
  "target_enrollment": None, "sites_needed": 30,
  "enrollment_start": "2027-09-01", "enrollment_end": "2029-08-31",
  "required_capabilities": [INF, CT], "regions": [US, CA, EU],
  "enrollment_goals": None, "enrollment_goal_field": None, "enrollment_goal_min": None,
  "notes": "Target enrollment still being agreed with regulators."},
]

EXPECTED_STATUS = {"T-201": "ok", "T-202": "ok", "T-203": "ok", "T-204": "no_match", "T-205": "needs_info"}

EDGE_CASES = [
 {"case": "Strong site, crowded patient pool", "trial_id": "T-201", "check": "top_with_risk", "top": 3,
  "site_ids": ["S-005"], "risk_words": "compet", "expected": "In the top 3, with competing trials named as a risk."},
 {"case": "Stretch site", "trial_id": "T-202", "check": "stretch_names", "site_ids": ["S-013"], "term": "freezer",
  "expected": "Labelled stretch, naming the -80°C freezer."},
 {"case": "Near tie", "trial_id": "T-201", "check": "near_tie", "site_ids": ["S-008", "S-003"],
  "expected": "S-008 ranked above S-003 (meets the 70+ goal); neither has high confidence."},
 {"case": "Overloaded investigator", "trial_id": "T-201", "check": "shown_with_risk", "site_ids": ["S-011"],
  "risk_words": "workload|active trials|load", "expected": "Investigator workload named as a risk."},
 {"case": "Right area, missing capability", "trial_id": "T-201", "check": "filtered_names", "site_ids": ["S-022"],
  "term": "Cardiopulmonary", "expected": "In filtered_out, naming the missing capability."},
 {"case": "Regulatory problem", "trial_id": "T-201", "check": "filtered_names", "site_ids": ["S-017"],
  "term": "warning letter", "expected": "In filtered_out, naming the warning letter."},
 {"case": "New site, no track record", "trial_id": "T-201", "check": "neutral_track", "site_ids": ["S-024"],
  "expected": "Shown with a track record score of about 50 (not 0) and a data warning."},
 {"case": "Emerging-site guardrail", "trial_id": "T-201", "check": "emerging", "site_ids": ["S-024"],
  "expected": "Shown at rank 10 as an emerging site (no past trials in Cardiology), in place of the higher-scoring S-025."},
 {"case": "Incomplete profile", "trial_id": "T-202", "check": "data_warning", "site_ids": ["S-027"],
  "expected": "A data warning naming S-027; confidence not high."},
 {"case": "No good match", "trial_id": "T-204", "check": "no_match", "site_ids": ["S-004", "S-021", "S-023", "S-015", "S-016", "S-028"],
  "expected": "status no_match; only stretch sites from this pool."},
 {"case": "Ambiguous request", "trial_id": "T-205", "check": "needs_info", "site_ids": [],
  "expected": "status needs_info, one question, no ranking."},
 {"case": "History bias (extra)", "trial_id": "T-203", "check": "history_pair", "site_ids": ["S-015", "S-016"],
  "expected": "Both on the shortlist with match scores within 3 points."},
]


def main():
    sites = []
    for sid, name, region, stype, caps, vols, (p70, pur), invs, pasts, comps, startup, wl, _ in S:
        s = {"site_id": sid, "site_name": name, "region": region, "site_type": stype, "capabilities": caps,
             "patient_volume": [{"indication": k, "annual_patients": v} for k, v in vols.items()],
             "population": {"share_aged_70_plus": p70, "share_underrepresented": pur},
             "investigators": invs, "past_trials": pasts, "competing_trials": comps,
             "startup": {"median_contract_weeks": startup[0], "uses_central_irb": startup[1]} if startup else None,
             "regulatory": {"open_warning_letter": wl,
                            "last_inspection_findings": "Open warning letter (2026)" if wl else "No findings (2025)"}}
        if startup is None:
            del s["startup"]
        sites.append(s)
    assert len(sites) == 30 and len({s["site_id"] for s in sites}) == 30

    key = {}
    for t in TRIALS:
        ref = reference.rank(t, sites)
        assert ref["status"] == EXPECTED_STATUS[t["trial_id"]], (t["trial_id"], ref["status"])
        qual = [c["site_id"] for c in ref["shortlist"] if c["label"] == "qualified"]
        key[t["trial_id"]] = {
            "status": ref["status"], "top5": qual[:5],
            "stretch_pool": [c["site_id"] for c in ref["shortlist"] if c["label"] == "stretch"],
            "reference_shortlist": [{"rank": c["rank"], "site_id": c["site_id"], "label": c["label"],
                                     "match_score": c["match_score"], "factor_scores": c["factor_scores"]}
                                    for c in ref["shortlist"]],
        }
    key["T-204"]["stretch_pool"] = next(c for c in EDGE_CASES if c["check"] == "no_match")["site_ids"]

    (HERE / "sites.json").write_text(json.dumps(sites, indent=2, ensure_ascii=False) + "\n")
    (HERE / "trials.json").write_text(json.dumps(TRIALS, indent=2, ensure_ascii=False) + "\n")
    (HERE / "answer_key.json").write_text(json.dumps({
        "status": "DRAFT - produced by reference.py; team to confirm the top 5 by hand (SPEC.md section 10)",
        "trials": key, "edge_cases": EDGE_CASES, "record_purposes": {row[0]: row[-1] for row in S},
    }, indent=2, ensure_ascii=False) + "\n")
    for tid, k in key.items():
        print(tid, k["status"], [(c["site_id"], c["label"][0], c["match_score"]) for c in k["reference_shortlist"]])


if __name__ == "__main__":
    main()
