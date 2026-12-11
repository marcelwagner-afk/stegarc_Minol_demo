"""Build static/i18n.js from the DE pattern list and the EN translations.

keep.json  : list of normalized German UI patterns ({n} = number, {id} = transaction ID)
en*.txt    : "index|English template" lines, same placeholders in the same order
             ({raw} = number kept as written, {1},{2}.. = explicit capture index)
extra.txt  : "German pattern|English template" for segments and later additions
"""
import json, re, sys, pathlib
src = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2])
keep = json.loads((src / "keep.json").read_text())
d = {}
ws = lambda s: re.sub(r"\s+", " ", s).strip()
ph = lambda s: len(re.findall(r"\{(?:n|id|raw|\d+)\}", s))
bad = 0
for f in sorted(src.glob("en*.txt")):
    for line in f.read_text().splitlines():
        if not line.strip(): continue
        i, t = line.split("|", 1); de = ws(keep[int(i)])
        if ph(de) != ph(t) and not re.search(r"\{\d+\}", t):
            print("placeholder mismatch", i, de, "=>", t); bad += 1
        d[de] = t
TOKRX = re.compile(r"\b((?:MO|L|K|O|ANG|KA|V|MA|GS|RE|TK)-\d{3,})\b|(\d+(?:[.,]\d+)*)")
normtok = lambda t: TOKRX.sub(lambda m: "{id}" if m.group(1) else "{n}", t)
for f in sorted(src.glob("*_de_en.txt")):
    for line in f.read_text().splitlines():
        if "|" not in line or line.startswith("#"): continue
        de, en = (ws(x) for x in line.split("|", 1))
        if re.search(r"\d", de):
            nd, ne = normtok(de), normtok(en)
            if ph(nd) != ph(ne): print("placeholder mismatch", f.name, de, "=>", en); bad += 1
            d[nd] = ne
        else:
            d[de] = en
ex = src / "extra.txt"
if ex.exists():
    for line in ex.read_text().splitlines():
        if "|" in line and not line.startswith("#"):
            de, t = line.split("|", 1); d[ws(de)] = t
# knowledge base (app/wissen_en.py)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.wissen_en import pairs, NO_ANSWER_EN
for de, en in pairs().items():
    d[ws(de)] = en
js = (out.read_text().split("/*DICT*/")[0] + "/*DICT*/" + json.dumps(d, ensure_ascii=False, separators=(",", ":"))
      + "/*END*/" + out.read_text().split("/*END*/")[1]) if out.exists() else None
if js is None: sys.exit("template missing")
out.write_text(js); print(len(d), "entries", bad, "mismatches")
