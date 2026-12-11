-- Hospital-wide readmission (Hybrid HWR) joined to Medicare spending per beneficiary (MSPB)
DROP TABLE IF EXISTS hospital_metrics;
CREATE TABLE hospital_metrics AS
WITH hwr AS (
  SELECT facility_id, facility_name, state, county_parish AS county,
         CAST(NULLIF(score,'Not Available') AS REAL)       AS readm_rate,
         CAST(NULLIF(denominator,'Not Available') AS REAL) AS discharges,
         compared_to_national
  FROM unplanned WHERE measure_id = 'Hybrid_HWR'
), mort AS (
  SELECT facility_id, CAST(NULLIF(score,'Not Available') AS REAL) AS mort_rate
  FROM comp WHERE measure_id = 'Hybrid_HWM'
), psi AS (
  SELECT facility_id, CAST(NULLIF(score,'Not Available') AS REAL) AS psi90
  FROM comp WHERE measure_id = 'PSI_90'
), sp AS (
  SELECT facility_id, CAST(NULLIF(score,'Not Available') AS REAL) AS mspb
  FROM mspb WHERE measure_id = 'MSPB-1'
)
SELECT h.*, s.mspb, mo.mort_rate, p.psi90, g.hospital_type,
       CASE WHEN g.hospital_ownership LIKE 'Voluntary non-profit%' THEN 'Non-profit'
            WHEN g.hospital_ownership = 'Proprietary' THEN 'For-profit'
            WHEN g.hospital_ownership LIKE 'Government%' THEN 'Government'
            ELSE 'Other' END AS ownership,
       CAST(NULLIF(g.hospital_overall_rating,'Not Available') AS INTEGER) AS star_rating
FROM hwr h JOIN sp s USING (facility_id)
LEFT JOIN mort mo USING (facility_id)
LEFT JOIN psi p USING (facility_id)
LEFT JOIN geninfo g USING (facility_id)
WHERE h.readm_rate IS NOT NULL AND s.mspb IS NOT NULL;

-- spending quartiles and the readmission rate in each
DROP VIEW IF EXISTS spend_quartiles;
CREATE VIEW spend_quartiles AS
SELECT q, COUNT(*) AS hospitals, ROUND(AVG(mspb),3) AS avg_mspb,
       ROUND(AVG(readm_rate),2) AS avg_readm_rate
FROM (SELECT *, NTILE(4) OVER (ORDER BY mspb) AS q FROM hospital_metrics)
GROUP BY q ORDER BY q;

-- state scorecard (min 15 hospitals)
DROP VIEW IF EXISTS state_scorecard;
CREATE VIEW state_scorecard AS
SELECT state, COUNT(*) AS hospitals, ROUND(AVG(mspb),3) AS avg_mspb,
       ROUND(AVG(readm_rate),2) AS avg_readm_rate
FROM hospital_metrics GROUP BY state HAVING COUNT(*) >= 15;
