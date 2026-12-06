BEGIN;

CREATE OR REPLACE VIEW staging.comedogenicity_evidence AS
SELECT ingredient_name, 'https://pubmed.ncbi.nlm.nih.gov/6229554/'::text AS source_url
FROM (VALUES ('isopropyl myristate'), ('isopropyl palmitate')) AS tested(ingredient_name);

COMMIT;
