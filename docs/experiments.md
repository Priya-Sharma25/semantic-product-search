# Month 2 experiments (dev split only)

All numbers are on the **78 dev queries**. The 72 test queries are held out for the final report.
Systems in one table are scored against the same pooled relevance labels (rules over product titles
+ human overrides), so they are comparable within a table, not across tables.
Differences of about 0.01 are within noise for 78 queries.

## 1. Product-vector settings (skip-gram window 5 model, 128 configurations)

Source: `artifacts/tuning/tune_default_full_*.json` (`python -m pipeline.tune`).

| Setting | Mean MRR across the grid |
|---|---|
| SIF weighting vs plain average | 0.842 vs 0.790 |
| Common component removed vs kept | 0.842 vs 0.790 |
| Title weight ×1 → ×8 | 0.788 → 0.844 |
| Review weight 0 → 1 | 0.867 → 0.774 |

Caveat: labels are judged from product titles, so title-heavy settings are partly rewarded by the
evaluation design. We therefore kept reviews in the product vector (title ×8 + reviews ×0.25) instead of
using titles only.

## 2. Word2Vec variants (product vector = title ×8 + reviews ×0.25)

Source: `artifacts/tuning/tune_default-cbow_w5-…_short_*.json`.

| Model | MRR | P@10 |
|---|---:|---:|
| CBOW, window 5 | 0.792 | 0.688 |
| Skip-gram, window 3 | 0.864 | 0.763 |
| Skip-gram, window 5 | 0.882 | 0.772 |
| **Skip-gram, window 8 (chosen)** | **0.890** | **0.790** |
| Skip-gram, 100 dims | 0.840 | 0.735 |
| Skip-gram, 300 dims | 0.889 | 0.785 |
| BM25 baseline | 0.880 | 0.769 |

Skip-gram clearly beats CBOW, as Mikolov et al. (2013) report for semantic tasks; a wider window helps
on long review text; 300 dims ≈ 200 dims at 50% more memory.

## 3. Applied configuration (official dev evaluation, label version `98d72cb0d47f`)

| System | Recall@10 | MRR |
|---|---:|---:|
| BM25 | 0.176 | 0.880 |
| Word2Vec, Month 1 baseline | 0.154 | 0.804 |
| **Word2Vec, tuned** | **0.172** | **0.890** |

## 4. One joint model vs three per-category models

Source: `artifacts/tuning/percategory_*.json` (`python -m pipeline.percategory`). Same tuned settings;
only the word vectors differ. Vocabulary: joint 91,282; Beauty 33,633; Appliances 34,983; Video Games 64,841.

| System | Recall@10 | MRR | P@10 |
|---|---:|---:|---:|
| BM25 | 0.158 | 0.880 | 0.769 |
| Joint model (all products) | 0.158 | 0.890 | 0.790 |
| Joint model + category filter | 0.158 | 0.890 | 0.794 |
| Per-category models (category known) | 0.162 | 0.886 | 0.795 |

By category (MRR): Beauty — joint 0.981 vs per-category 0.927; Appliances — 0.875 vs 0.865;
Video Games — 0.814 vs **0.867**.

Findings:
- Overall the two approaches tie. Per-category helps Video Games (largest, most specialised vocabulary)
  and hurts Beauty (smallest corpus, which benefits from shared data).
- The category filter adds almost nothing to the joint model: it rarely returns wrong-category products.
- Per-category search needs the query's category, which a real shopper does not give. **Decision: keep the
  joint model** — no category guessing, one model to serve, equal quality.

Word senses (nearest neighbours) — the one-vector-per-word limitation in action:

| Word | Joint model | Beauty model | Appliances model | Video Games model |
|---|---|---|---|---|
| cast | voice_actors, casting | **white_cast**, whitish | alloy, chrome_plated (cast iron) | voice_actors |
| light | bright, undertoned | sheer, subtle | indicator_light, led_light | led_light, glow |
| charge | charged, charger | battery, recharge | **fee, service_fee** | charger, hold_a_charge |
| drift | stick_drift, joycon_drift | (noise) | (noise) | stick_drift, joystick_drift |
| quiet | **loud**, noisy | silent, loud | fairly_quiet, silent | loud, noisy |

The joint model lets the most frequent sense win ("cast" = film cast), while category models keep each
domain's sense ("white cast" in Beauty, "cast iron" in Appliances, a billing "charge" in Appliances).
"quiet" ↔ "loud" being neighbours shows that Word2Vec places antonyms close together because they share
contexts. Both are motivations for the contextual-embedding (Sentence-BERT) stretch goal.

## 5. Stretch goal: Sentence-BERT (contextual embeddings)

Model `all-MiniLM-L6-v2` (384 dims, off the shelf, not fine-tuned) reading each product's title plus its
3 most helpful reviews (max 900 characters). Encoding 126,599 products took 44.5 minutes on a laptop CPU.
Label pools were widened with Sentence-BERT's top 30 (rules + human overrides only; pools only grow).
Official dev evaluation, label version `14114828a753`, 78 queries:

| System | Recall@10 | MRR |
|---|---:|---:|
| BM25 | 0.142 | 0.880 |
| **Word2Vec (tuned)** | 0.140 | **0.890** |
| Sentence-BERT | 0.141 | 0.863 |

Best possible Recall@10 on these relevant sets: 0.223.

| MRR by category / style | Word2Vec | BM25 | Sentence-BERT |
|---|---:|---:|---:|
| All Beauty | **0.981** | 0.907 | 0.913 |
| Appliances | 0.875 | **0.926** | 0.815 |
| Video Games | 0.814 | 0.807 | **0.859** |
| Keyword queries | 0.957 | 0.951 | **0.982** |
| Descriptive queries | **0.883** | 0.845 | 0.843 |
| Problem queries | 0.823 | **0.840** | 0.751 |

Significance (paired bootstrap, 10,000 resamples of the 78 dev queries), difference in MRR:
Word2Vec − BM25 +0.010 (95% CI −0.054 to +0.069, p≈0.77); Word2Vec − Sentence-BERT +0.027
(CI −0.037 to +0.090, p≈0.42); Sentence-BERT − BM25 −0.018 (CI −0.087 to +0.051, p≈0.62).
Recall@10 differences are all within ±0.002 (p > 0.8).

Conclusion: **no model is significantly better overall on 78 queries.** Each wins somewhere different:
Word2Vec on Beauty and descriptive queries, BM25 on Appliances (part numbers, model names),
Sentence-BERT on Video Games and short keyword queries but weakest on problem-style queries. Two caveats
favour the simpler models: Sentence-BERT was used off the shelf and only reads ~900 characters per product,
and the relevance labels are judged from titles. A domain-tuned contextual model is the natural next step.

## 6. Final results — held-out test split (run once)

Run once on 2026-11-30 with the configuration frozen after all tuning (`pipeline.evaluate --split test --final`),
label version `14114828a753`, **72 test queries never used for any decision**.
Result file: `backend/artifacts/eval/default_test_20261130_212847.json`.

| System | Recall@10 | MRR | Relevant result at #1 | Median latency |
|---|---:|---:|---:|---:|
| BM25 keyword baseline | **0.162** | 0.887 | 58 / 72 | 2.6 ms |
| **Word2Vec (tuned)** | 0.135 | **0.905** | **61 / 72** | 12.8 ms |
| Sentence-BERT (stretch) | 0.144 | 0.863 | 56 / 72 | 23.4 ms |

Best possible Recall@10 on these relevant sets: 0.216. Every system found at least one relevant product in the
top 10 for all 72 queries.

| MRR by category / style (test) | Word2Vec | BM25 | Sentence-BERT |
|---|---:|---:|---:|
| All Beauty | 0.889 | **0.904** | 0.844 |
| Appliances | **0.965** | 0.889 | 0.825 |
| Video Games | 0.861 | 0.868 | **0.920** |
| Keyword queries | **0.941** | 0.904 | 0.903 |
| Descriptive queries | 0.858 | 0.875 | **0.910** |
| Problem queries | **0.917** | 0.882 | 0.776 |

Significance (paired bootstrap, 10,000 resamples of the 72 test queries):

| Difference | MRR | Recall@10 |
|---|---|---|
| Word2Vec − BM25 | +0.018, CI [−0.052, +0.089], p≈0.63 | **−0.028, CI [−0.052, −0.007], p≈0.007** |
| Word2Vec − Sentence-BERT | +0.042, CI [−0.032, +0.116], p≈0.26 | −0.009, CI [−0.028, +0.009], p≈0.31 |
| Sentence-BERT − BM25 | −0.024, CI [−0.083, +0.035], p≈0.42 | **−0.018, CI [−0.034, −0.004], p≈0.011** |

### What the final results show

1. **Ranking the first good product (MRR): Word2Vec is best (0.905) but not significantly.** It places a
   relevant product first for 61 of 72 queries, versus 58 for BM25 and 56 for Sentence-BERT.
2. **Coverage of the first page (Recall@10): BM25 is significantly better** than both embedding models.
   This is consistent with how relevance was judged — from product titles, which is exactly what BM25
   matches — so part of the gap is the evaluation's title bias rather than worse search.
3. **Category and query-style winners change between dev and test** (e.g. Word2Vec was best on Beauty in dev
   but on Appliances in test). With 24 queries per category, these breakdowns are too small to rank systems;
   only the overall comparisons above should be reported as findings.
4. **Word2Vec is strongest on problem-style queries in test (0.917)**, where Sentence-BERT is weakest (0.776),
   and **Sentence-BERT is strongest on descriptive queries (0.910)**.
5. All three systems answer in milliseconds on 126,599 products; Word2Vec adds explainability
   (expanded words and highlighted review sentences) that BM25 cannot offer.

**Honest summary for the report:** a Word2Vec model trained on 2.7M reviews ranks the first relevant product as
well as or better than BM25 and an off-the-shelf Sentence-BERT model, while BM25 finds more of the title-matching
relevant products in the top 10. The dev/test agreement on "no significant MRR difference" makes this a robust
conclusion; the significant Recall@10 advantage of BM25 should be read with the title-based labeling in mind.
