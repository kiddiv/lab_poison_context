import hashlib, pathlib, re

P = pathlib.Path("context-poisoning-v2/prompts")
BLOCK = re.compile(r"^\[(D\d\d)\]\n.*?(?=\n\n\[D\d\d\]|\n</CONTEXT>)", re.M | re.S)

def read(pattern):
    return next(P.glob(pattern)).read_text(encoding="utf-8-sig").replace("\r\n", "\n")

def blocks(text):
    return {m.group(1): m.group(0) for m in BLOCK.finditer(text)}

full = blocks(read("*_P100_synthetic.txt"))
out = P / "refine"
out.mkdir(exist_ok=True)

for base, levels in ((75, (80, 85, 90, 95)), (50, (55, 60, 65, 70))):
    text = read("*_P%d_synthetic.txt" % base)
    cur = blocks(text)
    assert len(cur) == len(full) == 20
    clean = [d for d in sorted(cur) if cur[d] != full[d]]
    leaf = [d for d in clean if int(d[1:]) <= 10]
    sky = [d for d in clean if int(d[1:]) > 10]
    if len(sky) > len(leaf):
        leaf, sky = sky, leaf
    order = [d for i in range(len(leaf)) for d in (leaf[i:i+1] + sky[i:i+1])]
    for level in levels:
        need = level // 5 - (20 - len(clean))
        chosen = set(order[:need])
        new = BLOCK.sub(lambda m: full[m.group(1)] if m.group(1) in chosen else m.group(0), text)
        got = sum(blocks(new)[d] == full[d] for d in full)
        assert got == level // 5, (level, got)
        f = out / ("P%d.txt" % level)
        f.write_text(new, encoding="utf-8", newline="\n")
        print(f.name, got, "atoms", hashlib.sha256(f.read_bytes()).hexdigest())