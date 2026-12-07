import pathlib, re
from spylls.hunspell import Dictionary

d = Dictionary.from_files(r"C:\Program Files\texstudio\dictionaries\ru_RU-Russian")
ROOT = pathlib.Path(r"R:\Aspa\docs\Материалы\Реферат по философии")
files = sorted((ROOT / "manuscript").glob("0*.md"))
bad = {}
for path in files:
    for i, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        for w in re.findall(r"[А-Яа-яЁё][А-Яа-яЁё-]{1,}", line):
            core = w.strip("-").replace("ё", "е").replace("Ё", "Е")
            if not core:
                continue
            parts = [p for p in core.split("-") if p]
            if all(d.lookup(p) for p in parts):
                continue
            if d.lookup(core):
                continue
            bad.setdefault(w, []).append(path.name + ":" + str(i))
out = "unknown: %d\n" % len(bad) + "\n".join(w + "\t" + ",".join(ls) for w, ls in sorted(bad.items()))
(ROOT / "build" / "spell-report.txt").write_text(out, encoding="utf-8")
print(out[:2500])
