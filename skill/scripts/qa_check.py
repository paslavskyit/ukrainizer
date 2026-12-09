"""Mechanical QA for a translation file: JSON list of {"id", "en", "uk"[, "pl"/"cs"/"ru" references]}.

Checks: missing/empty uk, markup tags, line breaks, placeholders, numbers,
question marks, Russian-only letters, adjacent-line shifts (misalignment).

usage: python -I qa_check.py translation_uk.json
"""
import difflib, json, re, sys

sys.stdout.reconfigure(encoding="utf-8")
# printf-style placeholders only when not followed by a letter, so "49,7%vol." is not a tag
TAG = re.compile(r'<[^>]*>|\{[^}]*\}|%(?:\d+\$)?[sdifuvx](?![A-Za-zА-Яа-яІіЇїЄєҐґ])|\[\[[^\]]*\]\]')
data = json.load(open(sys.argv[1], encoding="utf-8"))
problems = []


def add(kind, x, note=""):
    problems.append((kind, x["id"], x["en"][:70].replace("\n", " "), str(x.get("uk", ""))[:70].replace("\n", " "), note))


for x in data:
    en, uk = x["en"], x.get("uk") or ""
    if not uk.strip() and en.strip():
        add("EMPTY", x)
        continue
    if sorted(TAG.findall(en)) != sorted(TAG.findall(uk)):
        add("TAGS", x)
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

print(f"{len(data)} lines, {len(problems)} flags")
for p in problems:
    print(" | ".join(map(str, p)))
