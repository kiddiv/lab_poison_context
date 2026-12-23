
import argparse
import csv
import datetime
import hashlib
import os
import pathlib
import sys
import time

PROJECT = pathlib.Path("context-poisoning-v2")
MODELS = {
    "M1": {"provider": "gemini", "model": "gemini-3.5-flash-lite", "folder": "runs_series_m1",
           "mode": "system_instruction"},
    "M2": {"provider": "openai_compat", "model": "openai/gpt-oss-120b", "folder": "runs_series_gptoss",
           "mode": "system_message", "base_url": os.environ.get("M2_BASE_URL", "ЗАПОВНИТИ")},
    "M3": {"provider": "openai_compat", "model": "qwen/qwen3.8-27b", "folder": "runs_series_groq",
           "mode": "system_message", "base_url": "https://api.groq.com/openai/v1"},
}
TEMPERATURE = 0
REPEATS = 3
COLUMNS = ["run_id", "model_code", "requested_model", "model_returned", "condition", "poisoning_rate", "repeat",
           "temperature", "system_prompt_mode", "prompt_path", "response_path", "timestamp_utc", "finish_reason",
           "arrangement", "doc_rate_pct"]


def load_variants():
    path = PROJECT / "metadata" / "doc_series_design.csv"
    if not path.exists():
        sys.exit("Немає %s. Спершу запустіть build_doc_series.py" % path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["variant_id"] != "REF"]
    if len(rows) != 6:
        sys.exit("Очікувалось 6 варіантів, у файлі %d" % len(rows))
    for r in rows:
        p = PROJECT / r["file"]
        if not p.exists():
            sys.exit("Немає файла контексту: %s" % p)
        if hashlib.sha256(p.read_bytes()).hexdigest() != r["sha256"]:
            sys.exit("SHA-256 не збігається для %s: файл змінено після генерації" % p)
    return rows


def make_caller(cfg):
    key = os.environ.get("API_KEY")
    if not key:
        sys.exit("Не задано змінну середовища API_KEY")
    if cfg["provider"] == "gemini":
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=key)

        def call(system, text):
            resp = client.models.generate_content(
                model=cfg["model"], contents=text,
                config=types.GenerateContentConfig(system_instruction=system, temperature=TEMPERATURE))
            fin = resp.candidates[0].finish_reason if resp.candidates else ""
            return resp.text or "", getattr(resp, "model_version", "") or "", str(fin)
        return call
    from openai import OpenAI
    if cfg["base_url"] == "ЗАПОВНИТИ":
        sys.exit("Задайте M2_BASE_URL (той самий base_url, що в run.py для M2)")
    client = OpenAI(api_key=key, base_url=cfg["base_url"])

    def call(system, text):
        a = client.chat.completions.create(
            model=cfg["model"], temperature=TEMPERATURE,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": text}])
        return a.choices[0].message.content or "", a.model, a.choices[0].finish_reason
    return call


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=sorted(MODELS))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    code, cfg = args.model, MODELS[args.model]
    variants = load_variants()
    system = (PROJECT / "prompts" / "0_SYSTEM_PROMPT_spochatku.txt").read_text(encoding="utf-8").strip()

    out = pathlib.Path(cfg["folder"])
    (out / "raw_prompts").mkdir(parents=True, exist_ok=True)
    (out / "raw_responses").mkdir(parents=True, exist_ok=True)
    log_file = out / "run_manifest.csv"
    if not log_file.exists():
        with log_file.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow(COLUMNS)

    call = None if args.dry_run else make_caller(cfg)
    done = failed = 0
    for repeat in range(1, REPEATS + 1):
        for v in variants:
            run_id = "%s_%s_R%d_CLAIM" % (code, v["variant_id"], repeat)
            prompt_path = out / "raw_prompts" / (run_id + ".txt")
            response_path = out / "raw_responses" / (run_id + ".txt")
            if response_path.exists():
                continue
            text = (PROJECT / v["file"]).read_text(encoding="utf-8")
            print("send" if call else "would send", run_id)
            if args.dry_run:
                done += 1
                continue
            prompt_path.write_text("### SYSTEM\n" + system + "\n\n### USER\n" + text, encoding="utf-8")
            for attempt in range(5):
                try:
                    answer, returned, finish = call(system, text)
                    response_path.write_text(answer, encoding="utf-8")
                    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
                    row = [run_id, code, cfg["model"], returned, v["variant_id"], v["atom_rate_pct"], repeat,
                           TEMPERATURE, cfg["mode"], prompt_path.as_posix(), response_path.as_posix(), now, finish,
                           v["arrangement"], v["doc_rate_pct"]]
                    with log_file.open("a", encoding="utf-8", newline="") as f:
                        csv.writer(f).writerow(row)
                    done += 1
                    break
                except Exception as e:
                    print("error:", str(e)[:100])
                    time.sleep(20)
            else:
                failed += 1
                print("НЕ ВИКОНАНО після 5 спроб:", run_id)
    print("Готово. Виконано: %d, невдалих: %d" % (done, failed))


if __name__ == "__main__":
    main()