"""The description of a release: the top section of CHANGELOG.md and, below it, the sub-versions that come out with it (the same X.Y and
the same day: 0.18.4, 0.18.3 …). With a tag it also checks that the tag is that version.
python -I installer/notes.py [vX.Y.Z] [--out notes.md]"""
import argparse, os, re, sys

for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8')
ap = argparse.ArgumentParser(); ap.add_argument('tag', nargs='?'); ap.add_argument('--out'); a = ap.parse_args()
text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'CHANGELOG.md'), encoding='utf-8').read().replace('\r\n', '\n')
m = re.search(r'(?ms)^## (\d+(?:\.\d+)+)\b.*?(?=^## |\Z)', text)
if not m: sys.exit('у CHANGELOG.md немає жодної версії')
if a.tag and a.tag != 'v' + m[1]: sys.exit(f'тег {a.tag}, а найвищий розділ CHANGELOG.md — {m[1]}: допишіть розділ або виправте тег')
if a.out:
    head = lambda s: (re.match(r'## (\d+\.\d+)', s)[1], s.split('\n', 1)[0].split(' — ')[-1])
    secs = re.findall(r'(?ms)^## \d+(?:\.\d+)+\b.*?(?=^## |\Z)', text); n = next((i for i, s in enumerate(secs) if head(s) != head(secs[0])), len(secs))
    open(a.out, 'w', encoding='utf-8', newline='\n').write('\n\n'.join(s.strip() for s in secs[:n]) + '\n')
print(m[1])
