"""
Synthetic Patient Support Program (PSP) dataset generator.

All data is FAKE. No real patients, drugs, manufacturers or staff.
Creates a star schema for a Power BI demo:

  fact_patient_journey   one row per patient (accumulating snapshot of the PSP journey)
  fact_case_activity     one row per case manager contact (calls, emails, follow-ups)
  dim_patient            patient attributes (age band, sex, province, payer type)
  dim_program            PSP program / drug / therapeutic area
  dim_case_manager       case managers and region
  dim_date               calendar table
  dim_month_offset       0..12, used for persistence curves

Run:  python generate_psp_data.py
Output goes to ./data/
"""

import os
import numpy as np
import pandas as pd

SEED = 42
N_PATIENTS = 2000
START = pd.Timestamp("2025-01-01")
SNAPSHOT = pd.Timestamp("2026-11-30")   # "today" for the data
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

rng = np.random.default_rng(SEED)
os.makedirs(OUT, exist_ok=True)


def days(lo, hi, size=None):
    return rng.integers(lo, hi + 1, size=size)


# ---------------------------------------------------------------- dimensions
dim_program = pd.DataFrame({
    "program_id": ["P01", "P02", "P03", "P04"],
    "program_name": ["ClearPath Support", "MoveWell Connect", "BreatheEasy Care", "RareBridge Access"],
    "drug_name": ["Zentravex", "Orbiluma", "Pulmeria", "Raxoven"],
    "therapeutic_area": ["Dermatology", "Rheumatology", "Respiratory", "Rare Disease"],
    "manufacturer": ["Northwind Pharma", "Northwind Pharma", "Aurora Biologics", "Aurora Biologics"],
    "annual_therapy_cost": [24000, 31000, 18000, 210000],
})
prog_weights = [0.32, 0.30, 0.26, 0.12]
# Baseline approval odds differ by program (rare disease is harder to get reimbursed)
prog_approval_base = {"P01": 0.74, "P02": 0.70, "P03": 0.78, "P04": 0.55}

provinces = ["ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB"]
prov_weights = [0.39, 0.22, 0.14, 0.12, 0.04, 0.03, 0.03, 0.03]
region_of = {"ON": "Ontario", "QC": "Quebec", "BC": "West", "AB": "West", "MB": "West",
             "SK": "West", "NS": "Atlantic", "NB": "Atlantic"}

cm_names = ["Avery Chen", "Jordan Patel", "Sam Tremblay", "Riley Nguyen", "Morgan Roy",
            "Casey Singh", "Taylor Gagnon", "Jamie Wong", "Alex Martin", "Drew Leblanc"]
cm_regions = ["Ontario", "Ontario", "Quebec", "Ontario", "Quebec",
              "West", "Quebec", "West", "Atlantic", "Atlantic"]
dim_case_manager = pd.DataFrame({
    "case_manager_id": [f"CM{i:02d}" for i in range(1, 11)],
    "case_manager_name": cm_names,
    "region": cm_regions,
})

# ---------------------------------------------------------------- patients
pid = [f"PT{i:05d}" for i in range(1, N_PATIENTS + 1)]
province = rng.choice(provinces, N_PATIENTS, p=prov_weights)
payer = rng.choice(["Private", "Public", "Both", "None"], N_PATIENTS, p=[0.48, 0.30, 0.12, 0.10])
dim_patient = pd.DataFrame({
    "patient_id": pid,
    "age_band": rng.choice(["18-34", "35-49", "50-64", "65+"], N_PATIENTS, p=[0.18, 0.30, 0.31, 0.21]),
    "sex": rng.choice(["F", "M"], N_PATIENTS, p=[0.56, 0.44]),
    "province": province,
    "region": [region_of[p] for p in province],
    "payer_type": payer,
    "referral_source": rng.choice(["Specialist", "Clinic Nurse", "Pharmacy", "Self"], N_PATIENTS,
                                  p=[0.55, 0.25, 0.15, 0.05]),
})

# ---------------------------------------------------------------- journey
program = rng.choice(dim_program["program_id"], N_PATIENTS, p=prog_weights)

# Referral dates grow over time (program growth), up to the snapshot
span = (SNAPSHOT - START).days
u = rng.random(N_PATIENTS) ** 0.8          # skew towards later dates
referral = START + pd.to_timedelta((u * span).astype(int), unit="D")

# Case manager: pick one from the patient's region when possible
cm_by_region = dim_case_manager.groupby("region")["case_manager_id"].apply(list).to_dict()
case_manager = [rng.choice(cm_by_region[r]) for r in dim_patient["region"]]

rows = []
for i in range(N_PATIENTS):
    p, ref, prog, pay = pid[i], referral[i], program[i], payer[i]
    r = dict(patient_id=p, program_id=prog, case_manager_id=case_manager[i],
             referral_date=ref, enrolment_date=pd.NaT, bi_complete_date=pd.NaT,
             reimbursement_decision_date=pd.NaT, reimbursement_status=None,
             appealed=0, copay_support=0, bridge_supply=0,
             therapy_start_date=pd.NaT, discontinuation_date=pd.NaT,
             discontinuation_reason=None, current_stage=None)

    def done(stage):
        r["current_stage"] = stage
        rows.append(r)

    # 1) Enrolment (consent). ~8% never enrol.
    d = ref + pd.Timedelta(days=int(days(0, 6)))
    if rng.random() < 0.08 or d > SNAPSHOT:
        done("Referred"); continue
    r["enrolment_date"] = d

    # 2) Benefits investigation. ~3% lost.
    d = d + pd.Timedelta(days=int(days(2, 10)))
    if rng.random() < 0.03 or d > SNAPSHOT:
        done("Enrolled"); continue
    r["bi_complete_date"] = d

    # 3) Reimbursement decision
    d = d + pd.Timedelta(days=int(days(7, 35) if pay != "None" else days(10, 45)))
    if d > SNAPSHOT:
        done("Awaiting Reimbursement"); continue
    p_approve = prog_approval_base[prog] + {"Private": 0.06, "Both": 0.10, "Public": -0.04, "None": -0.30}[pay]
    approved = rng.random() < p_approve
    if not approved and rng.random() < 0.45:          # appeal
        r["appealed"] = 1
        d = d + pd.Timedelta(days=int(days(14, 45)))
        if d > SNAPSHOT:
            done("Awaiting Reimbursement"); continue
        approved = rng.random() < 0.55
    r["reimbursement_decision_date"] = d
    r["reimbursement_status"] = "Approved" if approved else "Denied"

    # 4) Financial support
    if approved:
        r["copay_support"] = int(rng.random() < (0.55 if pay in ("Private", "Both") else 0.30))
        p_start = 0.80 + (0.08 if r["copay_support"] else 0.0)
    else:
        r["bridge_supply"] = int(rng.random() < 0.40)   # temporary free drug while access is sorted
        p_start = 0.30 + (0.35 if r["bridge_supply"] else 0.0)

    # 5) Therapy start
    d = d + pd.Timedelta(days=int(days(3, 21)))
    if rng.random() > p_start or d > SNAPSHOT:
        done("Not Started" if d <= SNAPSHOT else "Awaiting Start"); continue
    r["therapy_start_date"] = d

    # 6) Persistence: exponential time-to-discontinuation (months), program-specific
    monthly_hazard = {"P01": 0.045, "P02": 0.035, "P03": 0.060, "P04": 0.020}[prog]
    if r["copay_support"]:
        monthly_hazard *= 0.7
    t_months = rng.exponential(1 / monthly_hazard)
    disc = d + pd.Timedelta(days=int(t_months * 30.4))
    if disc <= SNAPSHOT:
        r["discontinuation_date"] = disc
        r["discontinuation_reason"] = rng.choice(
            ["Side effects", "Lack of efficacy", "Cost / coverage lost", "Patient choice", "Lost to follow-up"],
            p=[0.30, 0.25, 0.18, 0.15, 0.12])
        done("Discontinued")
    else:
        done("On Therapy")

fact = pd.DataFrame(rows)

# Days-between columns (handy for reporting and validation)
fact["days_referral_to_enrolment"] = (fact["enrolment_date"] - fact["referral_date"]).dt.days
fact["days_enrolment_to_decision"] = (fact["reimbursement_decision_date"] - fact["enrolment_date"]).dt.days
fact["days_referral_to_therapy"] = (fact["therapy_start_date"] - fact["referral_date"]).dt.days
end = fact["discontinuation_date"].fillna(SNAPSHOT)
fact["days_on_therapy"] = np.where(fact["therapy_start_date"].notna(),
                                   (end - fact["therapy_start_date"]).dt.days, np.nan)

# ---------------------------------------------------------------- activities
act_rows = []
types = ["Outbound Call", "Inbound Call", "Email", "Fax to Clinic", "Adherence Check-in"]
for r in fact.itertuples(index=False):
    if pd.isna(r.enrolment_date):
        continue
    last = r.discontinuation_date if pd.notna(r.discontinuation_date) else SNAPSHOT
    span_d = max((last - r.enrolment_date).days, 1)
    n = int(min(3 + span_d / 30 * 1.2 + rng.poisson(2), 40))
    offs = np.sort(rng.integers(0, span_d + 1, n))
    for o in offs:
        on_tx = pd.notna(r.therapy_start_date) and r.enrolment_date + pd.Timedelta(days=int(o)) >= r.therapy_start_date
        t = rng.choice(types, p=[0.10, 0.10, 0.10, 0.05, 0.65] if on_tx else [0.40, 0.25, 0.20, 0.15, 0.0])
        act_rows.append((r.patient_id, r.case_manager_id, r.enrolment_date + pd.Timedelta(days=int(o)), t,
                         int(rng.integers(3, 31))))
fact_case_activity = pd.DataFrame(act_rows, columns=["patient_id", "case_manager_id", "activity_date",
                                                     "activity_type", "duration_min"])
fact_case_activity.insert(0, "activity_id", [f"A{i:06d}" for i in range(1, len(fact_case_activity) + 1)])

# ---------------------------------------------------------------- dates
dates = pd.date_range(START, SNAPSHOT, freq="D")
dim_date = pd.DataFrame({
    "date": dates,
    "year": dates.year,
    "quarter": "Q" + dates.quarter.astype(str),
    "month_num": dates.month,
    "month_name": dates.strftime("%b"),
    "year_month": dates.strftime("%Y-%m"),
    "week_start": (dates - pd.to_timedelta(dates.weekday, unit="D")),
})
dim_month_offset = pd.DataFrame({"month_offset": range(0, 13)})

# ---------------------------------------------------------------- save
date_cols = ["referral_date", "enrolment_date", "bi_complete_date", "reimbursement_decision_date",
             "therapy_start_date", "discontinuation_date"]
for c in date_cols:
    fact[c] = fact[c].dt.strftime("%Y-%m-%d")
fact_case_activity["activity_date"] = fact_case_activity["activity_date"].dt.strftime("%Y-%m-%d")
dim_date["date"] = dim_date["date"].dt.strftime("%Y-%m-%d")
dim_date["week_start"] = dim_date["week_start"].dt.strftime("%Y-%m-%d")

fact.to_csv(f"{OUT}/fact_patient_journey.csv", index=False)
fact_case_activity.to_csv(f"{OUT}/fact_case_activity.csv", index=False)
dim_patient.to_csv(f"{OUT}/dim_patient.csv", index=False)
dim_program.to_csv(f"{OUT}/dim_program.csv", index=False)
dim_case_manager.to_csv(f"{OUT}/dim_case_manager.csv", index=False)
dim_date.to_csv(f"{OUT}/dim_date.csv", index=False)
dim_month_offset.to_csv(f"{OUT}/dim_month_offset.csv", index=False)

print("Rows -> journey:", len(fact), "| activities:", len(fact_case_activity))
print(fact["current_stage"].value_counts().to_string())
