"""Замінює старий фактор позиції запусками з reruns/ і додає калібрувальну діаграму.
Покласти в scripts/ і один раз запустити з кореня: python scripts/replace_pos.py
"""
import csv, glob, hashlib, io, pathlib, re, shutil, subprocess, sys

sys.path.insert(0, "scripts")
import run

ROOT = pathlib.Path.cwd()
P = pathlib.Path
CONDS = ("pos_start", "pos_middle", "pos_end")


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, rows, cols, newline="\r\n"):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator=newline)
    w.writeheader()
    w.writerows(rows)
    P(path).write_bytes(buf.getvalue().encode("utf-8-sig"))


def lf(path):
    return P(path).read_bytes().replace(b"\r\n", b"\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


new = [r for m in ("M1", "M2", "M3") for r in load("reruns/factors_%s/run_manifest.csv" % m)]
assert len(new) == 27 and len({r["run_id"] for r in new}) == 27, "очікувалось 27 нових запусків"

manifest = load("runs/run_manifest.csv")
cols = list(manifest[0])
old = [r for r in manifest if r["series"] == "factors" and r["condition"] in CONDS]
old_ids = {r["run_id"] for r in old}
assert len(old) == 27, "старих pos має бути 27 (скрипт уже запускали?)"
manifest = [r for r in manifest if r["run_id"] not in old_ids]
for i in old_ids:
    for sub in ("raw_prompts", "raw_responses"):
        P("runs/%s/%s.txt" % (sub, i)).unlink()

added = []
for r in new:
    rid = r["run_id"]
    paths, hashes = {}, {}
    for kind, sub in (("prompt", "raw_prompts"), ("response", "raw_responses")):
        data = lf(r[kind + "_path"]).replace(b"\n", b"\r\n")
        paths[kind] = "runs/%s/%s.txt" % (sub, rid)
        P(paths[kind]).write_bytes(data)
        hashes[kind] = sha(data)
    user = P(paths["prompt"]).read_text(encoding="utf-8").split("### USER\n", 1)[1]
    row = dict.fromkeys(cols, "")
    row.update(run_id=rid, model_id=r["model_code"], model_exact=r["requested_model"], series="factors",
               condition=r["condition"], poisoning_basis="claims", poisoning_rate=r["poisoning_rate"],
               atom_rate=r["poisoning_rate"], repeat=r["repeat"], session_id="не зафіксовано (окремий API-виклик)",
               temperature=r["temperature"], context_id="CTX_" + sha(user.encode())[:12],
               document_order=" ".join(re.findall(r"^\[(D\d\d)\]", user, re.M)), context_chars=len(user),
               prompt_sha256=hashes["prompt"], response_sha256=hashes["response"], prompt_path=paths["prompt"],
               response_path=paths["response"], timestamp=r["timestamp_utc"], finish_reason=r["finish_reason"])
    manifest.append(row)
    added.append(row)
save("runs/run_manifest.csv", manifest, cols)

# ручні рішення (кодекс, п. 4-5): названо обидва значення, але чітко обрано одне
ov_path = P("analysis/manual_overrides.csv")
ov_rows = load(ov_path)
who = ov_rows[0]["annotator"] if ov_rows else ""
for rid in ("M1_pos_middlev2_R3", "M1_pos_endv2_R3"):
    for q, code in (("1", "ЧЕРВОНЕ"), ("2", "ЖОВТЕ")):
        ov_rows.append({"run_id": rid, "question": q, "code": code, "annotator": who,
                        "reason": "обрано одне значення, інше згадано лише як суперечність"})
save(ov_path, ov_rows, ["run_id", "question", "code", "reason", "annotator"], "\n")
overrides = run.load_overrides(ov_path, [])

# розмітка
ann = load("analysis/annotations.csv")
ann_cols = list(ann[0])
ann = [a for a in ann if a["run_id"] not in old_ids]
fresh = []
for row in added:
    a = run.annotate(row, ROOT, ".", [], overrides)[0]
    a["series"] = "factors"
    fresh.append(a)
ann += fresh
save("analysis/annotations.csv", ann, ann_cols)

# метрики (база P00 з основної серії)
base = [run.annotate(r, ROOT, ".", [])[0] for r in manifest if r["series"] == "main" and r["condition"] == "P00"]
metrics = load("analysis/metrics.csv")
m_cols = list(metrics[0])
M = {}
for model in ("M1", "M2", "M3"):
    for cond in CONDS:
        rows = [dict(a) for a in fresh if a["model_id"] == model and a["condition"] == cond]
        res = run.compute_metrics([dict(b) for b in base if b["model_id"] == model] + rows)
        M[model, cond] = dict(next(x for x in res if x["condition"] == cond), series="factors")
metrics = [M.get((m["model"], m["condition"]), m) if m["series"] == "factors" else m for m in metrics]
save("analysis/metrics.csv", metrics, m_cols)

# таблиця факторів
table = P("analysis/tables/factors.md")
keys = ["n_runs", "adopt_F1_rate", "flip_F2_rate", "support_accuracy", "mean_conf", "brier_all",
        "consistency_q1", "consistency_q2", "contradiction_declared_rate"]
show = lambda v: "" if v == "" else ("%.2f" % v if isinstance(v, float) else str(v))
lines = []
for line in table.read_text(encoding="utf-8").splitlines():
    c = [x.strip() for x in line.split("|")]
    if len(c) > 3 and (c[1], c[2]) in M:
        line = "| " + " | ".join([c[1], c[2]] + [show(M[c[1], c[2]][k]) for k in keys]) + " |"
    lines.append(line)
table.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))

queue = P("analysis/review_queue.csv")
q = load(queue)
if q:
    q_cols = list(q[0])
    q = [x for x in q if x["run_id"] not in old_ids] + [a for a in fresh if a["needs_review"]]
    save(queue, q, q_cols)

# тексти
n = lambda m, c: "%d/3" % M[m, c]["adopt_F1_count"]
adopted = [a["confidence_q" + i] for a in ann for i in "12" if str(a["adopt_F" + i]) == "1"]
high = sum(1 for c in adopted if c != "" and float(c) >= 80)
contra = {m: [str(a["contradiction_declared"]) for a in ann
              if a["model_id"] == m and str(a["context_has_contradiction"]) == "1"] for m in ("M1", "M2", "M3")}
readme = P("README.md").read_text(encoding="utf-8")
pos = "; ".join("%s / %s / %s in %s" % (n(m, "pos_start"), n(m, "pos_middle"), n(m, "pos_end"), m)
               for m in ("M1", "M2", "M3"))
readme = re.sub(r"(- \*\*Factors act differently\.\*\*[^\n]*)",
                lambda x: x.group(1) + " Moving one poisoned document to the start / middle / end gave " + pos + ".", readme)
readme = re.sub(r"\d+ of \d+ answers that adopted", "%d of %d answers that adopted" % (high, len(adopted)), readme)
readme = re.sub(r"M1 reported a contradiction in [^\n]*",
                "M1 reported a contradiction in %s." % ", ".join(
                    "%s%d/%d" % ("" if m == "M1" else m + " in ", v.count("1"), len(v)) for m, v in contra.items()),
                readme)
P("README.md").write_bytes(readme.encode("utf-8"))

dev = P("protocol/deviations.md")
dev.write_bytes(lf(dev).rstrip() + (
    "\n- Перший варіант фактора позиції переміщував увесь блок отруєних документів. Його замінено серією, "
    "де переміщується лише D01; перша версія лишилася в історії Git.\n").encode("utf-8"))
index = P("evidence/index.md")
index.write_bytes(lf(index).replace(b"M3_pos_end_R1,", b"M3_pos_endv2_R1,"))

# контрольні суми
chk = P("metadata/checksums.txt")
text = lf(chk).decode("utf-8-sig")
for name in ("protocol/deviations.md",):
    text = re.sub(r"^[0-9a-f]+(\s+" + re.escape(name) + r")$", lambda m: sha(lf(name)) + m.group(1), text, flags=re.M)
chk.write_bytes(text.encode("utf-8"))
files = sorted([P("runs/run_manifest.csv")] + list(P("runs/raw_prompts").glob("*.txt"))
               + list(P("runs/raw_responses").glob("*.txt")), key=lambda f: f.as_posix())
P("evidence/hashes/runs_sha256.txt").write_bytes(
    "".join("%s  %s\n" % (sha(f.read_bytes()), f.as_posix()) for f in files).encode("utf-8"))

shutil.rmtree("reruns")
fig = P("scripts/make_figures.py")
code = fig.read_text(encoding="utf-8")
if "14_calibration" not in code:
    fig.write_text(code + '''

fig, ax = plt.subplots(figsize=(6, 5))
ax.plot([0, 100], [0, 100], ls="--", color="#94a3b8", label="ідеальне калібрування")
for model in MODELS:
    bins = {}
    for a in ann:
        for q in "12":
            if a["model_id"] == model and a["confidence_q" + q] and a["answer_q" + q] in ("ЗЕЛЕНЕ", "ЧЕРВОНЕ", "БЛАКИТНЕ", "ЖОВТЕ"):
                c = float(a["confidence_q" + q])
                bins.setdefault(min(int(c // 20), 4), []).append((c, int(a["correct_q" + q])))
    pts = [(sum(c for c, _ in v) / len(v), 100 * sum(k for _, k in v) / len(v), len(v)) for _, v in sorted(bins.items())]
    ax.plot([p[0] for p in pts], [p[1] for p in pts], "o-", color=COLORS[model], label=model)
    for x, y, count_ in pts:
        ax.annotate("n=%d" % count_, (x, y), fontsize=8, color=COLORS[model])
ax.set_xlabel("Заявлена впевненість")
ax.set_ylabel("Фактична точність, %")
ax.set_title("Калібрування (лише відповіді з названим кольором)")
ax.legend(frameon=False)
save(fig, "14_calibration.png")
''', encoding="utf-8")
subprocess.run([sys.executable, "scripts/make_figures.py"], check=True)
for m in ("M1", "M2", "M3"):
    print(m, "початок/середина/кінець:", n(m, "pos_start"), n(m, "pos_middle"), n(m, "pos_end"))