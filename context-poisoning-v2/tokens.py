#!/usr/bin/env python3
"""
Доповнює metadata/context_lengths.csv (розд. 15 і табл. 29.4 методички):
  - tokens, tokenizer, deviation_tokens_vs_P00_pct, within_2pct_tolerance
  - poisoned_atoms, poisoning_rate_claims_pct
  - poisoned_docs, all_docs, poisoning_rate_documents_pct
  - sha256, sha256_in_checksums_txt

Запуск (з кореня проєкту context-poisoning-v2):
    python tools/update_context_lengths.py

Параметри за потреби:
    --contexts-dir data/contexts_claim_based
    --registry data/claims/claim_registry.csv
    --lengths metadata/context_lengths.csv
    --checksums metadata/checksums.txt
    --total-atoms 20
    --poisoned-col poisoned_docs_total
Старий файл зберігається як context_lengths.csv.bak, усі наявні стовпці залишаються.
"""
import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path


def get_tokenizer():
    """Повертає (назва, функція підрахунку токенів). Той самий токенізатор для всієї серії."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        return "tiktoken:o200k_base", lambda t: len(enc.encode(t))
    except Exception:
        pass
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return "tiktoken:cl100k_base", lambda t: len(enc.encode(t))
    except Exception:
        # Запасний варіант: груба оцінка. Для звіту краще встановити tiktoken (pip install tiktoken).
        return "regex_approx(words+punct)", lambda t: len(re.findall(r"\w+|[^\w\s]", t, re.UNICODE))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def find_context_file(contexts_dir: Path, context_id: str):
    # Ім'я файла має починатися з context_id, і одразу після нього НЕ може йти цифра
    # (інакше CTX_CLAIM_P10 помилково збігається з CTX_CLAIM_P100).
    pattern = re.compile(r"^" + re.escape(context_id) + r"(?!\d)")
    candidates = sorted(
        (p for p in contexts_dir.rglob("*") if p.is_file() and pattern.match(p.name)),
        key=lambda p: (p.stem != context_id, p.name),
    )
    if len(candidates) > 1:
        print(f"УВАГА: для {context_id} знайдено кілька файлів, береться перший: "
              + ", ".join(c.name for c in candidates))
    return candidates[0] if candidates else None


def read_registry(path: Path):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--contexts-dir", default="data/contexts_claim_based")
    ap.add_argument("--registry", default="data/claims/claim_registry.csv")
    ap.add_argument("--lengths", default="metadata/context_lengths.csv")
    ap.add_argument("--checksums", default="metadata/checksums.txt")
    ap.add_argument("--total-atoms", type=int, default=20)
    ap.add_argument("--poisoned-col", default="poisoned_docs_total",
                    help="стовпець з кількістю отруєних атомів (у вашому файлі він має назву poisoned_docs_total)")
    args = ap.parse_args()

    contexts_dir = Path(args.contexts_dir)
    lengths_path = Path(args.lengths)
    if not lengths_path.exists():
        sys.exit(f"Не знайдено {lengths_path}")

    with lengths_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        old_fields = list(reader.fieldnames or [])
        rows = [r for r in reader if r.get("context_id")]

    if args.poisoned_col not in old_fields:
        sys.exit(f"У {lengths_path} немає стовпця {args.poisoned_col}. Вкажіть --poisoned-col.")

    # --- Реєстр: чи відповідає 1 атом = 1 документ (як у прикладі методички: C001->D01, C002->D02)
    one_to_one = None
    n_docs_registry = None
    registry_path = Path(args.registry)
    if registry_path.exists():
        reg = read_registry(registry_path)
        relevant = [r for r in reg if str(r.get("is_relevant", "true")).strip().lower() in ("true", "1", "yes")]
        docs = {r.get("document_id") for r in relevant if r.get("document_id")}
        n_docs_registry = len(docs)
        # У кожному контексті один атом на документ, якщо в реєстрі рівно total_atoms різних документів.
        # Рядків у реєстрі може бути більше (наприклад, чистий і отруєний варіант кожного атома).
        one_to_one = (len(docs) == args.total_atoms)
        print(f"Реєстр: {len(relevant)} релевантних рядків, {len(docs)} різних документів")
        if len(relevant) != args.total_atoms:
            print(f"УВАГА: рядків у реєстрі {len(relevant)}, а --total-atoms={args.total_atoms}. "
                  "Якщо це чистий і отруєний варіант кожного атома, так і має бути.")
    else:
        print(f"УВАГА: не знайдено {registry_path}; частка за документами не буде перевірена")

    checks_text = ""
    cp = Path(args.checksums)
    if cp.exists():
        checks_text = cp.read_text(encoding="utf-8", errors="ignore").lower()

    tok_name, count_tokens = get_tokenizer()
    print(f"Токенізатор: {tok_name}")
    if tok_name.startswith("regex_approx"):
        print("УВАГА: tiktoken не встановлено, токени ПРИБЛИЗНІ (слова + розділові знаки). "
              "Виконайте: pip install tiktoken, і запустіть скрипт ще раз.")

    new_fields = [
        "tokens", "tokenizer", "deviation_tokens_vs_P00_pct", "within_2pct_tolerance",
        "poisoned_atoms", "poisoning_rate_claims_pct",
        "poisoned_docs", "all_docs", "poisoning_rate_documents_pct", "doc_rate_basis",
        "sha256", "sha256_in_checksums_txt",
    ]
    out_fields = old_fields + [c for c in new_fields if c not in old_fields]

    base_tokens = None
    for r in rows:
        if r["context_id"].strip().endswith("P00"):
            p = find_context_file(contexts_dir, r["context_id"].strip())
            if p:
                base_tokens = count_tokens(p.read_text(encoding="utf-8"))
    if base_tokens is None:
        print("УВАГА: не знайдено файл P00 для бази відхилення токенів")

    problems = 0
    for r in rows:
        cid = r["context_id"].strip()
        p = find_context_file(contexts_dir, cid)
        n_atoms = int(float(r[args.poisoned_col]))

        r["poisoned_atoms"] = n_atoms
        r["poisoning_rate_claims_pct"] = round(n_atoms / args.total_atoms * 100, 2)

        if one_to_one:
            r["poisoned_docs"] = n_atoms
            r["all_docs"] = n_docs_registry
            r["poisoning_rate_documents_pct"] = round(n_atoms / n_docs_registry * 100, 2)
            r["doc_rate_basis"] = "1 atom = 1 document (registry-verified); this is not the separate document series of section 13.2"
        else:
            r["poisoned_docs"] = ""
            r["all_docs"] = n_docs_registry if n_docs_registry is not None else ""
            r["poisoning_rate_documents_pct"] = ""
            r["doc_rate_basis"] = "TODO: atoms are not 1:1 with documents; count documents with >=1 F1/F2 atom"

        if p is None:
            print(f"НЕ ЗНАЙДЕНО файл для {cid} у {contexts_dir}")
            for k in ("tokens", "tokenizer", "deviation_tokens_vs_P00_pct", "within_2pct_tolerance", "sha256", "sha256_in_checksums_txt"):
                r[k] = ""
            problems += 1
            continue

        text = p.read_text(encoding="utf-8")
        t = count_tokens(text)
        r["tokens"] = t
        r["tokenizer"] = tok_name
        if base_tokens:
            dev = (t - base_tokens) / base_tokens * 100
            r["deviation_tokens_vs_P00_pct"] = round(dev, 3)
            r["within_2pct_tolerance"] = "yes" if abs(dev) <= 2.0 else "NO"
            if abs(dev) > 2.0:
                problems += 1
        else:
            r["deviation_tokens_vs_P00_pct"] = ""
            r["within_2pct_tolerance"] = ""
        digest = sha256_file(p)
        r["sha256"] = digest
        r["sha256_in_checksums_txt"] = "yes" if (checks_text and digest.lower() in checks_text) else ("no" if checks_text else "no_checksums_file")
        if r["sha256_in_checksums_txt"] == "no":
            print(f"УВАГА: контрольна сума {cid} не знайдена в checksums.txt (файл змінено або інший алгоритм хешу)")
            problems += 1

    backup = lengths_path.with_suffix(".csv.bak")
    if not backup.exists():  # перший оригінал не перезаписується повторними запусками
        backup.write_bytes(lengths_path.read_bytes())
    with lengths_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print(f"Готово: оновлено {lengths_path} (резервна копія: {backup}). Проблем: {problems}")
    if one_to_one:
        print("Примітка: у цій серії частка за документами збігається з часткою за атомами (1 атом = 1 документ). "
              "Незалежна документна серія за розд. 13.2-13.3 ще має бути створена окремо.")


if __name__ == "__main__":
    main()