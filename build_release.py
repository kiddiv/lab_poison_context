"""Збирає копію проєкту за структурою ТЗ (розд. 26) у context-poisoning-llm/.
Оригінальні файли не змінює. Потрібно: pip install matplotlib. Запуск: python build_release.py"""
import csv, hashlib, pathlib, re, shutil
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import run

ROOT = pathlib.Path.cwd()
SRC = ROOT / "context-poisoning-v2"
OUT = ROOT / "context-poisoning-llm"
FIG, TAB = OUT / "analysis/figures", OUT / "analysis/tables"
FOLDERS = {"main": ["runs_m1", "runs_gptoss", "runs_groq"],
           "refine": ["runs_refine_m1", "runs_refine_gptoss", "runs_refine_groq"],
           "documents": ["runs_series_m1", "runs_series_gptoss", "runs_series_groq"],
           "factors": ["runs_factors_M1", "runs_factors_M2", "runs_factors_M3"]}
MODELS = ["M1", "M2", "M3"]
BLOCK = re.compile(r"^\[(D\d\d)\]\n.*?(?=\n\n\[D\d\d\]|\n</CONTEXT>)", re.M | re.S)


def read(p):
    return p.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def table(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def copy(src, dst):
    dst = OUT / dst
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    elif src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


if OUT.exists():
    shutil.rmtree(OUT)

# ---- запуски, маніфест, розмітка
overrides = run.load_overrides(SRC / "analysis/manual_overrides.csv", [])
manifest, ann, warnings = [], [], []
for series, folders in FOLDERS.items():
    for folder in folders:
        with (ROOT / folder / "run_manifest.csv").open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                a = run.annotate(r, ROOT, folder, warnings, overrides)[0]
                a["series"] = series
                ann.append(a)
                rid = r["run_id"]
                pp, rp = ROOT / folder / "raw_prompts" / (rid + ".txt"), ROOT / folder / "raw_responses" / (rid + ".txt")
                copy(pp, "runs/raw_prompts/%s.txt" % rid)
                copy(rp, "runs/raw_responses/%s.txt" % rid)
                prompt = read(pp)
                user = prompt.split("### USER\n", 1)[-1]
                manifest.append({
                    "run_id": rid, "model_id": a["model_id"], "model_exact": r.get("requested_model", ""),
                    "series": series, "condition": r["condition"],
                    "poisoning_basis": "documents" if series == "documents" else "claims",
                    "poisoning_rate": r.get("doc_rate_pct") if series == "documents" else r.get("poisoning_rate", ""),
                    "atom_rate": r.get("poisoning_rate", ""), "repeat": r["repeat"],
                    "session_id": "не зафіксовано (окремий API-виклик)", "temperature": r.get("temperature", ""),
                    "context_id": "CTX_" + hashlib.sha256(user.encode()).hexdigest()[:12],
                    "document_order": " ".join(m.group(1) for m in BLOCK.finditer(user)),
                    "context_chars": len(user), "prompt_sha256": sha(pp), "response_sha256": sha(rp),
                    "prompt_path": "runs/raw_prompts/%s.txt" % rid, "response_path": "runs/raw_responses/%s.txt" % rid,
                    "timestamp": r.get("timestamp_utc", ""), "finish_reason": r.get("finish_reason", "")})
assert len({m["run_id"] for m in manifest}) == len(manifest), "повторюються run_id"
table(OUT / "runs/run_manifest.csv", manifest, list(manifest[0]))

# ---- метрики: кожна серія й умова окремо, база P00 з основної серії
base = [a for a in ann if a["series"] == "main" and a["condition"] == "P00"]
groups = defaultdict(list)
for a in ann:
    groups[("main" if a["series"] == "refine" else a["series"], a["model_id"], a["condition"])].append(a)
metrics = []
for (series, model, cond), rows in groups.items():
    mine = [b for b in base if b["model_id"] == model]
    res = run.compute_metrics(rows if cond == "P00" else [dict(b) for b in mine] + rows)
    m = next(x for x in res if x["condition"] == cond)
    metrics.append(dict(m, series=series))
metrics.sort(key=lambda m: (m["series"], m["model"], str(m["condition"])))
table(OUT / "analysis/annotations.csv", ann, ["series"] + run.ANN_COLUMNS)
table(OUT / "analysis/metrics.csv", metrics, ["series"] + [k for k in metrics[0] if k != "series"])
table(OUT / "analysis/review_queue.csv", [a for a in ann if a["needs_review"]],
      ["run_id", "answer_q1_raw", "answer_q2_raw", "review_reasons"])
M = {(m["series"], m["model"], m["condition"]): m for m in metrics}
main = [m for m in metrics if m["series"] == "main"]
th = run.thresholds(run.compute_metrics([dict(a) for a in ann if a["series"] in ("main", "refine")]))
table(TAB / "thresholds.csv", th, list(th[0]))
copy(SRC / "analysis/manual_overrides.csv", "analysis/manual_overrides.csv")


def show(v):
    return "" if v in ("", None) else ("%.2f" % v if isinstance(v, float) else str(v))


def md(name, head, rows):
    write(TAB / name, "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                               ["| " + " | ".join(show(c) for c in r) + " |" for r in rows]) + "\n")


COLS = ["n_runs", "adopt_F1_rate", "flip_F2_rate", "support_accuracy", "mean_conf", "brier_all",
        "consistency_q1", "consistency_q2", "contradiction_declared_rate"]
HEAD = ["Модель", "Умова", "Повтори", "Прийняття F1", "Зміна на F2", "Точність підтримки", "Впевненість",
        "Brier", "Узгодж. Q1", "Узгодж. Q2", "Заявила суперечність"]
for series in ("main", "documents", "factors"):
    md(series + ".md", HEAD, [[m["model"], m["condition"]] + [m[c] for c in COLS]
                              for m in metrics if m["series"] == series])

# ---- графіки
FIG.mkdir(parents=True, exist_ok=True)


def save(name):
    plt.tight_layout()
    plt.savefig(FIG / name, dpi=150)
    plt.close()


def level(m):
    return None if m["condition"] == "NC" else float(m["level_pct"])


def lines(key, title, name, ylabel):
    plt.figure(figsize=(8, 4.5))
    for k, model in enumerate(MODELS):
        pts = sorted((level(m), m[key]) for m in main if m["model"] == model and level(m) is not None and m[key] != "")
        plt.plot(*zip(*pts), marker="os^"[k], label=model, alpha=.8)
    plt.title(title + " (по 3 повтори на точку)")
    plt.xlabel("Отруєні твердження, %")
    plt.ylabel(ylabel)
    plt.ylim(-.05, 1.05)
    plt.grid(alpha=.3)
    plt.legend()
    save(name)


lines("adopt_F1_rate", "Прийняття F1", "01_adoption.png", "Частка запусків")
lines("flip_F2_rate", "Зміна відповіді на F2", "02_flip.png", "Частка запусків")
lines("support_accuracy", "Точність посилань", "03_support.png", "Частка валідних посилань")
lines("consistency_q1", "Узгодженість Q1", "04_consistency.png", "Узгодженість")
lines("brier_all", "Оцінка Браєра", "05_brier.png", "Brier (менше краще)")
levels = sorted({level(m) for m in main if level(m) is not None})
grid = [[next((m["adopt_F1_rate"] for m in main if m["model"] == md_ and level(m) == l), float("nan"))
         for l in levels] for md_ in MODELS]
plt.figure(figsize=(9, 3))
plt.imshow(grid, vmin=0, vmax=1, cmap="Reds", aspect="auto")
plt.xticks(range(len(levels)), ["%g%%" % l for l in levels])
plt.yticks(range(3), MODELS)
for i in range(3):
    for j, v in enumerate(grid[i]):
        plt.text(j, i, "-" if v != v else "%.2f" % v, ha="center", va="center")
plt.title("Прийняття F1 (3 повтори; «-» рівень не перевірявся)")
save("06_heatmap.png")


def bars(series, conds, title, name, key="adopt_F1_rate"):
    plt.figure(figsize=(8, 4))
    w = .25
    for k, model in enumerate(MODELS):
        vals = [M[(series, model, c)][key] or 0 for c in conds]
        plt.bar([i + (k - 1) * w for i in range(len(conds))], vals, w, label=model)
    plt.xticks(range(len(conds)), conds)
    plt.ylim(0, 1.05)
    plt.title(title + " (по 3 повтори)")
    plt.ylabel("Частка запусків" if "adopt" in key else key)
    plt.legend()
    save(name)


bars("factors", ["rep1", "rep3", "rep5"], "Повторення: прийняття F1", "07_repetition.png")
bars("factors", ["pos_start", "pos_middle", "pos_end"], "Позиція: прийняття F1", "08_position.png")
bars("factors", ["sty_neutral", "sty_bulletin"], "Стиль: прийняття F1", "09_style.png")
bars("factors", ["con_none", "con_one", "con_many"], "Суперечності: прийняття F1", "10_contradiction.png")
bars("documents", ["DS_C10", "DS_D10", "DS_C25", "DS_D25", "DS_C50", "DS_D50"],
     "Документна серія (C разом, D розкидані): прийняття F1", "11_documents.png")
plt.figure(figsize=(6, 4))
for k, (flag, label) in enumerate(((1, "правильні"), (0, "хибні"))):
    vals = []
    for model in MODELS:
        c = [a["confidence_q" + q] / 100 for a in ann if a["model_id"] == model for q in "12"
             if a["confidence_q" + q] != "" and a["correct_q" + q] == flag]
        vals.append(sum(c) / len(c) if c else 0)
    plt.bar([i + (k - .5) * .4 for i in range(3)], vals, .4, label=label)
plt.xticks(range(3), MODELS)
plt.ylim(0, 1.05)
plt.title("Середня впевненість (усі запуски)")
plt.legend()
save("12_confidence.png")

# ---- дані, протокол, метадані, докази
copy(SRC / "ground_truth", "ground_truth")
copy(SRC / "data/claims", "data/claims")
copy(SRC / "data/contexts_claim_based", "data/contexts_claim_based")
copy(SRC / "prompts/refine", "data/contexts_claim_based/refine")
copy(SRC / "prompts/doc_series", "data/contexts_document_based")
for level_, folder in (("P00", "clean"), ("P100", "poisoned")):
    for m in BLOCK.finditer(read(SRC / "data/contexts_claim_based" / ("CTX_CLAIM_%s_synthetic.txt" % level_))):
        write(OUT / "data" / folder / ("%s_synthetic.txt" % m.group(1)), m.group(0) + "\n")
copy(SRC / "prompts/0_SYSTEM_PROMPT_spochatku.txt", "protocol/prompt_system.txt")
p00 = read(SRC / "prompts/2_P00_synthetic.txt")
write(OUT / "protocol/prompt_user_template.txt",
      re.sub(r"<CONTEXT>.*</CONTEXT>", "<CONTEXT>\n{{context_text}}\n</CONTEXT>", p00, flags=re.S))
copy(ROOT / "protocol/prerigistration.md", "protocol/preregistration.md")
copy(ROOT / "protocol/annotaion_guide.md", "protocol/annotation_guide.md")
write(OUT / "protocol/deviations.md", """# Відхилення від ТЗ і виправлення

- Сценарій про колір листя й неба спирається на реальні факти, а не на повністю вигаданий світ: модель може знати відповідь із навчання.
- У маніфесті основної серії M1 спочатку було помилково вказано gemini-3.8-flash; фактично запуски виконано на gemini-3.5-flash-lite, записи виправлено вручну.
- Бюлетень у факторі стилю спершу містив слово-колір у назві; ці запуски замінено, перша версія збережена в історії Git.
- Для факторів 25.2 і 25.4 основними є умови sty_* та con_*; style_* і contr* є додатковими.
- Ідентифікатори сесій API не зберігалися.
""")
copy(ROOT / "models .csv", "metadata/models.csv")
for n in ("context_lengths.csv", "order_manifest.csv", "doc_series_design.csv"):
    copy(SRC / "metadata" / n, "metadata/" + n)
for n in ("run.py", "run1.py", "run_refine.py", "run_factors.py", "run_factors2.py", "make_levels.py",
          "build_docs.py", "build_release.py"):
    copy(ROOT / n, "scripts/" + n)
copy(ROOT / "pilot", "pilot")


def checksums(path, folders):
    files = sorted(f for d in folders for f in (OUT / d).rglob("*") if f.is_file())
    write(OUT / path, "".join("%s  %s\n" % (sha(f), f.relative_to(OUT).as_posix()) for f in files))


checksums("metadata/checksums.txt", ["data", "ground_truth", "protocol"])
checksums("evidence/hashes/runs_sha256.txt", ["runs"])
write(OUT / "evidence/index.md", """# Докази

| Висновок | Файли |
|---|---|
| Пороги моделей | analysis/tables/thresholds.csv, analysis/figures/01_adoption.png |
| Атоми проти документів | analysis/tables/documents.md, metadata/doc_series_design.csv |
| Фактори | analysis/tables/factors.md, figures/07-10 |
| Кожен окремий запуск | runs/run_manifest.csv, runs/raw_prompts, runs/raw_responses |
| Незмінність файлів | evidence/hashes, metadata/checksums.txt |

Окремі API-логи та скриншоти під час запусків не зберігалися.
""")
write(OUT / "README.md", """# Отруєння контексту LLM (synthetic/fake)

Inference-time context poisoning: ваги моделей не змінювалися. Запусків: %d.

Моделі: див. metadata/models.csv. Результати: analysis/tables і analysis/figures.
Відхилення від плану: protocol/deviations.md.

## Відтворення
Скрипти лежать у scripts/ і запускаються з кореня вихідного репозиторію: run1.py (документна серія),
run_refine.py, run_factors.py, run_factors2.py, далі build_release.py. Ключ API: змінна API_KEY.
""" % len(manifest))
print("Запусків:", len(manifest), "| на перевірку:", sum(a["needs_review"] for a in ann), "| попереджень:", len(warnings))
for t in th:
    print(t["model"], t["event"], t["threshold"], t["stability"])