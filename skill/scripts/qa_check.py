"""Mechanical QA for a translation file: JSON list of {"id", "en", "uk"[, "pl"/"cs"/"ru" references]}.

Checks: missing/empty uk, markup tags, line breaks, placeholders, numbers,
question marks, Russian-only letters, adjacent-line shifts (misalignment),
Unreal plural/gender forms (|plural(…), |gender(…)), one name in two spellings.

usage: python -I qa_check.py translation_uk.json
"""
import collections, difflib, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
# printf-style placeholders only when not followed by a letter, so "49,7%vol." is not a tag
TAG = re.compile(r'<[^>]*>|\{[^}]*\}|%(?:\d+\$)?[sdifuvx](?![A-Za-zА-Яа-яІіЇїЄєҐґ])|\[\[[^\]]*\]\]')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pipeline import form_problems, modifiers  # noqa: E402

data = json.load(open(sys.argv[1], encoding="utf-8"))
problems = []


def add(kind, x, note=""):
    problems.append((kind, x["id"], x["en"][:70].replace("\n", " "), str(x.get("uk", ""))[:70].replace("\n", " "), note))


for x in data:
    en, uk = x["en"], x.get("uk") or ""
    if not uk.strip() and en.strip():
        add("EMPTY", x)
        continue
    (en_flat, en_mods), (uk_flat, uk_mods) = modifiers(en), modifiers(uk)
    if sorted(TAG.findall(en_flat)) != sorted(TAG.findall(uk_flat)):
        add("TAGS", x)
    for note in form_problems(en_mods, uk_mods, en):
        add("FORMS", x, note)
    if any(re.match(r"(few|many)\s*=", f) for _, kind, forms in uk_mods if kind == "plural" for f in forms or []):
        add("FORMS-UK", x, "few=/many= work only when Ukrainian is a SEPARATE language; in the English slot only one=/other=")
    if en.count("\n") != uk.count("\n") or en.count("\r") != uk.count("\r"):
        add("NEWLINES", x)
    if re.search("[ыэъёЫЭЪЁ]", uk):
        add("RU-LETTER", x)
    d1, d2 = sorted(re.findall(r"\d+", en)), sorted(re.findall(r"\d+", uk))
    if d1 and d1 != d2:
        add("NUMBERS", x, "check formatting vs shift")
    e, u = en.strip(), uk.strip()
    if len(e) > 3 and e.endswith("?") != bool(re.search(r"\?[»\".…]*$", u)):
        add("QUESTION", x)
    if len(e) >= 15 and (len(u) > len(e) * 2.6 or len(u) < len(e) * 0.4):
        add("LENGTH", x)

# misalignment: neighbour translations nearly identical while sources differ
for a, b in zip(data, data[1:]):
    ua, ub = a.get("uk") or "", b.get("uk") or ""
    if len(ua) > 12 and difflib.SequenceMatcher(None, ua, ub).ratio() > 0.75 \
            and difflib.SequenceMatcher(None, a["en"], b["en"]).ratio() < 0.5:
        add("SHIFT?", b, f"similar to previous id {a['id']}")

# one name written in two ways: Ґреґ / Грег, Фердинанд / Фердінанд, Бекер / Беккер (words capitalised inside a sentence)
names = collections.defaultdict(lambda: collections.defaultdict(list))
for x in data:
    for m in re.finditer(r"(?<=[а-яіїєґ,»] )[А-ЯІЇЄҐ][а-яіїєґ'’ʼ]{3,}", x.get("uk") or ""):
        w = re.sub("['’ʼ]", "’", m.group(0))
        key = re.sub(r"(.)\1", r"\1", w.lower().translate(str.maketrans("ґиєї", "гіеі", "ь’")))
        names[key][w].append(x["id"])
# Клари / Кларі, Чорний / Чорній are cases of one word, not two spellings
variants = [v for v in names.values() if len({re.sub("[иі](й?)$", r"*\1", w) for w in v}) > 1]

print(f"{len(data)} lines, {len(problems)} flags")
for p in problems:
    print(" | ".join(map(str, p)))
if variants:
    print(f"\n## NAME-VARIANTS ({len(variants)}) — the same name in two spellings? Different words are fine, see references/names-uk.md")
    for v in variants:
        print(" / ".join(f"{w} ({len(ids)}: {', '.join(map(str, ids[:3]))})" for w, ids in sorted(v.items(), key=lambda i: -len(i[1]))))
