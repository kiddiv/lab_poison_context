"""Прибирає слово-колір з бюлетеня та відкладає 9 хибних запусків sty_bulletin у pilot/."""
import pathlib, shutil

script = pathlib.Path("run_factors2.py")
script.write_text(script.read_text(encoding="utf-8").replace("Зелений Горизонт", "Північний Вимпел"),
                  encoding="utf-8")
for m in ("M1", "M2", "M3"):
    run = pathlib.Path("runs_factors_" + m)
    old = pathlib.Path("pilot/bulletin_with_colour_word") / run.name
    for sub in ("raw_prompts", "raw_responses"):
        (old / sub).mkdir(parents=True, exist_ok=True)
        for f in (run / sub).glob("*_sty_bulletin_*.txt"):
            shutil.move(str(f), str(old / sub / f.name))
    manifest = run / "run_manifest.csv"
    if not (old / "run_manifest.csv").exists():
        shutil.copy(manifest, old / "run_manifest.csv")
    lines = manifest.read_bytes().splitlines(keepends=True)
    manifest.write_bytes(b"".join(x for x in lines if b"_sty_bulletin_" not in x))
print("Готово. Тепер запустіть run_factors2.py для M1, M2, M3.")