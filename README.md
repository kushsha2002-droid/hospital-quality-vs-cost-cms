# Hospital Quality vs. Cost: Does Higher Medicare Spending Buy Fewer Readmissions?

**Business question.** Medicare pays very different amounts per patient episode depending on the hospital. If a hospital costs more, do its patients at least come back less often?

**Finding.** No. Across 2,851 U.S. hospitals, higher spending per beneficiary goes with *more* 30-day readmissions, slightly *higher* death rates, and no difference in patient safety. Nothing in the data shows the extra spending buying better outcomes.

| Spending quartile (MSPB) | Avg spending index | Avg readmission rate |
|---|---|---|
| Q1 lowest | 0.89 | 15.7% |
| Q2 | 0.97 | 16.1% |
| Q3 | 1.01 | 16.3% |
| Q4 highest | 1.10 | 16.6% |

- Spearman correlation 0.29 (95% bootstrap CI 0.26 to 0.33).
- Each +0.10 in the spending index goes with about **+0.35 points** of readmission rate. With state fixed effects (comparing hospitals inside the same state) it is still **+0.22 points** (95% CI 0.16 to 0.28).
- Same-type comparison: all 2,851 hospitals are general acute care hospitals (the spending file only has scores for those), so there is no mix of hospital types. Splitting by ownership, the link is positive in every group: for-profit 0.33, non-profit 0.28, government 0.16. Controlling for state and ownership together, +0.10 in spending goes with **+0.20 points** (95% CI 0.14 to 0.26).
- CMS overall star rating (2,590 hospitals rated) tells the same story: 5-star hospitals average a 0.96 spending index and 15.4% readmissions; 1-star hospitals average 1.04 and 17.2%. Higher-rated hospitals cost less, not more.
- **Mortality:** hospital-wide 30-day death rate also rises with spending (correlation 0.13, 95% CI 0.09 to 0.16, 2,847 hospitals). Controlling for state and ownership, +0.10 in spending goes with +0.09 points of death rate (CI 0.06 to 0.12). By condition, heart attack, pneumonia, stroke, COPD and CABG deaths rise slightly with spending. **Heart failure is the exception**: higher-spending hospitals have slightly lower heart-failure death rates (correlation -0.07). See `outputs/mortality_condition_correlations.csv`.
- **Patient safety:** the CMS PSI 90 composite shows no link to spending (correlation 0.00, 95% CI -0.04 to 0.03). Within states and ownership groups there is a very small positive link (+0.009 index points per +0.10 spending), which I read as no practical benefit.
- 469 of 2,847 hospitals are above the median on spending, readmissions and deaths at once.
- 771 hospitals sit above the median on both cost and readmissions; 952 sit below the median on both. The list is in `outputs/high_cost_high_readmit_hospitals.csv`.
- The direction is the same for every condition-specific readmission measure. It is statistically clear for pneumonia, heart attack, heart failure, COPD and CABG (correlations 0.08 to 0.16, strongest for pneumonia and heart attack) and not significant for hip/knee replacement. See `outputs/condition_correlations.csv`.
- State view (states with 15+ hospitals): lowest spending Oregon, Minnesota and Wisconsin; highest New Jersey, Nevada and Louisiana.

![scatter](outputs/scatter_cost_vs_readmissions.png)

![three outcomes](outputs/spending_vs_three_outcomes.png)

**Live dashboard:** https://kushsha2002-droid.github.io/hospital-quality-vs-cost-cms/ (or open `docs/index.html` locally) (switch between readmissions, deaths and safety; filter by state and ownership; search a hospital). It runs offline and works on GitHub Pages.

## Data
Public CMS Care Compare files from the Provider Data Catalog (data.cms.gov):
- *Unplanned Hospital Visits – Hospital*: hospital-wide all-cause readmission (`Hybrid_HWR`, Jul 2024 to Jun 2025) plus condition-specific readmission measures.
- *Medicare Spending Per Beneficiary – Hospital* (`MSPB-1`, calendar 2024). 1.00 is the national median hospital.
- *Complications and Deaths – Hospital*: hospital-wide 30-day mortality (`Hybrid_HWM`, Jul 2024 to Jun 2025), condition-specific death rates and the patient safety composite (`PSI_90`, Jul 2023 to Jun 2025).
- *Hospital General Information*: hospital type, ownership and the 1 to 5 star overall rating.

The raw CSVs are not stored here because of size (about 40 MB combined). See `raw/README.md` for the four downloads and pass the paths to the script.

## How it works
1. `src/analysis.py` loads both files into SQLite and runs `sql/01_build.sql` (join on Facility ID, convert "Not Available" to NULL, quartiles and state scorecard in SQL).
2. SQL also adds hospital type, ownership group and star rating from the General Information file.
3. Python adds the statistics (Spearman with bootstrap CI, OLS with robust errors, state fixed effects, discharge-weighted version) and the charts.
4. `src/build_dashboard.py` writes the interactive dashboard.

```bash
pip install pandas scipy statsmodels matplotlib
python src/analysis.py Unplanned_Hospital_Visits-Hospital.csv Medicare_Hospital_Spending_Per_Patient-Hospital.csv Hospital_General_Information.csv Complications_and_Deaths-Hospital.csv
python src/build_dashboard.py
```

## Data quality notes
- 4,787 hospitals report a readmission row and 4,623 report spending. 4,308 and 2,856 have a numeric score, and **2,851 have both**. The rest are "Not Available" or have too few cases, so they are excluded. All 2,851 are general acute care hospitals. Critical access hospitals, psychiatric, children's and other specialty hospitals do not appear because the spending file has no score for them.
- Hospital-wide mortality has a numeric score for 2,847 of the 2,851 joined hospitals and the safety composite for 2,709; each analysis uses the hospitals that have that measure.
- Facility ID is unique in the joined set, and the final table has no missing values.

## Limits
- This is an association, not proof that spending causes readmissions. CMS risk-adjusts both measures, but hospitals still differ in patient mix, services and region.
- Ownership and state are controlled for; teaching status and patient income are not in these files.
- Quartile averages are shown to one decimal because several hospitals tie on the spending score.

See `RECOMMENDATION.md` for what a payer or hospital system could do with this.
