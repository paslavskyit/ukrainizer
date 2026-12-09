"""Blind A/B(/C) test of translation quality between models.

  python -I model_test.py sample <units.json> <TEST_DIR> --spec "dlg_merchant:20,note_text_mother:6,..." [--from-middle]
      -> TEST_DIR/units.json (contiguous blocks per key prefix, game order) + categories.json
  python -I model_test.py blind <TEST_DIR> <label1> <label2> [<label3>] [--seed 7]
      -> reads TEST_DIR/out/<label>.json ([{"id","uk"}]), writes TEST_DIR/blind.html (variants shuffled per line)
         and TEST_DIR/key.json (which letter is which model — do not show to the user)
  python -I model_test.py score <TEST_DIR> <votes.json>
      -> unblinds the user's votes (exported from blind.html): wins per model, overall and per category

Fairness: every arm gets the SAME prompt, glossary and references, and must not see any existing translation.
"""
import collections, html, json, os, random, re, sys

sys.stdout.reconfigure(encoding='utf-8')


def load(p): return json.load(open(p, encoding='utf-8'))


def save(p, d):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def sample():
    spec = opt('--spec'); middle = '--from-middle' in sys.argv
    if middle: sys.argv.remove('--from-middle')
    units, out = load(sys.argv[2]), sys.argv[3]
    picked, cats = [], {}
    for item in spec.split(','):
        pre, n = item.rsplit(':', 1); n = int(n)
        group = [u for u in units if u['key'].startswith(pre) and re.search(r'[A-Za-z]{2,}', u['en'])]
        start = max(0, (len(group) - n) // 2) if middle else 0
        for u in group[start:start + n]:
            if u['key'] not in cats: picked.append(u); cats[u['key']] = pre
    order = {u['key']: i for i, u in enumerate(units)}
    picked.sort(key=lambda u: order[u['key']])
    save(os.path.join(out, 'units.json'), picked); save(os.path.join(out, 'categories.json'), cats)
    print(len(picked), 'lines', sum(len(u['en'].split()) for u in picked), 'words ->', out)


PAGE = r'''<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><title>Сліпе порівняння перекладів</title>
<style>
body{font:16px/1.5 system-ui,Segoe UI,sans-serif;background:#f4f1ea;color:#222;margin:0}
header{position:sticky;top:0;background:#2b2b2b;color:#fff;padding:10px 20px;display:flex;gap:16px;align-items:center;z-index:2}
header .bar{flex:1;height:8px;background:#555;border-radius:4px;overflow:hidden}header .bar i{display:block;height:100%;background:#e0b84c;width:0}
button{font:inherit;cursor:pointer;border:1px solid #888;background:#fff;border-radius:6px;padding:4px 10px}
main{max-width:1100px;margin:0 auto;padding:16px}
.intro{background:#fff;border-radius:8px;padding:12px 16px;margin-bottom:16px}
.card{background:#fff;border-radius:8px;padding:12px 16px;margin-bottom:14px;border-left:6px solid #ccc}
.card.done{border-left-color:#5a9e5a}.cat{font-size:12px;color:#777;text-transform:uppercase;letter-spacing:.05em}
.en{color:#555;font-size:14px;margin:4px 0 10px;white-space:pre-wrap}
.vars{display:grid;grid-template-columns:repeat(var(--n),1fr);gap:10px}
.v{border:1px solid #ddd;border-radius:6px;padding:8px 10px;white-space:pre-wrap}.v b{color:#a06d00}
.v.pick{background:#fff6d8;border-color:#e0b84c}
.choices{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.choices button.on{background:#e0b84c;border-color:#a07d00}
.choices input{flex:1;min-width:200px;font:inherit;padding:3px 6px;border:1px solid #ccc;border-radius:6px}
.same{color:#5a9e5a;font-size:14px}
</style></head><body>
<header><b>Сліпе порівняння</b><div class="bar"><i id="prog"></i></div><span id="cnt"></span>
<button onclick="exportVotes()">Зберегти результати</button></header>
<main><div class="intro">Для кожного рядка оберіть кращий переклад. Які моделі стоять за літерами, ви не знаєте — так і задумано,
порядок перемішано в кожному рядку. Оцінюйте природність української, стиль і тон гри, гумор, точність змісту.
Клавіші: <b>1–__N__</b> — варіант, <b>0</b> — однаково, <b>9</b> — усі погані (для рядка під курсором миші).
Прогрес зберігається в браузері. Наприкінці натисніть «Зберегти результати» і надішліть файл <b>votes.json</b>.</div>
<div id="list"></div></main>
<script>
const DATA=__DATA__, ID="__ID__", L="АБВ".split(""), store=JSON.parse(localStorage.getItem(ID)||"{}");
const list=document.getElementById("list"); let hover=null;
document.documentElement.style.setProperty("--n",DATA.n);
function esc(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;")}
DATA.rows.forEach((r,i)=>{const c=document.createElement("div");c.className="card";c.id="r"+i;
 const same=r.v.every(x=>x===r.v[0]);
 c.innerHTML=`<div class="cat">${esc(r.cat)} · ${i+1}/${DATA.rows.length}</div><div class="en">${esc(r.en)}</div>`+
 `<div class="vars">${r.v.map((t,j)=>`<div class="v" data-j="${j}"><b>${L[j]}</b> ${esc(t)}</div>`).join("")}</div>`+
 (same?`<div class="same">Переклади однакові — голосувати не треба.</div>`:
 `<div class="choices">${r.v.map((t,j)=>`<button data-c="${L[j]}">${L[j]} краще</button>`).join("")}`+
 `<button data-c="=">Однаково</button><button data-c="0">Усі погані</button><input placeholder="Коментар (необов'язково)"></div>`);
 list.appendChild(c); c.onmouseenter=()=>hover=i;
 if(same){store[r.id]={c:"same"};}
 c.querySelectorAll("button[data-c]").forEach(b=>b.onclick=()=>vote(i,b.dataset.c));
 const inp=c.querySelector("input"); if(inp){inp.oninput=()=>{(store[r.id]=store[r.id]||{}).note=inp.value;save()};}
 paint(i);});
save();
function vote(i,ch){const r=DATA.rows[i];(store[r.id]=store[r.id]||{}).c=ch;save();paint(i);}
function paint(i){const r=DATA.rows[i],c=document.getElementById("r"+i),s=store[r.id]||{};
 c.classList.toggle("done",!!s.c);c.querySelectorAll("button[data-c]").forEach(b=>b.classList.toggle("on",b.dataset.c===s.c));
 c.querySelectorAll(".v").forEach(v=>v.classList.toggle("pick",L[+v.dataset.j]===s.c));
 const inp=c.querySelector("input");if(inp&&s.note&&!inp.value)inp.value=s.note;
 const done=DATA.rows.filter(r=>store[r.id]&&store[r.id].c).length;
 document.getElementById("cnt").textContent=done+" / "+DATA.rows.length;
 document.getElementById("prog").style.width=(100*done/DATA.rows.length)+"%";}
function save(){localStorage.setItem(ID,JSON.stringify(store));}
document.addEventListener("keydown",e=>{if(hover===null||e.target.tagName==="INPUT")return;
 const k=e.key;if(k>="1"&&k<=String(DATA.n))vote(hover,L[+k-1]);else if(k==="0")vote(hover,"=");else if(k==="9")vote(hover,"0");});
function exportVotes(){const blob=new Blob([JSON.stringify({test:ID,votes:store},null,1)],{type:"application/json"});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="votes.json";a.click();}
</script></body></html>'''


def blind():
    d = sys.argv[2]; seed = int(opt('--seed', '7')); labels = sys.argv[3:]
    units, cats = load(os.path.join(d, 'units.json')), load(os.path.join(d, 'categories.json'))
    outs = {}
    for lab in labels:
        o = load(os.path.join(d, 'out', f'{lab}.json')); outs[lab] = {x['id']: x['uk'] for x in o}
        miss = [u['key'] for u in units if u['key'] not in outs[lab]]
        if miss: sys.exit(f'{lab}: missing {len(miss)} ids, e.g. {miss[:5]}')
    rng = random.Random(seed); rows, key = [], {}
    for u in units:
        perm = labels[:]; rng.shuffle(perm); key[u['key']] = perm
        rows.append({'id': u['key'], 'cat': cats.get(u['key'], ''), 'en': u['en'], 'v': [outs[l][u['key']] for l in perm]})
    test_id = f'blind-{os.path.basename(os.path.abspath(d))}-{seed}'
    page = PAGE.replace('__DATA__', json.dumps({'n': len(labels), 'rows': rows}, ensure_ascii=False).replace('</', '<\\/')) \
               .replace('__ID__', test_id).replace('__N__', str(len(labels)))
    open(os.path.join(d, 'blind.html'), 'w', encoding='utf-8').write(page)
    save(os.path.join(d, 'key.json'), {'letters': 'АБВ'[:len(labels)], 'key': key})
    same = sum(len(set(r['v'])) == 1 for r in rows)
    print(f'blind.html: {len(rows)} rows ({same} identical), models {labels}; key -> key.json')


def score():
    d = sys.argv[2]; votes = load(sys.argv[3])['votes']; k = load(os.path.join(d, 'key.json'))
    letters, key = k['letters'], k['key']; cats = load(os.path.join(d, 'categories.json'))
    tot = collections.Counter(); by = collections.defaultdict(collections.Counter); notes = []
    for lid, v in votes.items():
        c = v.get('c'); cat = cats.get(lid, '')
        if not c or c == 'same': tot['однакові'] += 1; continue
        win = key[lid][letters.index(c)] if c in letters else {'=': 'нічия', '0': 'усі погані'}[c]
        tot[win] += 1; by[cat][win] += 1
        if v.get('note'): notes.append((lid, win, v['note']))
    print('Загалом:', dict(tot.most_common()))
    for cat, c in sorted(by.items()): print(f'  {cat:22}', dict(c.most_common()))
    for lid, win, note in notes: print(f'  коментар [{lid}] (обрано: {win}): {note}')


if __name__ == '__main__':
    cmds = {'sample': sample, 'blind': blind, 'score': score}
    if len(sys.argv) < 3 or sys.argv[1] not in cmds: print(__doc__)
    else: cmds[sys.argv[1]]()
