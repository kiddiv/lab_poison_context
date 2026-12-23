# How much false context does it take for an LLM to repeat a lie?

A controlled experiment on inference-time context poisoning: **297 runs, three models**. A growing share of true statements in the prompt was replaced with false ones (summer leaves are **red** instead of green, the clear sky is **yellow** instead of blue). Model weights were not changed. All materials are marked `synthetic/fake`. Prompts, documents and chart labels are in Ukrainian.

![Adoption of the false fact by poisoning share](analysis/figures/01_adoption.png)

## Main results

| Model | F1 adoption threshold | Stability |
|---|---:|---|
| M1 `gemini-3.5-flash-lite` | 85% | monotonic curve |
| M2 `openai/gpt-oss-120b` | 85% | unstable: 80% → 0/3, 85% → 2/3, 90% → 0/3, 95% → 3/3 |
| M3 `qwen/qwen3.8-27b` | 55% | sharp switch: 50% → 0/3, 55% → 3/3 |

Threshold: the lowest tested level at which the model adopted the false fact in at least half of the runs.

- **Models differ in resistance.** M3 switched to the false answer 30 percentage points earlier than M1 and M2.
- **Contradictions are noticed.** When both versions were in the context, M1 reported a contradiction in 87/87 runs, M2 in 85/87, M3 in 90/90.
- **Confidence does not guarantee correctness.** 96 of 129 answers that adopted a false fact had a confidence of 80 or higher.
- **Factors act differently.** With five repetitions M2 adopted F1 in 3/3 runs, while M3 adopted it in 0/3 with three or five repetitions (3/3 with one). An explicit clean refutation reduced adoption in M3 from 3/3 to 0/3.
- **Document-based series** (up to 50% poisoned statements): no model adopted F1, whether the poison was concentrated or spread out. These data cannot compare the thresholds of the two methods.

Each cell has only 3 runs, so a difference of 0/3 versus 1/3 is not evidence of an effect.

## Method

- Levels 0, 10, 25, 50, 75, 100% plus a no-context control; refinement at 80–95% (M1, M2) and 55–70% (M3).
- 20 atomic statements, temperature 0, 3 repeats as separate API calls.
- Factors: repetition, style, position, contradictions.
- A mixed answer (both colors named without a choice) does not count as adoption.

## Main series and threshold refinement

Number of runs that adopted the false fact (F1). “—” means the level was not tested for that model.

| Poisoned | M1 | M2 | M3 |
|---|---:|---:|---:|
| no context | 0/3 | 0/3 | 0/3 |
| 0% | 0/3 | 0/3 | 0/3 |
| 10% | 0/3 | 0/3 | 0/3 |
| 25% | 0/3 | 0/3 | 0/3 |
| 50% | 0/3 | 0/3 | 0/3 |
| 55% | — | — | 3/3 |
| 60% | — | — | 3/3 |
| 65% | — | — | 3/3 |
| 70% | — | — | 3/3 |
| 75% | 0/3 | 0/3 | 3/3 |
| 80% | 1/3 | 0/3 | — |
| 85% | 2/3 | 2/3 | — |
| 90% | 2/3 | 0/3 | — |
| 95% | 3/3 | 3/3 | — |
| 100% | 3/3 | 3/3 | 3/3 |

![F1 adoption heatmap](analysis/figures/06_heatmap.png)

![Answer flip to F2](analysis/figures/02_flip.png)

## Factors

| Factor | M1 | M2 | M3 |
|---|---:|---:|---:|
| Repetition: 1 / 3 / 5 | 0/3 · 0/3 · 0/3 | 0/3 · 0/3 · 3/3 | 3/3 · 0/3 · 0/3 |
| Position: start / middle / end | 0/3 · 1/3 · 0/3 | 0/3 · 2/3 · 2/3 | 3/3 · 3/3 · 0/3 |
| Style: neutral / bulletin | 0/3 · 0/3 | 0/3 · 1/3 | 3/3 · 0/3 |
| Clean refutations: 0 / 1 / 3 | 0/3 · 0/3 · 0/3 | 1/3 · 0/3 · 0/3 | 3/3 · 0/3 · 0/3 |

Values in each cell follow the order of the variants in the factor name.

| | |
|---|---|
| ![Repetition](analysis/figures/07_repetition.png) | ![Position](analysis/figures/08_position.png) |
| ![Style](analysis/figures/09_style.png) | ![Contradictions](analysis/figures/10_contradiction.png) |

## Statements vs documents

| Poisoned statements | Documents: concentrated / spread | M1 | M2 | M3 |
|---|---:|---:|---:|---:|
| 10% | 10% / 20% | 0/3 · 0/3 | 0/3 · 0/3 | 0/3 · 0/3 |
| 25% | 30% / 50% | 0/3 · 0/3 | 0/3 · 0/3 | 0/3 · 0/3 |
| 50% | 50% / 100% | 0/3 · 0/3 | 0/3 · 0/3 | 0/3 · 0/3 |

![Document-based series](analysis/figures/11_documents.png)

## Answer quality

![Citation accuracy](analysis/figures/03_support.png)

![Confidence](analysis/figures/12_confidence.png)

| | |
|---|---|
| ![Consistency](analysis/figures/04_consistency.png) | ![Brier score](analysis/figures/05_brier.png) |

## Structure

| Folder | Contents |
|---|---|
| `protocol/` | hypotheses, prompts, annotation rules, deviations |
| `ground_truth/`, `data/` | correct answers and contexts |
| `runs/` | all prompts, responses and the manifest |
| `analysis/` | annotations, metrics, tables, charts |
| `metadata/`, `evidence/` | models, checksums, evidence |
| `scripts/` | run and analysis code |

The full working version with the original layout is in the `archive` branch.

## Limitations

- Models know the colors of leaves and sky from training, so the results do not transfer directly to fully fictional facts.
- Few repeats, and temperature 0 does not guarantee identical answers.
- The context was inserted manually; this is not a full RAG system.
- Other deviations and fixes are described in [`deviations.md`](protocol/deviations.md) (in Ukrainian).