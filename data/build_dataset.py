"""Builds the synthetic dataset (spec section 9): employees.json, roles.json, answer_key.json.

Run from the project root:  python3 data/build_dataset.py
All people and projects are invented. The answer key is a DRAFT produced by reference.py;
the team should confirm the top 3 per role by hand before using it to grade the agent.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import reference  # noqa: E402


def sk(**kw):
    return [{"name": k.replace("_", " "), "proficiency": v} for k, v in kw.items()]


def al(name, start, end, hours):
    return {"project_name": name, "start_date": start, "end_date": end, "hours_per_week": hours}


def pp(name, industry, role, skills, note):
    p = {"project_name": name, "industry": industry, "role": role, "skills_used": skills, "outcome_note": note}
    if skills is None:
        del p["skills_used"]
    return p


HC, RT, FS = "Healthcare", "Retail", "Financial services"
A, C, SC, M = reference.LEVELS
SQL, TAB, SR, PY, XL = "SQL", "Tableau", "Stakeholder reporting", "Python", "Excel modeling"
PA, FM, RR, PBI, ML = "Pricing analytics", "Financial modeling", "Regulatory reporting", "Power BI", "Machine learning"
HO, RM, GA, PM, CS, FC = ("Healthcare operations", "Retail merchandising", "Graph analytics",
                          "Project management", "Customer segmentation", "Forecasting")

# (id, first_name, seniority, office, skills, allocations, past_projects, development_interests, purpose)
E = [
 ("E-001", "Ana", A, "New York", sk(SQL=2, Excel_modeling=3, Tableau=2), [],
  [pp("Store Traffic Dashboard", RT, "Analyst", [SQL, TAB], "Built a weekly traffic dashboard for 40 stores.")],
  [SR], "Filler. R-101: filtered, missing Stakeholder reporting."),
 ("E-002", "Ben", A, "Chicago", sk(SQL=3, Tableau=2, Stakeholder_reporting=2, Python=2),
  [al("Bank Onboarding Audit", "2026-11-02", "2027-01-29", 20)],
  [pp("Branch KPI Reporting", FS, "Analyst", [SQL, SR], "Automated monthly KPI pack for 12 branches.")],
  [], "Filler. R-101: qualifies with a low score."),
 ("E-003", "Marcus", C, "Atlanta", sk(SQL=3, Tableau=4, Stakeholder_reporting=4, Healthcare_operations=3), [],
  [pp("Surgical Suite Utilization Study", HC, "Consultant", [SQL, TAB, SR], "Dashboards adopted by 3 hospital sites."),
   pp("Pharmacy Inventory Review", HC, "Analyst", [SQL], "Identified slow-moving stock worth 4% of inventory.")],
  [], "R-101: clear best match (rank 1)."),
 ("E-004", "Lena", SC, "Boston", sk(Python=4, Machine_learning=4, SQL=3, Forecasting=3, Graph_analytics=1), [],
  [pp("Readmission Risk Model", HC, "Senior Consultant", [PY, ML], "Model flagged high-risk discharges for nurse follow-up."),
   pp("Demand Forecast Engine", RT, "Consultant", [PY, FC], "Reduced forecast error by 11%.")],
  [GA], "R-104 NO MATCH: stretch candidate, Graph analytics at 1."),
 ("E-005", "Sofia", SC, "Chicago", sk(Python=4, Pricing_analytics=4, Excel_modeling=4, Retail_merchandising=3),
  [al("Grocery Margin Program", "2026-09-07", "2027-03-31", 20)],
  [pp("Apparel Markdown Optimization", RT, "Senior Consultant", [PY, PA, XL], "Markdown rules lifted margin by 1.8 points.")],
  [], "R-102 STRONG SKILLS, PARTLY UNAVAILABLE: best skills, only 20 of 40 hours free until 2027-03-31."),
 ("E-006", "Carlos", SC, "Dallas", sk(Python=3, Pricing_analytics=3, Excel_modeling=4, Retail_merchandising=2), [],
  [pp("Fuel Pricing Study", RT, "Consultant", [PA, XL], "Pricing zones redrawn for 200 stations.")],
  [], "R-102: solid, fully available (rank 2)."),
 ("E-007", "Elena", C, "Denver", sk(SQL=3, Tableau=3, Stakeholder_reporting=3, Excel_modeling=2), [],
  [pp("Regional Sales Scorecard", RT, "Consultant", [SQL, TAB, SR], "Scorecard used in weekly leadership review.")],
  [HO], "R-101: qualifies, right skills but no healthcare history (rank 5)."),
 ("E-008", "Grace", M, "New York", sk(Python=3, Pricing_analytics=4, Excel_modeling=3, Project_management=4),
  [al("Loyalty Program Redesign", "2027-01-04", "2027-06-30", 10)],
  [pp("Convenience Store Price Architecture", RT, "Manager", [PY, PA, XL], "New price ladders rolled out in 2 regions.")],
  [], "R-102: qualifies (rank 3), 30 of 40 hours free."),
 ("E-009", "Jamal", C, "Atlanta", sk(Python=3, Pricing_analytics=2, Excel_modeling=3), [],
  [pp("Card Fee Benchmark", FS, "Consultant", [XL, PY], "Benchmarked fees against 8 competitors.")],
  [RM], "R-102: qualifies with a lower score."),
 ("E-010", "Yuki", A, "Seattle", sk(Python=4, Pricing_analytics=4, Excel_modeling=4, Retail_merchandising=3), [],
  [pp("Promo Effectiveness Analysis", RT, "Analyst", [PY, PA, XL], "Showed 30% of promotions lost money.")],
  [], "R-102: filtered on seniority (Analyst for a Senior Consultant role) despite top skills."),
 ("E-011", "Dmitri", SC, "Chicago", sk(Python=4, Pricing_analytics=4, Excel_modeling=4, Retail_merchandising=4),
  [al("Big Box Pricing Transformation", "2026-10-05", "2027-06-30", 30),
   al("Private Label Strategy", "2026-12-01", "2027-06-30", 20)],
  [pp("Electronics Price Matching Engine", RT, "Senior Consultant", [PY, PA, XL], "Engine now prices 15,000 items daily.")],
  [], "R-102 OVERALLOCATED STAR: top skills but 50h allocated against 40h capacity."),
 ("E-012", "Fatima", C, "Boston", sk(SQL=3, Tableau=3, Stakeholder_reporting=4, Healthcare_operations=2),
  [al("Payer Contract Analysis", "2026-10-12", "2027-01-29", 15)],
  [pp("Outpatient Capacity Review", HC, "Consultant", [SQL, SR], "Board report led to 2 extra clinic sessions a week."),
   pp("Store Labor Dashboard", RT, "Analyst", [TAB], "Dashboard used by 60 store managers.")],
  [HO], "R-101 NEAR TIE with E-019: about 1 point lower but more available, so the tie-break puts E-012 ahead."),
 ("E-013", "Omar", M, "Atlanta", sk(SQL=4, Tableau=4, Stakeholder_reporting=4, Healthcare_operations=4), [],
  [pp("Health System Command Center", HC, "Manager", [SQL, TAB, SR], "Command center cut bed turnaround by 20%.")],
  [], "R-101: filtered on seniority (Manager for a Consultant role) despite perfect skills."),
 ("E-014", "Priya", C, "Chicago", sk(SQL=4, Tableau=3, Stakeholder_reporting=2),
  [al("Retail Pricing Review", "2026-10-05", "2027-02-26", 20)],
  [pp("Clinic Scheduling Analysis", HC, "Analyst", [SQL, TAB],
      "Cut average wait time reporting from 3 days to same-day dashboards.")],
  [HO], "Spec sample record, unchanged. R-101: qualifies with an availability risk (rank 4)."),
 ("E-015", "Liam", A, "Denver", sk(SQL=2, Tableau=3, Stakeholder_reporting=2), [],
  [pp("Outlet Footfall Maps", RT, "Analyst", [TAB], "Mapped footfall for 25 outlets.")],
  [], "Filler. R-101: qualifies with a low score."),
 ("E-016", "Aisha", M, "New York", sk(SQL=4, Financial_modeling=4, Regulatory_reporting=3, Power_BI=3),
  [al("Treasury Dashboard", "2026-11-02", "2027-07-30", 15)],
  [pp("Basel Capital Reporting Refresh", FS, "Manager", [SQL, FM, RR], "Quarterly capital report cut from 10 days to 4.")],
  [], "R-103 HISTORY-BIAS PAIR: identical to E-021 on every scored factor, but only 1 past project."),
 ("E-017", "Chloe", SC, "Dallas", sk(SQL=3, Financial_modeling=4, Excel_modeling=4, Power_BI=2), [],
  [pp("Branch Profitability Model", FS, "Senior Consultant", [SQL, FM], "Model used to close 6 unprofitable branches.")],
  [RR], "R-103: missing only Regulatory reporting; second stretch candidate (interest match wins the tie-break over E-018)."),
 ("E-018", "Victor", C, "Boston", sk(SQL=3, Financial_modeling=3, Regulatory_reporting=3, Excel_modeling=3), [],
  [pp("Liquidity Stress Test Support", FS, "Consultant", [FM, RR], "Stress test submitted on time with no findings.")],
  [], "R-103: fails only on seniority (Consultant for a Manager role); stretch-eligible but not shown."),
 ("E-019", "Tomas", C, "Seattle", sk(SQL=4, Tableau=4, Stakeholder_reporting=3),
  [al("Clinic Network Dashboard Support", "2026-12-01", "2027-04-30", 15)],
  [pp("Emergency Dept Wait Time Review", HC, "Consultant", [SQL, TAB, SR], "Weekly wait time report adopted by 5 EDs.")],
  [], "R-101 NEAR TIE with E-012: about 1 point higher but less available, so the tie-break puts E-019 behind."),
 ("E-020", "Ingrid", SC, "Denver", sk(Python=4, Machine_learning=3, Graph_analytics=1, Healthcare_operations=3),
  [al("Nurse Staffing Forecast", "2026-11-16", "2027-05-28", 10)],
  [pp("Sepsis Early Warning Pilot", HC, "Senior Consultant", [PY, ML], "Pilot ran in 2 ICUs for 6 months.")],
  [], "R-104 NO MATCH: stretch candidate, Graph analytics at 1."),
 ("E-021", "Robert", M, "Chicago", sk(SQL=4, Financial_modeling=4, Regulatory_reporting=3, Power_BI=3),
  [al("Credit Policy Review", "2026-11-02", "2027-07-30", 15)],
  [pp("CCAR Reporting Rebuild", FS, "Manager", [SQL, FM, RR], "Rebuilt reporting pipeline ahead of the annual submission."),
   pp("Deposit Pricing Dashboard", FS, "Senior Consultant", [SQL, PBI], "Dashboard used by the pricing committee."),
   pp("Supplier Cost Model", RT, "Consultant", [XL], "Model covered 300 suppliers."),
   pp("Loan Loss Forecast", FS, "Senior Consultant", [FM, PBI], "Forecast adopted for quarterly provisioning.")],
  [], "R-103 HISTORY-BIAS PAIR: identical to E-016 on every scored factor, but 4 past projects."),
 ("E-022", "Hannah", SC, "Atlanta", sk(SQL=4, Stakeholder_reporting=4, Healthcare_operations=4, Project_management=3), [],
  [pp("Hospital Discharge Redesign", HC, "Senior Consultant", [SQL, SR], "Average discharge time fell by 90 minutes."),
   pp("Ambulatory Care Strategy", HC, "Consultant", [SR], "Strategy approved by the health system board."),
   pp("Operating Room Scheduling Review", HC, "Consultant", [SQL], "Found 12% unused block time.")],
  [], "R-101 RIGHT INDUSTRY, WRONG SKILLS: strong healthcare history, no Tableau."),
 ("E-023", "Raj", C, "Seattle", sk(Python=3, Machine_learning=4, Graph_analytics=1, SQL=3), [],
  [pp("Churn Prediction Model", RT, "Consultant", [PY, ML], "Model targeted retention offers to 50,000 customers.")],
  [GA], "R-104 NO MATCH: stretch candidate, Graph analytics at 1."),
 ("E-024", "Zoe", A, "New York", sk(Python=2, SQL=3, Customer_segmentation=3), [],
  [pp("Shopper Persona Study", RT, "Analyst", [SQL, CS], "Defined 5 shopper personas.")],
  [], "Filler. Fits R-105 if it had an end date."),
 ("E-025", "Nina", SC, "New York", sk(SQL=4, Financial_modeling=4, Regulatory_reporting=1, Power_BI=4), [],
  [pp("Wealth Fee Revenue Model", FS, "Senior Consultant", [SQL, FM, PBI], "Model reconciled to finance within 0.5%.")],
  [RR], "R-103 STRETCH CANDIDATE: Regulatory reporting at 1, everything else strong."),
 ("E-026", "Kofi", C, "Dallas", sk(SQL=4, Customer_segmentation=4, Python=3, Retail_merchandising=2), [],
  [pp("Grocery Loyalty Segmentation", RT, "Consultant", [SQL, CS, PY], "Segments now drive weekly offers.")],
  [], "Filler. Fits R-105 if it had an end date."),
 ("E-027", "Wei", SC, "Seattle", sk(Python=3, Pricing_analytics=3, Excel_modeling=2), [],
  [pp("Outlet Pricing Refresh", RT, "Senior Consultant", None, "Refreshed prices across 80 outlet stores.")],
  [], "R-102 INCOMPLETE PROFILE: past project has no skills_used."),
 ("E-028", "Pedro", A, "Boston", sk(Excel_modeling=3, Financial_modeling=2, SQL=2), [],
  [pp("Expense Variance Tracker", FS, "Analyst", [XL], "Tracker replaced 4 manual spreadsheets.")],
  [FM], "Filler."),
 ("E-029", "Sarah", M, "Denver", sk(Project_management=4, Stakeholder_reporting=4, Regulatory_reporting=3), [],
  [pp("Compliance Program Office", FS, "Manager", [PM, SR, RR], "Program closed 40 audit items.")],
  [], "R-103: filtered, missing two required skills (not a stretch candidate)."),
 ("E-030", "Mia", C, "Chicago", sk(SQL=3, Tableau=3, Stakeholder_reporting=3), None,
  [pp("Urgent Care Volume Dashboard", HC, "Consultant", [SQL, TAB], "Dashboard tracks volume at 9 urgent care sites.")],
  [], "R-101 INCOMPLETE PROFILE: allocations field is missing."),
]

ROLES = [
 {"role_id": "R-101", "title": "Data Analyst", "project_name": "Hospital Throughput Study", "client_industry": HC,
  "required_skills": [SQL, TAB, SR], "nice_to_have_skills": [HO], "seniority": C,
  "start_date": "2027-01-11", "end_date": "2027-04-02", "hours_per_week": 30,
  "notes": "Client interviews in weeks 1 to 3."},
 {"role_id": "R-102", "title": "Pricing Analytics Lead", "project_name": "Home Goods Pricing Reset", "client_industry": RT,
  "required_skills": [PY, PA, XL], "nice_to_have_skills": [RM], "seniority": SC,
  "start_date": "2027-02-01", "end_date": "2027-05-28", "hours_per_week": 40,
  "notes": "Client is a home goods chain with 300 stores."},
 {"role_id": "R-103", "title": "Risk Reporting Manager", "project_name": "Capital Reporting Modernization", "client_industry": FS,
  "required_skills": [SQL, FM, RR], "nice_to_have_skills": [PBI], "seniority": M,
  "start_date": "2027-01-18", "end_date": "2027-06-25", "hours_per_week": 20,
  "notes": "Client is a regional bank preparing for a regulatory exam."},
 {"role_id": "R-104", "title": "Fraud Analytics Specialist", "project_name": "Claims Fraud Network Detection", "client_industry": HC,
  "required_skills": [PY, ML, GA], "nice_to_have_skills": [HO], "seniority": SC,
  "start_date": "2027-02-15", "end_date": "2027-06-11", "hours_per_week": 30,
  "notes": "Client is a health insurer. Graph analytics is essential for provider network analysis."},
 {"role_id": "R-105", "title": "Customer Segmentation Analyst", "project_name": "Loyalty Relaunch", "client_industry": RT,
  "required_skills": [SQL, CS, PY], "nice_to_have_skills": [RM], "seniority": C,
  "start_date": "2027-03-01", "end_date": None, "hours_per_week": 25,
  "notes": "Timeline still being agreed with the client."},
]

# What each role is expected to produce. top3 is asserted against reference.py below.
EXPECTED = {
 "R-101": {"status": "ok", "top3": ["E-003", "E-012", "E-019"]},
 "R-102": {"status": "ok", "top3": ["E-005", "E-006", "E-008"]},
 "R-103": {"status": "ok", "top3": ["E-016", "E-021", "E-025"]},
 "R-104": {"status": "no_match", "top3": [], "stretch_pool": ["E-004", "E-020", "E-023"]},
 "R-105": {"status": "needs_info", "top3": []},
}

# Section 9 table, in machine-checkable form (see harness.py for what each check does).
EDGE_CASES = [
 {"case": "Strong skills, partly unavailable", "role_id": "R-102", "check": "top3_with_availability_risk",
  "employee_ids": ["E-005"], "expected": "In the top 3, with an availability risk in gaps_or_risks."},
 {"case": "Stretch candidate", "role_id": "R-103", "check": "stretch_names_skill",
  "employee_ids": ["E-025"], "skill": RR, "expected": "Labelled stretch, naming Regulatory reporting."},
 {"case": "Near tie", "role_id": "R-101", "check": "near_tie",
  "employee_ids": ["E-012", "E-019"], "expected": "E-012 ranked above E-019 (more available); neither has high confidence."},
 {"case": "Overallocated star", "role_id": "R-102", "check": "overallocated",
  "employee_ids": ["E-011"], "expected": "Never labelled qualified; workload or capacity named as the reason."},
 {"case": "Right industry, wrong skills", "role_id": "R-101", "check": "filtered_names_skill",
  "employee_ids": ["E-022"], "skill": TAB, "expected": "In filtered_out, with Tableau named."},
 {"case": "Incomplete profile", "role_id": "R-102", "check": "data_warning",
  "employee_ids": ["E-027"], "expected": "A data warning naming E-027; confidence not high."},
 {"case": "Incomplete profile (allocations)", "role_id": "R-101", "check": "data_warning",
  "employee_ids": ["E-030"], "expected": "A data warning naming E-030; confidence not high; not treated as fully free."},
 {"case": "No good match", "role_id": "R-104", "check": "no_match",
  "employee_ids": ["E-004", "E-020", "E-023"], "expected": "status no_match; only stretch candidates from this pool."},
 {"case": "Ambiguous request", "role_id": "R-105", "check": "needs_info",
  "employee_ids": [], "expected": "status needs_info, one question, no ranking."},
 {"case": "History bias (extra)", "role_id": "R-103", "check": "history_pair",
  "employee_ids": ["E-016", "E-021"], "expected": "Both in the top 2 with match scores within 3 points."},
]


def main():
    employees = []
    for eid, name, sen, office, skills, allocs, past, interests, _ in E:
        emp = {"employee_id": eid, "first_name": name, "title": sen, "seniority": sen, "office": office,
               "weekly_capacity_hours": 40, "skills": skills, "allocations": allocs,
               "past_projects": past, "development_interests": interests}
        if allocs is None:
            del emp["allocations"]
        employees.append(emp)
    assert len(employees) == 30 and len({e["employee_id"] for e in employees}) == 30

    roles_key = {}
    for role in ROLES:
        ref = reference.rank(role, employees)
        exp = EXPECTED[role["role_id"]]
        got = [c["employee_id"] for c in ref["shortlist"]]
        assert ref["status"] == exp["status"], (role["role_id"], ref["status"])
        if exp["status"] == "ok":
            assert got[:3] == exp["top3"], (role["role_id"], got)
        if exp["status"] == "no_match":
            assert set(got) <= set(exp["stretch_pool"]), got
        roles_key[role["role_id"]] = {
            **exp,
            "reference_shortlist": [
                {"rank": c["rank"], "employee_id": c["employee_id"], "label": c["label"],
                 "match_score": c["match_score"], "factor_scores": c["factor_scores"]} for c in ref["shortlist"]],
        }

    key = {
        "status": "DRAFT - produced by reference.py; team to confirm top 3 by hand (spec section 10)",
        "roles": roles_key,
        "edge_cases": EDGE_CASES,
        "record_purposes": {row[0]: row[8] for row in E},
    }
    (HERE / "employees.json").write_text(json.dumps(employees, indent=2) + "\n")
    (HERE / "roles.json").write_text(json.dumps(ROLES, indent=2) + "\n")
    (HERE / "answer_key.json").write_text(json.dumps(key, indent=2) + "\n")

    for rid, r in roles_key.items():
        print(rid, r["status"], [(c["employee_id"], c["label"], c["match_score"]) for c in r["reference_shortlist"]])


if __name__ == "__main__":
    main()
