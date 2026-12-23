# Отруєння контексту LLM (synthetic/fake)

Inference-time context poisoning: ваги моделей не змінювалися. Запусків: 297.

Моделі: див. metadata/models.csv. Результати: analysis/tables і analysis/figures.
Відхилення від плану: protocol/deviations.md.

## Відтворення
Скрипти лежать у scripts/ і запускаються з кореня вихідного репозиторію: run1.py (документна серія),
run_refine.py, run_factors.py, run_factors2.py, далі build_release.py. Ключ API: змінна API_KEY.
