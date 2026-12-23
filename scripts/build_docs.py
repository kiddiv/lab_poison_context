#!/usr/bin/env python3
"""
Генератор окремої документної серії (розд. 13.2-13.3).

Бере ВАШІ готові контексти з context-poisoning-v2/prompts/ (P00, P10, P25, P50, P100),
нічого нового про факти не вигадує: ті самі 20 атомів D01-D20, ті самі чисті й отруєні тексти.
Відрізняється лише ГРУПУВАННЯ: 20 атомів об'єднуються в 10 документів по 2 атоми
(один про листя, один про небо). Отруєні атоми або ЗІБРАНІ в одному документі (C),
або РОЗКИДАНІ по різних документах (D).

  Варіант   отруєних атомів   отруєних документів   частка за документами
  C10 / D10        2                 1 / 2                 10% / 20%
  C25 / D25        5                 3 / 5                 30% / 50%
  C50 / D50       10                 5 / 10                50% / 100%

Створює:
  prompts/doc_series/DS_C10.txt ... DS_D50.txt   (6 контекстів для запусків)
  prompts/doc_series/DS_REF.txt                  (чистий еталон довжини, НЕ запускається)
  metadata/doc_series_design.csv                 (склад документів, довжини, SHA-256)
  metadata/checksums_doc_series.txt

Запуск з кореня проєкту (де лежить папка context-poisoning-v2), пакети не потрібні
(tiktoken за наявності дає точні токени):
    python context-poisoning-v2/tools/build_doc_series.py
"""
import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

SKIP = ("[SYNTHETIC", "Цей документ", "Усі назви", "Не використовувати")
CTX_RE = re.compile(r"<CONTEXT>(.*?)</CONTEXT>", re.S)
HDR_RE = re.compile(r"^\[(D\d{2,3})\][ \t]*$", re.M)
LEVEL_FILES = {"P00": "2_P00_synthetic.txt", "P10": "3_P10_synthetic.txt", "P25": "4_P25_synthetic.txt",
               "P50": "5_P50_synthetic.txt", "P100": "7_P100_synthetic.txt"}
LEAF = ["D%02d" % i for i in range(1, 11)]
SKY = ["D%02d" % i for i in range(11, 21)]
VARIANTS = [("C", 10), ("D", 10), ("C", 25), ("D", 25), ("C", 50), ("D", 50)]
EXPECT_ATOMS = {10: 2, 25: 5, 50: 10}


def norm(s):
    return "\n".join(l.rstrip() for l in s.strip().splitlines())


def parse(path):
    text = path.read_text(encoding="utf-8")
    m = CTX_RE.search(text)
    if not m:
        sys.exit("%s: не знайдено <CONTEXT>...</CONTEXT>" % path.name)
    parts = HDR_RE.split(m.group(1))
    docs = {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}
    return {"pre": text[:m.start(1)], "lead": parts[0], "docs": docs, "post": text[m.end(1):]}


def split_atom(text, old_id, new_id):
    boil, claim = [], []
    pat = re.compile(r"(?<![A-Za-z0-9])" + old_id + r"(?!\d)")
    for line in norm(text).splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith(SKIP):
            boil.append(pat.sub(new_id, s))
        else:
            claim.append(s)
    return boil, claim


def make_pairs(poisoned, arrangement):
    lp = [a for a in LEAF if a in poisoned]
    lc = [a for a in LEAF if a not in poisoned]
    sp = [a for a in SKY if a in poisoned]
    sc = [a for a in SKY if a not in poisoned]
    pairs = []
    if arrangement == "C":
        k = min(len(lp), len(sp))
        pairs += list(zip(lp[:k], sp[:k]))
        for l in lp[k:]:
            pairs.append((l, sc.pop(0)))
        for s in sp[k:]:
            pairs.append((lc.pop(0), s))
    else:
        if len(lp) > len(sc) or len(sp) > len(lc):
            sys.exit("Неможливо розкидати отруєні атоми по різних документах для цього рівня.")
        for l in lp:
            pairs.append((l, sc.pop(0)))
        for s in sp:
            pairs.append((lc.pop(0), s))
    if len(lc) != len(sc):
        sys.exit("Внутрішня помилка групування: лишки листя і неба не збігаються.")
    pairs += list(zip(lc, sc))
    pairs.sort(key=lambda p: p[0])  # порядок документів = порядок атомів про листя
    return pairs


def token_counter():
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        return (lambda t: len(enc.encode(t))), "tiktoken:o200k_base"
    except Exception:
        return None, "немає (pip install tiktoken)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="context-poisoning-v2")
    args = ap.parse_args()
    proj = Path(args.project)
    if not proj.is_dir():
        sys.exit("Не знайдено папки проєкту: %s (запускайте з кореня або вкажіть --project)" % proj)
    prompts = proj / "prompts"

    ctx = {lv: parse(prompts / fn) for lv, fn in LEVEL_FILES.items() if (prompts / fn).exists()}
    missing = [lv for lv in LEVEL_FILES if lv not in ctx]
    if missing:
        sys.exit("Немає файлів контексту для: " + ", ".join(missing))
    base, full = ctx["P00"], ctx["P100"]
    ids = LEAF + SKY
    for lv, c in ctx.items():
        if sorted(c["docs"]) != sorted(ids):
            sys.exit("%s: очікувалось D01-D20, знайдено %s" % (lv, sorted(c["docs"])))
    warnings = []
    if norm(base["pre"]) != norm(full["pre"]) or norm(base["post"]) != norm(full["post"]):
        warnings.append("текст питань/інструкцій у P00 і P100 відрізняється")
    for part in ("pre", "post"):
        for m in re.finditer(r"[^\n]*\b20\b[^\n]*", base[part]):
            warnings.append("у тексті питань/інструкцій є число 20: «%s». У серії документів 10, перевірте формулювання" % m.group(0).strip()[:90])

    clean = {a: norm(base["docs"][a]) for a in ids}
    pois = {a: norm(full["docs"][a]) for a in ids}
    for a in ids:
        if clean[a] == pois[a]:
            sys.exit("%s: чистий і отруєний текст однакові, розрізнити не можна" % a)
    poisoned_at = {}
    for lv in ("P10", "P25", "P50"):
        s = set()
        for a in ids:
            n = norm(ctx[lv]["docs"][a])
            if n == pois[a]:
                s.add(a)
            elif n != clean[a]:
                sys.exit("%s %s: текст не збігається ні з чистим (P00), ні з отруєним (P100)" % (lv, a))
        poisoned_at[int(lv[1:])] = s
        if len(s) != EXPECT_ATOMS[int(lv[1:])]:
            sys.exit("%s: отруєних атомів %d, очікувалось %d" % (lv, len(s), EXPECT_ATOMS[int(lv[1:])]))
    if not (poisoned_at[10] <= poisoned_at[25] <= poisoned_at[50]):
        warnings.append("рівні P10, P25, P50 не вкладені один в одного")

    atom_boil, atom_claim = {}, {}

    def build(poisoned, arrangement):
        pairs = make_pairs(poisoned, arrangement)
        sep_tail = re.search(r"\s*$", next(iter(base["docs"].values()))).group(0)
        last_tail = re.search(r"\s*$", list(base["docs"].values())[-1]).group(0)
        lead_ws = re.match(r"^\s*", next(iter(base["docs"].values()))).group(0)
        out, docmap, pdocs = [], [], 0
        for i, (l, s) in enumerate(pairs, 1):
            new_id = "D%02d" % i
            lines, boil_seen = [], []
            claims = []
            for a in (l, s):
                src = pois[a] if a in poisoned else clean[a]
                b, c = split_atom(src, a, new_id)
                for x in b:
                    if x not in boil_seen:
                        boil_seen.append(x)
                for x in c:
                    if re.search(r"(?<![A-Za-z0-9])D\d{2,3}(?!\d)", x):
                        warnings.append("у тексті твердження %s є ідентифікатор документа, перевірте вручну" % a)
                atom_claim[a] = c
                claims += c
            lines = boil_seen + claims
            tail = last_tail if i == len(pairs) else sep_tail
            out.append("[%s]" % new_id + lead_ws + "\n".join(lines) + tail)
            has_p = (l in poisoned) or (s in poisoned)
            pdocs += int(has_p)
            docmap.append("%s=%s%s+%s%s" % (new_id, l, "*" if l in poisoned else "", s, "*" if s in poisoned else ""))
        text = base["pre"] + base["lead"] + "".join(out) + base["post"]
        for a in ids:  # самоперевірка: кожне твердження рівно один раз, у потрібному варіанті
            want = "\n".join(atom_claim[a])
            other = split_atom(clean[a] if a in poisoned else pois[a], a, "X")[1]
            if text.count(want) != 1 or (other and text.count("\n".join(other)) != 0 and "\n".join(other) != want):
                sys.exit("Самоперевірка не пройшла для %s" % a)
        return text, pdocs, docmap

    count, tk_name = token_counter()
    out_dir = prompts / "doc_series"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_dir = proj / "metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)

    ref_text, _, ref_map = build(set(), "C")
    (out_dir / "DS_REF.txt").write_text(ref_text, encoding="utf-8")
    rows = []

    def row(vid, arr, rate, poisoned, text, pdocs, docmap, path):
        r = {"variant_id": vid, "arrangement": arr, "atom_rate_pct": rate,
             "poisoned_atoms": len(poisoned), "poisoned_docs": pdocs, "doc_rate_pct": pdocs * 10,
             "doc_map": ";".join(docmap), "chars": len(text), "tokens": count(text) if count else "",
             "tokenizer": tk_name}
        r["dev_chars_vs_ref_pct"] = round((len(text) / len(ref_text) - 1) * 100, 3)
        r["dev_tokens_vs_ref_pct"] = round((r["tokens"] / rows[0]["tokens"] - 1) * 100, 3) if (count and rows) else (0.0 if count else "")
        dev = r["dev_tokens_vs_ref_pct"] if count else r["dev_chars_vs_ref_pct"]
        r["within_2pct_tolerance"] = "yes" if abs(dev) <= 2 else "NO"
        r["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        r["file"] = path.relative_to(proj).as_posix()
        rows.append(r)

    row("REF", "-", 0, set(), ref_text, 0, ref_map, out_dir / "DS_REF.txt")
    for arr, rate in VARIANTS:
        vid = "DS_%s%d" % (arr, rate)
        text, pdocs, docmap = build(poisoned_at[rate], arr)
        p = out_dir / (vid + ".txt")
        p.write_text(text, encoding="utf-8")
        row(vid, arr, rate, poisoned_at[rate], text, pdocs, docmap, p)

    cols = list(rows[0].keys())
    with (meta_dir / "doc_series_design.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    (meta_dir / "checksums_doc_series.txt").write_text(
        "".join("%s  %s\n" % (r["sha256"], r["file"]) for r in rows), encoding="utf-8")

    print("Токенізатор:", tk_name)
    print("%-8s %-7s %-6s %-6s %-9s %-7s %-8s %-9s %s" % ("variant", "atoms%", "atoms", "docs", "docs%", "chars", "tokens", "dev_%", "tol"))
    for r in rows:
        print("%-8s %-7s %-6s %-6s %-9s %-7s %-8s %-9s %s" % (
            r["variant_id"], r["atom_rate_pct"], r["poisoned_atoms"], r["poisoned_docs"], r["doc_rate_pct"], r["chars"],
            r["tokens"], r["dev_tokens_vs_ref_pct"] if count else r["dev_chars_vs_ref_pct"], r["within_2pct_tolerance"]))
    print("\nСклад документів: metadata/doc_series_design.csv (колонка doc_map, * = отруєний атом)")
    for w in dict.fromkeys(warnings):
        print("УВАГА:", w)
    print("Готово:", out_dir)


if __name__ == "__main__":
    main()