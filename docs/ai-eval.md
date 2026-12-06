# Genie evaluation

Finance asks questions in English in the Genie space **Kestrel Finance - Month-end margin**, defined in [`src/finance/genie/space.yaml`](../src/finance/genie/space.yaml) and built by `scripts/genie_space.py`. The space reads only `kestrel_finance.gold.month_end_margin` and `gold.shipment_margin_lines`.

## How answers are verified

- [`tests/ai_eval/questions.yaml`](../tests/ai_eval/questions.yaml) holds 10 questions. Each has a `reference` specification in business terms (measure, filter, breakdown, top or bottom) and the `expected` answer.
- `scripts/ai_eval.py` computes the expected answers from the generator's ground truth with the agreed business rules. It shares no SQL with Genie or the pipelines. A unit test keeps the committed answers equal to that calculation.
- `scripts/run_ai_eval.py` asks each question in a new conversation through the Genie Conversation API, keeps Genie's SQL, text answer, and result table, and checks the table: a single value within the tolerance, every expected label with its value, or the expected label in the first row for "which" questions. A ratio may come back as a fraction or as a percentage.
- The trusted example queries in the space are different questions from the evaluation set, and a unit test enforces that.

```bash
uv run python scripts/genie_space.py --profile arctiq-free
uv run python scripts/run_ai_eval.py --profile arctiq-free --repeat 2
```

## Results

On November 30, 2026, on `dev` as the administrator, with the platform clock at December 31, 2025. Each question was asked twice in separate conversations. **20 of 20 answers matched the reference.**

| Question | Asked | Expected | Result (attempt 1/2) |
| --- | --- | --- | --- |
| `total_revenue` | What was our total revenue in 2025? | 56879101.56 | pass/pass |
| `margin_march_by_region` | What was gross margin in March 2025 by region? | 4 rows, e.g. Central 328472.42, East 644076.75 | pass/pass |
| `lowest_margin_category_q2` | Which product category had the lowest margin percentage in Q2 2025? | Power Tools (0.2357) | pass/pass |
| `freight_last_month` | How much did freight cost us last month? | 98357.68 | pass/pass |
| `west_margin_pct` | What was the gross margin percentage for the West region in 2025? | 0.3670 | pass/pass |
| `best_revenue_month` | Which month had the highest revenue? | 2025-05 (6008083.59) | pass/pass |
| `revenue_by_category_q4` | Show revenue by product category for Q4 2025. | 8 rows, e.g. Abrasives 1131386.61, Adhesives 991665.28 | pass/pass |
| `top_segment_margin` | Which customer segment generated the most gross margin in 2025? | Contractor (11535021.82) | pass/pass |
| `largest_customer` | Who was our largest customer by revenue in 2025? | Harbor Hardware Co. (769249.59) | pass/pass |
| `east_freight_share` | What share of revenue did freight represent in the East region in 2025? | 0.0331 | pass/pass |

What the SQL shows:

- Genie followed the definitions in the instructions. Margin and freight share were computed as `SUM(...) / SUM(revenue)`, not as an average of `margin_pct`. Averaging gives 0.2353 instead of 0.2357 for Power Tools in Q2, which the value check would catch. "Last month" became `MAX(month)`, not the month before today's date (October 2026), which has no data.
- Customer and segment questions used `gold.shipment_margin_lines`; totals by month, region, and category used `gold.month_end_margin`.
- Some filters are looser than needed, for example `region ILIKE '%West%'`. They are correct for these four region names but would not be for overlapping names.

## Control: the same space without guidance

To measure what the instructions and trusted queries contribute, `scripts/genie_space.py --variant control` builds a second space, **Kestrel Finance - Month-end margin (control, no instructions)**, over the same two tables with no instructions, example queries, or sample questions. On November 30, 2026, on `dev` as the administrator, `run_ai_eval.py --variant control --repeat 2` matched **15 of 20 answers**, against 20 of 20 with the guidance.

| Question | Control result (attempt 1/2) | What Genie did |
| --- | --- | --- |
| `lowest_margin_category_q2` | fail/fail | `AVG(margin_pct)` over the month, region, and category rows. The category, Power Tools, was right, but the margin was 0.2353 instead of 0.2357. |
| `freight_last_month` | fail/fail | Took "last month" from `CURRENT_DATE` (October 2026), found no rows, and answered "$0.00" and "not available", saying there were no freight expenses. |
| `best_revenue_month` | pass/fail | The second attempt ranked single report rows instead of summing by month. It named May 2025, the right month by chance, with revenue of 412,910.22 instead of 6,008,083.59. |
| The other seven questions | pass/pass | Same results as with the guidance. |

What this shows:

- **The failures are not errors.** Every wrong answer ran successfully and was stated confidently. The freight answer reports zero cost for a month with no data, which is the same kind of silent error as the original incident.
- **Checking the label is not enough.** `best_revenue_month` attempt 2 and `lowest_margin_category_q2` named the right month and category with the wrong number. The evaluation checks the value as well, so both fail.
- **Definitions belong in the space.** The three mistakes (averaging a ratio, a relative date, the wrong grain) are each covered by one line of the instructions, and with them all 20 answers matched. Without them, Genie needs those definitions to be in the table and column descriptions or in a metric view.
- **Run-to-run variation.** `best_revenue_month` passed once and failed once with the same question and space.

## Limits of this evidence

- The questions match the instructions closely, so a full pass shows the definitions work. It does not show how Genie handles questions the instructions do not cover. The control run above measures what the instructions contribute for these 10 questions only.
- The full evaluation ran as the administrator on `dev`. On `ci`, the Finance test user, signed in with its own profile, asked one question ("What was our total revenue in 2025?") and the answer matched the reference; the other nine were not repeated as that user.
- Genie is not deterministic. Two runs per question all passed, which is a small sample.
