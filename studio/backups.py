"""Incremental snapshots. Keep stale files on disk but exclude them on restore."""
import hashlib
import re
import project as PROJ
import os
import shutil
import threading
import time

import pipeline as PL
import share as SH

lock = threading.Lock()


def checksum(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(root):
    files, _ = SH.walk(root, limit=float('inf'), keep=SH.portable)
    return {k: v for k, v in files.items() if k.lower() != 'backup.json'}


def snapshot(p, root, game):
    d = p['dir']; dst = os.path.join(root, f'{p["id"]}.{p.get("uid") or "no-id"}')
    if os.path.realpath(dst).lower().startswith(os.path.realpath(d).lower() + os.sep):
        raise ValueError('Оберіть теку резервних копій поза проєктом')
    files = inventory(d); n = 0; hashes = {}
    if not files: raise ValueError('Немає файлів для резервної копії')
    for rel, (size, mt) in files.items():
        t = os.path.join(dst, *rel.split('/'))
        source = os.path.join(d, rel)
        hashes[rel] = checksum(source)
        try:
            st = os.stat(t)
            if st.st_size == size and st.st_mtime_ns == mt and checksum(t) == hashes[rel]: continue
        except OSError: pass
        SH.copy(os.path.join(d, *rel.split('/')), t); n += 1
        if os.stat(t).st_size != size or checksum(t) != hashes[rel]:
            raise ValueError('Файл змінився під час копіювання: ' + rel)
    PL.save(os.path.join(dst, 'backup.json'), {'uid': p.get('uid', ''), 'name': p['name'], 'title': p['title'], 'store': p.get('store', ''), 'appid': p.get('appid', ''),
                                              'game': game, 'date': time.strftime('%Y-%m-%d %H:%M'), 'files': len(files), 'version': 2, 'sha256': hashes, 'manifest': {k: v[0] for k, v in files.items()}})
    return n


def restore(src, dst, meta, games):
    files = inventory(src)
    # Never copy a path from JSON without checking it against the directory scan.
    hashes = meta.get('sha256')
    if 'version' in meta and meta['version'] != 2:
        raise ValueError('Невідома версія резервної копії')
    if 'version' in meta or hashes is not None:
        if not isinstance(hashes, dict) or not isinstance(meta.get('manifest'), dict) or hashes.keys() != meta['manifest'].keys():
            raise ValueError('Пошкоджено контрольні суми резервної копії')
    if 'manifest' in meta:
        wanted = meta['manifest']
        if not isinstance(wanted, dict) or len(wanted) != meta.get('files'):
            raise ValueError('Пошкоджено перелік файлів резервної копії')
        for rel, size in wanted.items():
            if rel not in files or files[rel][0] != size:
                raise ValueError('Неповна резервна копія. Перевірте файл: ' + rel)
        files = wanted
    if not files: raise ValueError('У резервній копії немає файлів проєкту')
    store = str(meta.get('store') or '').casefold()
    matches = [g for g in games if store and str(g.get('store')).casefold() == store
               and meta.get('appid') and str(g.get('appid')) == str(meta['appid'])]
    game = matches[0] if len(matches) == 1 else None
    os.mkdir(dst)
    try:
        for rel in files:
            SH.copy(os.path.join(src, rel), os.path.join(dst, rel))
            if hashes is not None and checksum(os.path.join(dst, rel)) != hashes[rel]:
                raise ValueError('Помилка SHA-256 у резервній копії: ' + rel)
        if game: PL.save(os.path.join(dst, PL.LOCAL), {'game_path': game['path']})
    except Exception:
        shutil.rmtree(dst, ignore_errors=True)
        raise
    return game


class BackupsService:
    def __init__(self, app):
        self.app = app

    def backup_root(self): return str(PL.soft(os.path.join(PL.APPDATA, 'backup.json')).get('root') or '')

    def backup_one(self, p, root):
        return snapshot(p, root, PROJ.game_key(p))

    def backup_run(self):
        if not lock.acquire(False): return self.app.backup_info()
        try: return self.app._backup_run()
        finally: lock.release()

    def _backup_run(self):
        root = self.app.backup_root()
        if not root or self.app.BACKUP['running']: return self.app.backup_info()
        if not os.path.isdir(root): self.app.BACKUP['error'] = f'Теки для резервних копій немає: {root}'; return self.app.backup_info()
        self.app.BACKUP['running'] = True; self.app.BACKUP['error'] = ''
        try:
            for d in self.app.project_dirs():
                pid = os.path.basename(d)
                try: self.app.BACKUP['done'][pid] = {'t': time.time(), 'n': self.app.backup_one(self.app.load_project(pid), root), 'error': ''}
                except (OSError, ValueError) as e: self.app.BACKUP['done'][pid] = {'t': time.time(), 'n': 0, 'error': str(e)}
            self.app.BACKUP['t'] = time.time()
        finally: self.app.BACKUP['running'] = False
        return self.app.backup_info()

    def backup_loop(self):
        while True:
            time.sleep(60)
            if self.app.backup_root() and time.time() - self.app.BACKUP['t'] > 1800:
                try: self.app.backup_run()
                except Exception: self.app.log_error('backup')

    def backup_info(self):
        bad = {k: v['error'] for k, v in self.app.BACKUP['done'].items() if v['error']}
        return {'root': self.app.backup_root(), 't': self.app.BACKUP['t'] or None, 'running': self.app.BACKUP['running'], 'error': self.app.BACKUP['error'], 'bad': bad,
                'copied': sum(v['n'] for v in self.app.BACKUP['done'].values()), 'projects': len(self.app.BACKUP['done'])}

    def backup_set(self, body):
        f = os.path.join(PL.APPDATA, 'backup.json'); os.makedirs(PL.APPDATA, exist_ok=True)
        if body.get('off'): PL.save(f, {}); return self.app.backup_info()
        root = self.app.picked(str(body.get('path') or ''))
        if os.path.isfile(os.path.join(root, 'backup.json')) or os.path.isfile(os.path.join(root, 'project.json')): raise ValueError('Це тека одного проєкту — оберіть ту, де лежатимуть копії всіх (наприклад, «Мій диск»)')
        root = os.path.join(root, 'ЇҐЄ Studio — резервні копії') if not os.path.basename(root).startswith('ЇҐЄ') else root
        os.makedirs(root, exist_ok=True); PL.save(f, {'root': root}); self.app.BACKUP['t'] = 0
        threading.Thread(target=self.app.backup_run, daemon=True).start(); return {**self.app.backup_info(), 'running': True}

    def backup_restore(self, body):
        """A project again from a backup folder (<Name>_UA.<uid> with backup.json): a new local project, the same translation id."""
        path = self.app.picked(str(body.get('path') or '')); b = PL.soft(os.path.join(path, 'backup.json'))
        if not b: raise ValueError('У цій теці немає резервної копії (backup.json). Оберіть теку проєкту в теці резервних копій, наприклад «Norse_UA.7KQ2-M9XA»')
        name = re.sub(r'[^A-Za-z0-9]', '', str(b.get('name') or '')) or 'Game'; same = self.app.local_by_uid(str(b.get('uid') or ''))
        with lock:
            pid, d = self.app.new_project_path(name)
            if PL.soft(os.path.join(path, 'backup.json')) != b: raise ValueError('Копія оновилася. Повторіть відновлення.')
            g = restore(path, d, b, self.app.installed_games() if b.get('appid') else [])
        return {'id': pid, 'same': same, 'date': b.get('date', ''), 'game': bool(g), 'legacy': 'manifest' not in b}
