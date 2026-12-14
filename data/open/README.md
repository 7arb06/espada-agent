# Open data used for testing the forecast

Contains public sector information licensed under the Open Government Licence v3.0
(https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

- Source: NHS Business Services Authority, *Finalised Secondary Care Medicines Data (SCMD) with indicative price*,
  https://opendata.nhsbsa.net/dataset/finalised-secondary-care-medicines-data-scmd-with-indicative-price
- Months: April 2025 to March 2026. Products: Adalimumab 40mg pen, Etanercept 50mg pen, Infliximab 100mg vials.
- `nhs_scmd_3_biologics.csv`: national monthly totals. `nhs_scmd_3_biologics_by_org.csv`: per hospital trust.
- Built by `tools/build_nhs_extract.py` from the official monthly files. No patient-level data exists in the source.
- This is UK hospital data. It tests the forecasting method; it does not describe Jordan.
