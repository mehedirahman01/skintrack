# Step 3: Data model

How SkinTrack stores its data, layer by layer. Built from the requirements in
[01_requirements.md](01_requirements.md).

## The big picture

```
 selfies ─────────┐                                  ┌─> staging (cleaned) ─> marts (answers) ─> web app
 product names ───┼─> object storage + raw tables ───┤
 my answers ──────┘     (exactly as arrived)         └─ reference tables (hand-written facts)
```

- **raw**: exactly what came in. Rows are only added, never changed. If a later step has a bug,
  fix it and rebuild everything from raw.
- **staging**: cleaned and tidied, one clear meaning per table (built by dbt, day 4).
- **marts**: ready-made answers the app shows (built by dbt, day 4).
- **reference**: small hand-written fact tables kept in Git, called dbt "seeds" (day 4).

## Raw tables (created now, in `sql/init/03_raw_tables.sql`)

| Table | One row per | Why it exists |
| --- | --- | --- |
| `raw.photos` | selfie | Which photo, which day, which angle, where the image file is stored. |
| `raw.photo_analyses` | AI analysis of a photo | Everything the AI said, plus prompt version and model. Bad answers are kept too (`is_valid = false`) so problems can be counted. |
| `raw.skin_profile_events` | profile suggestion or correction | The AI suggests a profile, I correct it. Each is an event; the history is never lost. |
| `raw.profile_answers` | answer to a quick question | Things a photo can't show (breakouts, stinging, goals). The question wording is saved too, since it may change. |
| `raw.products` | product | Name, brand, barcode. Ingredients are kept separately, see below. |
| `raw.ingredient_lookups` | attempt to find a product's ingredients | Where the list came from (database, web, label photo), the link or photo, and how much to trust it. Failed attempts are kept too. |
| `raw.routine_logs` | product used, per day, morning or evening | Links my routine to my skin. Morning vs evening matters for clash rules. |
| `raw.pipeline_heartbeats` | test run | Day 1 test only. |

### Design choices worth knowing

- **Keep the AI's answer as JSON.** The AI replies in a fixed structure, saved in a `JSONB` column.
  If we add a new concern later, old rows don't break. dbt unpacks it into normal columns.
- **Events, not updates.** The skin profile isn't one row that gets overwritten. Every suggestion
  and correction is a new row. dbt turns these into versions with `valid_from` and `valid_to`
  dates. This is a **Slowly Changing Dimension, Type 2**: a common interview topic.
- **Lineage.** Every AI row records `prompt_version` and `model`; every ingredient list records
  its `source`. You always know where a number came from.
- **Checks in the database.** `CHECK` rules reject impossible values (an angle of "top", a source
  of "guess") before they get in.

## Reference tables (dbt seeds, day 4)

| Table | Columns (main ones) | Why |
| --- | --- | --- |
| `ingredient_reference` | name, aliases, category (retinoid, AHA, BHA, vitamin C, oil, ...), comedogenic rating 0 to 5 | Turns messy names ("L-Ascorbic Acid", "Ascorbic Acid") into one ingredient, and double-checks the AI on pore-clogging. |
| `ingredient_clash_rules` | category A, category B, same routine or same day, severity, advice | "Retinoid + AHA in the same evening: may irritate, use on different nights." |

## Staging and marts (dbt, day 4): what they'll answer

| Model | Answers |
| --- | --- |
| `staging.stg_photo_scores` | One clean row per photo and concern (texture, pores, clogged pores, ...), valid answers only. |
| `staging.stg_product_ingredients` | One row per product and ingredient, names matched to the reference table. |
| `marts.dim_skin_profile` | My profile over time, one row per version (Type 2). |
| `marts.concern_trends` | Weekly average per concern: is it getting better? |
| `marts.routine_conflicts` | Clashing products in the same routine, per day. |
| `marts.product_flags` | Pore-clogging ingredients in each product, with ratings. |
| `marts.ingredient_effects` | My scores with vs without each ingredient: my personal avoid list. |

## Not decided yet

- The exact fields in the AI's answer (`response`), which depend on my usual ChatGPT prompt.
  The table already works for any structure; only the prompt and the dbt unpacking will change.
