"""EstimatesService operations for Studio."""
import os, re, subprocess, sys, time
import providers as PV
import units as UNITS


class EstimatesService:
    def __init__(self, app):
        self.app = app

    def run_script(self, args, timeout=600):
        r = subprocess.run([sys.executable, '-I'] + args, capture_output=True, timeout=timeout, creationflags=0x08000000,
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        return (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')

    def estimate(self, pid, cx):
        p = self.app.load_project(pid); d = self.app.details(pid)
        if not d['source_words']: return 'Обсяг тексту ще невідомий — ШІ порахує його на етапі аналізу.'
        args, note = self.app.estimate_args(p, d, cx, d['local']['mode'])
        return self.app.run_script(args) + note

    def cx_guess(self, p):
        eng = (p.get('engine') or '').lower()
        return 'complex' if 'gamemaker' in eng else 'medium' if 'unreal' in eng or 'unity' in eng else 'simple'

    def mode_prices(self, pid):
        """The forecast of the whole project for each choice of «Хто перекладає цю гру»: {mode: {usd, gpu, other, stages}}, None before analysis.
        stages — the main AI's part by stage; the coordinator's work (analysis, test mod, build, release) is not split by them.
        usd — the main AI (API equivalent); gpu — time of the graphics card (Ollama); other — real money of a cloud provider."""
        p = self.app.load_project(pid); d = self.app.details(pid); w = d['source_words']
        if not w: return None
        key = ('modeprice', pid, w, d['local']['provider'], d['local']['model'], int(time.time() // 600))
        def run():
            out = {}
            for mode in self.app.MODES:
                txt = self.app.run_script(self.app.estimate_args(p, d, self.app.cx_guess(p), mode)[0])
                tot = re.search(r'^РАЗОМ.*?([\d.]+)\s*$', txt, re.M); gpu = re.search(r'≈ ([\d,]+ год|\d+ хв) роботи відеокарти', txt); oth = re.search(r': ≈ \$([\d.]+) справжніх грошей', txt)
                out[mode] = {'usd': float(tot.group(1)) if tot else None, 'gpu': gpu.group(1) if gpu else '', 'other': float(oth.group(1)) if oth else None,
                             'stages': {k: float(m.group(1)) for k, t in self.app.ROLE_STAGE.items() if (m := re.search(rf'^{t} {{2,}}.*?([\d.]+)\s*$', txt, re.M))}}
            return out
        return self.app.cached(key, 0, run)

    def estimate_args(self, p, d, cx, mode):
        """Arguments of cost_estimate.py for this project if `mode` translated it, and a note on how the provider's part was counted."""
        w = d['source_words']; pid = p['id']
        args = [os.path.join(self.app.SKILL, 'scripts', 'cost_estimate.py'), 'estimate', str(w), '--complexity', cx]; note = ''
        if mode != 'claude':
            part = w
            if mode == 'mixed':
                us = [x for x in ({**(r['unit'] or {}), 'en': r['en']} for r in self.app.project_data(p['dir'])['rows'] if r['unit']) if x['en']]
                talk = [UNITS.spoken(x, p.get('spoken')) for x in us]; whole = sum(self.app.words(x['en']) for x in us)
                if us and any(talk) and not all(talk): part = round(w * sum(self.app.words(x['en']) for x, t in zip(us, talk) if not t) / max(1, whole))
                else: part = w // 2; note = '\nЯку частину візьме локальна модель, ще не видно (це вирішить поділ рядків), тож узято половину.'
            prov = d['local']['provider']
            if prov == 'ollama':
                mine = [g for g in self.app.usage(pid) if g['by'] == 'local' and g['words'] > 300]
                args += ['--local-words', str(part)] + (['--local-speed', f'{sum(g["words"] for g in mine) / sum(g["sec"] for g in mine):.2f}'] if mine else [])
            else:
                usd, how = self.app.prov_estimate(prov, d['local']['model'], part); args += ['--local-words', str(part), '--local-name', PV.CATALOG[prov]['title'], '--local-usd', f'{usd:.2f}']
                note += '\n' + how
        return args, note

    def prov_estimate(self, prov, model, words_n):
        """(dollars, how it was counted) for words_n English words through a cloud provider."""
        a = (self.app.spent().get(prov) or {}).get('all') or {}
        if a.get('words', 0) > 300 and a.get('usd') and not a.get('unpriced'):
            return words_n * a['usd'] / a['words'], f'Ціну {PV.CATALOG[prov]["title"]} взято з того, скільки вже коштував переклад ({self.app.fmt_n(a["words"])} слів).'
        pr = self.app.prov_price(self.app.prov_cfg(prov), model)
        if not pr: return 0.0, f'Ціни моделі «{model}» Studio не знає: впишіть її в налаштуваннях Studio (шестерня внизу бічної панелі), щоб бачити гроші.'
        # a rough guess until this provider has translated something (not measured yet): per English word about 6 tokens of request
        # (rules, glossary, references, the lines before) and 2.5 of answer (Ukrainian takes more tokens than English)
        return words_n * (6 * pr[0] + 2.5 * pr[1]) / 1e6, f'Ціна {PV.CATALOG[prov]["title"]} приблизна: за ціною моделі, бо цей провайдер ще нічого не перекладав.'

    def fmt_n(self, n): return f'{n:,}'.replace(',', ' ')

    def actual_sessions(self, pid):
        p = self.app.load_project(pid); out = []
        for f in self.app.project_sessions(p):
            txt = self.app.cached('actual:' + f, self.app.mtime(f), lambda: self.app.run_script([os.path.join(self.app.SKILL, 'scripts', 'cost_estimate.py'), 'actual', f]))
            m = re.search(r'РАЗОМ.*?\$\s*([\d.]+)', txt)
            out.append({'session': os.path.basename(f)[:8], 'date': time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(f))),
                        'usd': float(m.group(1)) if m else None, 'report': txt})
        return out
