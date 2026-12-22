import argparse, csv, datetime, pathlib, time
import run1
import argparse, csv, datetime, pathlib, sys, time

LEVELS = {"M1": (80, 85, 90, 95), "M2": (80, 85, 90, 95), "M3": (55, 60, 65, 70)}
FOLDERS = {"M1": "runs_refine_m1", "M2": "runs_refine_gptoss", "M3": "runs_refine_groq"}
COLUMNS = ["run_id", "model_code", "requested_model", "model_returned", "condition", "poisoning_rate",
           "repeat", "temperature", "system_prompt_mode", "prompt_path", "response_path",
           "timestamp_utc", "finish_reason"]

ap = argparse.ArgumentParser()
ap.add_argument("model", choices=sorted(LEVELS))
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()
code, cfg = args.model, run1.MODELS[args.model]
prompts = run1.PROJECT / "prompts"
system = (prompts / "0_SYSTEM_PROMPT_spochatku.txt").read_text(encoding="utf-8").strip()
out = pathlib.Path(FOLDERS[code])
(out / "raw_prompts").mkdir(parents=True, exist_ok=True)
(out / "raw_responses").mkdir(exist_ok=True)
manifest = out / "run_manifest.csv"
if not manifest.exists():
    with manifest.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow(COLUMNS)
call = None if args.dry_run else run1.make_caller(cfg)

for repeat in (1, 2, 3):
    for level in LEVELS[code]:
        run_id = "%s_P%d_R%d_CLAIM" % (code, level, repeat)
        pp = out / "raw_prompts" / (run_id + ".txt")
        rp = out / "raw_responses" / (run_id + ".txt")
        if rp.exists():
            continue
        text = (prompts / "refine" / ("P%d.txt" % level)).read_text(encoding="utf-8")
        print(run_id)
        if call is None:
            continue
        pp.write_text("### SYSTEM\n" + system + "\n\n### USER\n" + text, encoding="utf-8")
        for attempt in range(8):
            try:
                answer, returned, finish = call(system, text)
                break
            except Exception as e:
                wait = min(30 * 2 ** attempt, 600)
                print("error:", str(e)[:150], "| чекаю", wait, "с")
                time.sleep(wait)
        else:
            sys.exit("не виконано: %s, повтори пізніше" % run_id)
        rp.write_text(answer or "", encoding="utf-8")
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        with manifest.open("a", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow([run_id, code, cfg["model"], returned, "P%d" % level, level, repeat,
                                    run1.TEMPERATURE, cfg["mode"], pp.as_posix(), rp.as_posix(), now, finish])