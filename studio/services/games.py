"""GamesService operations for Studio."""
import glob, os, re, time


class GamesService:
    def __init__(self, app):
        self.app = app

    def has_letters(self, s): return bool(re.search(r'[A-Za-zÀ-ÿ]{2,}', str(s)))

    def vdf_pairs(self, text): return re.findall(r'"([^"]+)"\s+"([^"]*)"', text)

    def steam_games(self):
        libs = [self.app.STEAM]
        for vdf in (os.path.join(self.app.STEAM, 'steamapps', 'libraryfolders.vdf'), os.path.join(self.app.STEAM, 'config', 'libraryfolders.vdf')):
            if os.path.exists(vdf):
                libs += [os.path.normpath(v.replace('\\\\', '\\')) for k, v in self.app.vdf_pairs(open(vdf, encoding='utf-8', errors='replace').read()) if k == 'path']
        out, seen = [], set()
        for lib in dict.fromkeys(libs):
            for acf in glob.glob(os.path.join(lib, 'steamapps', 'appmanifest_*.acf')):
                d = dict(self.app.vdf_pairs(open(acf, encoding='utf-8', errors='replace').read()))
                appid = d.get('appid')
                if not appid or appid in seen or appid == '228980': continue
                seen.add(appid)
                path = os.path.join(lib, 'steamapps', 'common', d.get('installdir', ''))
                if os.path.isdir(path):
                    out.append({'store': 'steam', 'appid': appid, 'title': d.get('name', appid), 'path': path, 'build': d.get('buildid', '')})
        return out

    def epic_games(self):
        out = []
        for f in glob.glob(os.path.join(self.app.EPIC_MANIFESTS, '*.item')):
            d = self.app.jload(f, {})
            if d.get('InstallLocation') and os.path.isdir(d['InstallLocation']):
                out.append({'store': 'epic', 'appid': d.get('CatalogItemId', ''), 'title': d.get('DisplayName', ''),
                            'path': d['InstallLocation'], 'build': d.get('AppVersionString', '')})
        return out

    def gog_games(self, winreg=None):
        if winreg is None: import winreg
        out = []
        try: root = winreg.OpenKey(*self.app.GOG_KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_32KEY)
        except OSError: return out
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    name = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, name) as k: v = {n.lower(): str(x) for n, x, _ in (winreg.EnumValue(k, j) for j in range(winreg.QueryInfoKey(k)[1]))}
                except OSError: continue
                if v.get('dependson') or not os.path.isdir(v.get('path') or ''): continue  # an add-on lies in the folder of its game
                out.append({'store': 'gog', 'appid': v.get('gameid') or name, 'title': v.get('gamename') or os.path.basename(os.path.normpath(v['path'])),
                            'path': os.path.normpath(v['path']), 'build': v.get('buildid') or v.get('ver') or ''})
        return out

    def installed_games(self):
        return self.app.cached('games', int(time.time() // 60), lambda: self.app.steam_games() + self.app.epic_games() + self.app.gog_games())

    def folder_game(self, path):
        """A folder chosen by hand -> {store, appid, title, path}: a game of a store we know, else the best guess of its name."""
        same, inside = os.path.normcase(os.path.normpath(path)), lambda pat: sorted(glob.glob(os.path.join(glob.escape(path), pat)))
        for g in self.app.installed_games():
            if os.path.normcase(os.path.normpath(g['path'])) == same: return {k: g[k] for k in ('store', 'appid', 'title', 'path')}
        for f in inside('goggame-*.info'):
            x = self.app.jload(f, {})
            if isinstance(x, dict) and x.get('name') and str(x.get('rootGameId') or x.get('gameId')) == str(x.get('gameId')):
                return {'store': 'gog', 'appid': str(x.get('gameId') or ''), 'title': str(x['name']), 'path': path}
        title = ''
        for f in inside('*_Data/app.info'):  # Unity: the maker, then the game
            with open(f, encoding='utf-8-sig', errors='replace') as h: title = (h.read(2000).splitlines() + ['', ''])[1].strip()
        folder = os.path.basename(os.path.normpath(path)); clean = re.sub(r'[\s_]+', ' ', folder).strip()
        title = title or re.sub(r'[ .-]*\bv?\d+(\.\d+)+\w*$', '', clean, flags=re.I) or folder or 'Гра'  # «game_v1.2» -> «game»
        return {'store': '', 'appid': '', 'title': title[:120], 'path': path}

    def steam_art(self, appid):
        """Paths of Steam library images for an app (new cache layout keeps them in hashed sub-folders)."""
        base = os.path.join(self.app.LIBCACHE, str(appid))
        found = {}
        if os.path.isdir(base):
            for dp, _, fs in os.walk(base):
                for f in fs: found.setdefault(f.lower(), os.path.join(dp, f))
        pick = lambda *names: next((found[n] for n in names if n in found), None)
        return {'portrait': pick('library_600x900_2x.jpg', 'library_600x900.jpg', 'library_capsule.jpg'),
                'hero': pick('library_hero.jpg'), 'logo': pick('logo.png'),
                'header': pick('library_header.jpg', 'header.jpg')}

    def current_build(self, p):
        for g in self.app.installed_games():
            if os.path.normcase(os.path.normpath(g['path'])) == os.path.normcase(os.path.normpath(p.get('game_path', ''))):
                return g['build']
        return ''

    def walk_limited(self, root, depth=5, limit=40000):
        n = 0; root = os.path.normpath(root); base = root.count(os.sep)
        for dp, dns, fns in os.walk(root):
            if dp.count(os.sep) - base >= depth: dns[:] = []
            dns[:] = [d for d in dns if not d.startswith('.') and d.lower() not in ('__pycache__', 'redist', '_commonredist', 'directx')]
            for f in fns:
                n += 1
                if n > limit: return
                yield dp, f

    def detect_engine(self, path):
        ev = []
        def g(*pats): return [x for pat in pats for x in glob.glob(os.path.join(path, pat))]
        if g('data.win', '*/data.win'):
            return 'GameMaker', ['data.win']
        paks = g('*/Content/Paks/*.pak', '*/Content/Paks/*.utoc', 'Content/Paks/*.pak')
        if paks or g('Engine/Binaries'):
            io = any(p.endswith('.utoc') for p in paks)
            ev.append(f'{len(paks)} архівів у Content/Paks' + (' (IoStore .utoc)' if io else ''))
            if g('*/Content/Paks/*Articy*', '*/Content/Articy*'): ev.append('Articy')
            return ('Unreal Engine 5 / 4.26+' if io else 'Unreal Engine 4'), ev
        if g('UnityPlayer.dll', '*_Data/globalgamemanagers', '*_Data/data.unity3d'):
            ver = ''
            for f in g('*_Data/globalgamemanagers', '*_Data/data.unity3d', '*_Data/mainData'):
                try:
                    m = re.search(rb'(20\d\d|6000)\.\d+\.\d+[abfp]\d+', open(f, 'rb').read(4096))
                    if m: ver = m.group(0).decode(); break
                except OSError: pass
            ev.append('IL2CPP' if g('GameAssembly.dll') else 'Mono')
            return ('Unity ' + ver).strip(), ev
        if g('*.pck'): return 'Godot', ['.pck']
        if g('renpy', 'game/*.rpa'): return "Ren'Py", ['renpy']
        if g('www/js/rpg_core.js', 'js/rmmz_core.js'): return 'RPG Maker MV/MZ', ['js/rpg_core']
        if g('Game.rgss3a'): return 'RPG Maker VX Ace', ['Game.rgss3a']
        return 'Невідомо', ['потрібен аналіз гри']

    def scan_game(self, path):
        def run():
            engine, ev = self.app.detect_engine(path)
            langs, fonts, loc_files = set(), 0, []
            for dp, f in self.app.walk_limited(path):
                low = f.lower(); ext = os.path.splitext(low)[1]
                if ext in ('.ttf', '.otf', '.ufont', '.fnt'): fonts += 1
                rel = os.path.relpath(os.path.join(dp, f), path).lower().replace('\\', '/')
                if re.search(r'locali[sz]|/lang|locale|i18n|/text/|strings', '/' + rel):
                    stem = os.path.splitext(low)[0]
                    whole = [t for t in (stem, stem.replace('locale_', ''), stem.split('_')[-1]) if t in self.app.LANGS]
                    toks = whole or [t for t in re.split(r'[_. ]', stem) + rel.split('/')[:-1] if t in self.app.LANGS]
                    for tok in toks: langs.add(self.app.LANG_NORM.get(tok, tok))
                    if ext in ('.json', '.csv', '.txt', '.xml', '.po', '.loc', '.locres', '.tsv'): loc_files.append(rel)
            return {'engine': engine, 'evidence': ev, 'langs': sorted(langs), 'fonts': fonts, 'loc_files': loc_files[:30]}
        return self.app.cached('scan:' + path, int(time.time() // 300), run)

    def quick_source_words(self, path):
        """English word count when the game keeps texts in plain locale files (e.g. GameMaker locale_en.json)."""
        for f in glob.glob(os.path.join(path, '*', 'locale_en.json')) + glob.glob(os.path.join(path, 'Localization', '*en*.json')):
            try:
                import gm_locale
                vals = gm_locale.values(gm_locale.Locale(f).text)
                return sum(self.app.words(v) for v in vals.values() if self.app.has_letters(v)), len(vals), os.path.relpath(f, path)
            except Exception:
                continue
        return None
