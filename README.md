# PSP Analytics Demo (Power BI)

A three-page Power BI report for a **Patient Support Program (PSP)**: the patient journey from referral to therapy start, reimbursement outcomes, financial support, therapy persistence and case manager workload.

> **All data is synthetic.** It was generated with `generate_psp_data.py` (2,000 patients, about 28,000 case manager contacts). No real patients, drugs, manufacturers or staff are included.

## Report pages

### 1. Program Overview
![Program Overview](screenshots/page1.png)

### 2. Access & Persistence
![Access & Persistence](screenshots/page2.png)

### 3. Case Manager Workload
![Case Manager Workload](screenshots/page3.png)

## Key findings (synthetic data)
- **Funnel:** 2,000 referrals led to 1,227 therapy starts (61%). The largest drop is between reimbursement decision and therapy start: about 450 patients receive a decision but never start.
- **Programs:** BreatheEasy Care converts best (66% of referrals start therapy); the rare disease program, RareBridge Access, is lowest (57%).
- **Coverage:** approval rates range from 83% for patients with both public and private coverage to 55% for patients with none.
- **Financial support:** among approved patients, copay support raises therapy starts from 79% to 87%. Among denied patients, a bridge supply doubles starts, from 31% to 61%.
- **Persistence:** after 12 months, BreatheEasy Care keeps about 54% of patients on therapy, against roughly 70% for the other programs.
- **Workload:** caseloads range from 49 to 324 patients per case manager, while contacts per patient stay steady at about 15. The West region has about 300 patients per case manager; Atlantic has about 55. Adherence check-ins are the largest activity, and monthly contact volume keeps rising.

## Data model (star schema)

| Table | Type | Grain |
|---|---|---|
| fact_patient_journey | Fact (accumulating snapshot) | One row per patient journey |
| fact_case_activity | Fact | One row per case manager contact |
| dim_patient | Dimension | Patient (age band, sex, province, payer type) |
| dim_program | Dimension | PSP program, drug, therapeutic area |
| dim_case_manager | Dimension | Case manager and region |
| dim_date | Dimension | Day (role-playing: referral date active, therapy start date via USERELATIONSHIP) |
| dim_month_offset | Disconnected | 0–12 months, for the persistence curve |

Eight one-to-many relationships with single-direction filtering; the therapy-start date relationship is inactive and switched on in DAX only where needed.

## Key measures
Funnel counts, Approval Rate %, Start Rate After Decision %, Referral to Start Conversion %, Median Days Referral to Therapy, Therapy Starts (by Start Date) using `USERELATIONSHIP`, Persistence % (month-offset cohort logic), Contacts per Patient, Avg Contact Minutes, and a data quality check for date sequence errors.

## Data quality notes
- **Date sequence check:** a measure counts journeys where enrolment or therapy start comes before referral. Result: 0.
- **Empty text vs. blank:** empty cells in the CSV loaded as empty text, not blanks, so `ISBLANK` counted every patient as having a reimbursement decision. The funnel showed it (the decision stage was as wide as referrals), and the measure was changed to test for `<> ""`.
- **Filter context:** in the reimbursement matrix, the decision count showed the same total on every row, because a `CALCULATE` filter on `reimbursement_status` replaced the row's own filter. Wrapping it in `KEEPFILTERS` fixed it.

## Privacy by design
Built the way a real PSP model would need to be under PHIPA / PIPEDA: patients are identified only by a surrogate ID, demographics are banded (age band, province), and client-facing views show aggregates only. Row-level security by program or manufacturer would be the next step.

## Reproduce
```
python generate_psp_data.py   # writes CSVs to ./data
```
Then open `PSP Demo-Final2.pbip` in Power BI Desktop (Windows), and point the data source at your local `data` folder if prompted.

## Tools
Python (pandas, NumPy), Power BI (Power Query, DAX), Git. AI tools were used to speed up the data generator and DAX drafting; all outputs were validated against the data.
