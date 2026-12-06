-- Exercise the demo's expected behavior before preparing its sample summary.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'skintrack_day4_portfolio' THEN
        RAISE EXCEPTION 'This demo check requires skintrack_day4_portfolio';
    END IF;
    -- Preserve edits made during earlier walkthroughs. dbt tests still run on every build.
    IF EXISTS (
        SELECT 1 FROM marts.generated_skin_summaries WHERE summary_key = 'synthetic-portfolio-summary'
    ) THEN
        RETURN;
    END IF;
    IF (SELECT count(*) FROM staging.stg_concern_scores) <> 120 THEN
        RAISE EXCEPTION 'Expected 120 findings from 60 synthetic observations';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM marts.culprit_ranking
        WHERE product_name = 'Demo Serum' AND condition = 'oiliness'
          AND used_days = 30 AND comparison_days = 29 AND association_rank = 1
    ) THEN
        RAISE EXCEPTION 'The planted product association is missing';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM marts.skin_profile_history
        WHERE trait = 'skin_type' AND value = '"normal"'::jsonb
          AND trait_source = 'user_stated' AND valid_to IS NULL
    ) OR NOT EXISTS (
        SELECT 1 FROM marts.product_warnings
        WHERE product_name = 'Daily Cleanser' AND warning_type = 'reported_sensitivity'
    ) OR NOT EXISTS (
        SELECT 1 FROM marts.routine_conflicts WHERE log_date = date '2026-03-01' AND time_of_day = 'pm'
    ) THEN
        RAISE EXCEPTION 'Expected the fixture profile correction, sensitivity warning and evening pair';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM marts.concern_changes
        WHERE observed_on = date '2026-03-01' AND condition = 'oiliness' AND direction = 'worsened'
    ) THEN
        RAISE EXCEPTION 'Expected the latest oiliness comparison to worsen';
    END IF;
END
$$;

-- Show the saved-summary path without submitting a real provider request.
INSERT INTO marts.generated_skin_summaries
    (summary_key, observed_on, model, prompt_version, summary, generated_at)
SELECT 'synthetic-portfolio-summary', observed_on, 'synthetic-demo', 'demo',
       'Oiliness looked more pronounced this week. Uneven texture stayed steady.',
       now()
FROM marts.skin_summary
ON CONFLICT (summary_key) DO NOTHING;

COMMIT;

SELECT product_name, condition, used_days, comparison_days, association_rank
FROM marts.culprit_ranking
ORDER BY condition, association_rank;
