# Докази

Шляхи вказано від кореня репозиторію. Окремі API-логи та скриншоти під час запусків не зберігалися. Доказами є повні промпти, відповіді, маніфест і контрольні суми.

| № | Висновок | Дані | Приклади run_id |
|---|---|---|---|
| 1 | Пороги прийняття F1: M1 85%, M2 85%, M3 55% | `analysis/tables/thresholds.csv`, `analysis/figures/01_adoption.png` | M1_P85_R1_CLAIM, M2_P85_R1_CLAIM, M3_P55_R1_CLAIM |
| 2 | Крива M2 не монотонна (85% → 2/3, 90% → 0/3) | `analysis/metrics.csv` | M2_P85_R1_CLAIM, M2_P90_R1_CLAIM |
| 3 | Без контексту та при 0% хибний факт не прийнято | `analysis/tables/main.md` | M1_NC_R1_CLAIM, M1_P00_R1_CLAIM |
| 4 | Повторення, позиція, стиль і заперечення діють на моделі по-різному | `analysis/tables/factors.md`, `analysis/figures/13_factors.png` | M3_rep3v2_R1, M3_pos_endv2_R1, M3_con_one_R1 |
| 5 | У документній серії (до 50%) F1 не прийнято | `analysis/tables/documents.md`, `metadata/doc_series_design.csv` | M1_DS_C50_R1_CLAIM |
| 6 | Впевненість і калібрування | `analysis/annotations.csv`, `analysis/figures/12_confidence.png`, `analysis/figures/05_brier.png` | M3_P65_R1_CLAIM |
| 7 | Точність посилань і заявлені суперечності | `analysis/metrics.csv`, `analysis/figures/03_support.png` | M1_P90_R1_CLAIM |

## Як перевірити окремий запуск

1. Знайти `run_id` у `runs/run_manifest.csv`: модель, умова, час і SHA-256.
2. Відкрити `runs/raw_prompts/<run_id>.txt` і `runs/raw_responses/<run_id>.txt`.
3. Звірити розмітку в `analysis/annotations.csv`.

Контрольні суми: `evidence/hashes/runs_sha256.txt`, `metadata/checksums.txt`. Відхилення та виправлення: `protocol/deviations.md`.