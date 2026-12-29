"""ЇҐЄ Studio — local project manager and string editor for game localizations (ukrainizer skill).

Run:  pythonw studio.py      (or start_studio.bat) -> opens an app window (Edge --app) on http://127.0.0.1:8765
Only stdlib. Listens on 127.0.0.1 only; every API call needs the per-run token embedded in the page.
Projects = folders HOME/games/*_UA (HOME = parent of this folder in a git clone, the user's choice in an installed copy:
skill/scripts/where.py) with an optional project.json; HOME/*_UA, where they
lived before 0.6.4, still works.

String editor: a user edit is written to translation_uk.json (same format as the file: dict or list) AND to
overrides.json next to it (dict {key: uk} or list [{id, uk, why}] — whatever the project uses), so the skill's
`pipeline.py apply` keeps it; every edit is also logged in <project>/studio_edits.jsonl. Dictionary checks run in
a long-lived helper (spell_worker.py) inside venv_uk.
"""
import ast, bisect, collections, ctypes, fnmatch, glob, hashlib, html, itertools, json, os, re, secrets, shutil, subprocess, tempfile, sys, threading, time, traceback, webbrowser, zipfile, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(ROOT, 'skill')  # skill folder of the repo (setup links ~/.claude/skills/ukrainizer here)
if not os.path.isfile(os.path.join(SKILL, 'SKILL.md')):
    SKILL = os.path.expanduser('~/.claude/skills/ukrainizer')
APP = 'ЇҐЄ Studio'
PORT = 8765
TOKEN = secrets.token_urlsafe(18)
VENV_PY = os.path.join(ROOT, 'venv_uk', 'Scripts', 'python.exe')
EDITS_LOG = 'studio_edits.jsonl'
def steam_root():
    """Steam's own folder from the registry (it may live on any drive), else the default path."""
    import winreg
    for hive, key, val in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                           (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
        try:
            with winreg.OpenKey(hive, key) as k: p = os.path.normpath(winreg.QueryValueEx(k, val)[0])
            if os.path.isdir(p): return p
        except OSError: pass
    return r'C:\Program Files (x86)\Steam'


STEAM = steam_root()
LIBCACHE = os.path.join(STEAM, 'appcache', 'librarycache')
EPIC_MANIFESTS = r'C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests'
EDGE = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']
FORBIDDEN = {'.bat', '.cmd', '.exe', '.ps1', '.vbs', '.msi', '.scr', '.zip', '.7z', '.rar'}
RELEASE_TEXTS = [('nexus_description.txt', 'Nexus'), ('steam_guide.txt', 'Посібник Steam'),
                 ('telegram_post.txt', 'Telegram'), ('discord_post.md', 'Discord')]
OPTIONAL_TEXTS = [('nexus_changelog.txt', 'Зміни для Nexus (Changelog)')]
LANGS = {'en', 'pl', 'ru', 'uk', 'de', 'fr', 'es', 'it', 'cs', 'pt', 'br-pt', 'pt-br', 'ja', 'jp', 'zh', 'zh-chs', 'zh-cht',
         'ko', 'tr', 'hu', 'nl', 'sv', 'es-latam', 'english', 'polish', 'russian', 'ukrainian', 'german', 'french', 'spanish',
         'italian', 'czech', 'japanese', 'chinese', 'korean', 'turkish'}
LANG_NORM = {'english': 'en', 'polish': 'pl', 'russian': 'ru', 'ukrainian': 'uk', 'german': 'de', 'french': 'fr', 'spanish': 'es',
             'italian': 'it', 'czech': 'cs', 'japanese': 'ja', 'jp': 'ja', 'chinese': 'zh', 'korean': 'ko', 'turkish': 'tr',
             'pt-br': 'br-pt'}

sys.path.insert(0, os.path.join(SKILL, 'scripts'))
import where as WHERE  # noqa: E402  program folder, games folder, own files
LOG = os.path.join(HERE, 'studio.log')
if WHERE.INSTALLED: os.makedirs(WHERE.APPDATA, exist_ok=True); LOG = os.path.join(WHERE.APPDATA, 'studio.log')
if sys.stdout is None: sys.stdout = open(os.devnull, 'w')
if sys.stderr is None: sys.stderr = open(LOG, 'a', encoding='utf-8')
if HERE not in sys.path: sys.path.insert(0, HERE)  # python -I does not add the script's folder (conpty.py lives here)
import pipeline as PL  # noqa: E402  the skill's pipeline: one atomic JSON writer and one placeholder rule for both
import project as PROJ  # noqa: E402  the project passport and the file format of new games
import session as SESS  # noqa: E402  one stage — one Claude session: session.json of a project
import terms as GTERMS  # noqa: E402  the skill's dictionary of video-game terms
import ollama_setup as OLL  # noqa: E402  finds and installs Ollama and a local model
import translate_llm as TL  # noqa: E402  one line or whole parts through a model that is not a Claude session
import providers as PV  # noqa: E402  who else can translate: local programs and cloud APIs with a key
import units as UNITS  # noqa: E402
import tasks as TK  # noqa: E402  the task board: stage + part, who has taken it (claims/)
import share as SH  # noqa: E402  a game several people translate: the shared cloud folder and what travels through it
import ask as ASK, memory as MEM  # noqa: E402  the agent's lists for the user; labels every game shares
import release_pack as PK  # noqa: E402  the archive of the next version, made of the last one and the mod in the game
import grammar_uk as GRAM  # noqa: E402  (its dictionary part runs in spell_worker.py)
import conpty  # noqa: E402  built-in terminal (Windows pseudo console)
from agents import Session, codex as CX, claude as AG  # noqa: E402  the same Claude Code without a terminal: the talk in the «ШІ» tab
import backups, billing, projects, editor, ui
import computer as PC  # noqa: E402  the skill link, Claude Code and its sign-in
HOME = WHERE.home()  # games/ and exports/ live here
from services.cache import Cache
from services import memory
_cache, _last_ping = Cache(384), [time.time(), False]
_clients, _clients_lock = {}, threading.Lock()  # open Studio windows: client id -> last ping time
CLIENT_ALIVE = 75  # pages ping every 30 s


def client_ping(cid):
    _last_ping[:] = [time.time(), True]
    if cid:
        with _clients_lock: _clients[cid] = time.time()


def client_bye(cid):
    """A window was closed (X) — stop the server once no other Studio window is open.
    Short grace period: a page reload says bye and registers again within it."""
    with _clients_lock: _clients.pop(cid, None)
    def later():
        time.sleep(4)
        with _clients_lock: alive = [c for c, t in _clients.items() if time.time() - t < CLIENT_ALIVE]
        if not alive: stop_now()
    threading.Thread(target=later, daemon=True).start()


def idle():
    """No window is open and no Claude runs here: this server may be replaced by a newly started one."""
    with _clients_lock: alive = any(time.time() - t < CLIENT_ALIVE for t in _clients.values())
    return not alive and not any(ai_open(t) for t in list(TERMS.values())) and not any(local_running(x) for x in list(RUNS)) and not LOCAL_JOB.get('on') and not CLAUDE_JOB.get('on') and not any(x.get('on') for x in list(REVIEW.values()))


def take_over(port):
    """Studio closed and opened again at once: the old server still waits for its window to come back and may run older code.
    Ask it to stop and -> a server on its port; None = it is in use, so just open a window on it."""
    url = f'http://127.0.0.1:{port}'
    try:
        page = urllib.request.urlopen(url + '/', timeout=5).read().decode('utf-8', 'replace')
        head = {'X-Token': re.search(r'const TOKEN="([^"]+)"', page).group(1)}
        if not json.load(urllib.request.urlopen(urllib.request.Request(url + '/api/idle', headers=head), timeout=5)).get('idle'): return None
        urllib.request.urlopen(urllib.request.Request(url + '/api/quit', data=b'{}', headers=head), timeout=5)
    except (OSError, ValueError, AttributeError): pass  # it may be gone already, or be something else: the port tells
    else:
        for _ in range(60):
            time.sleep(0.2)
            try: return Server(('127.0.0.1', port), H)
            except OSError: pass
    try: return Server(('127.0.0.1', port), H)
    except OSError: return None


def stop_now():
    """End the process, but never in the middle of saving a line."""
    SAVE_LOCK.acquire(timeout=10); os._exit(0)


def log_error(where):
    """Unexpected errors go to studio/studio.log, or %LOCALAPPDATA%/YiGeYe/studio.log of an installed copy (the pythonw server has no console), so they can be looked into later."""
    p = LOG
    try:
        if os.path.exists(p) and os.path.getsize(p) > 1 << 20: os.replace(p, p[:-4] + '.old.log')
        with open(p, 'a', encoding='utf-8') as f: f.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {where}\n{traceback.format_exc()}\n')
    except OSError: pass


# ---------------------------------------------------------------- helpers
def jload(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8-sig'))
    except Exception:
        return default


_good = Cache(6)


def jload_good(p):
    """Like jload, but a file caught half-written (or broken) gives its last readable content instead of nothing."""
    data = jload(p)
    if data is None: return _good.get(p)
    _good[p] = data
    return data


cached = _cache.resolve


def mtime(*paths):
    return tuple(os.path.getmtime(p) if p and os.path.exists(p) else 0 for p in paths)


def words(s): return len(str(s).split())


from services.games import GamesService
_games_service = GamesService(sys.modules[__name__])
has_letters = _games_service.has_letters
vdf_pairs = _games_service.vdf_pairs


# ---------------------------------------------------------------- installed games
steam_games = _games_service.steam_games
epic_games = _games_service.epic_games


GOG_KEY = (0x80000002, r'SOFTWARE\GOG.com\Games')  # HKEY_LOCAL_MACHINE, the 32-bit view: GOG writes every installed game there, with its Galaxy or without


gog_games = _games_service.gog_games
installed_games = _games_service.installed_games
folder_game = _games_service.folder_game
steam_art = _games_service.steam_art
current_build = _games_service.current_build


# ---------------------------------------------------------------- game scan
walk_limited = _games_service.walk_limited
detect_engine = _games_service.detect_engine
scan_game = _games_service.scan_game
quick_source_words = _games_service.quick_source_words


# ---------------------------------------------------------------- projects
GAMES = 'games'  # HOME/games/<Name>_UA; projects made before 0.6.4 may still lie in HOME itself


def project_path(pid): return projects.project_path(HOME, GAMES, pid)
def new_project_path(name): return projects.new_project_path(HOME, GAMES, name)
def project_dirs(): return projects.project_dirs(HOME, GAMES)


_projects_service = projects.ProjectsService(sys.modules[__name__])
first = _projects_service.first
give_uid = _projects_service.give_uid
kin = _projects_service.kin
local_by_uid = _projects_service.local_by_uid
load_project = _projects_service.load_project
kid = _projects_service.kid
tr_path = _projects_service.tr_path
units_path = _projects_service.units_path
draft_files = _projects_service.draft_files
pdata_src = _projects_service.pdata_src
project_data = _projects_service.project_data
load_strings = _projects_service.load_strings
stage_ids = _projects_service.stage_ids
group_of = _projects_service.group_of
row_group = _projects_service.row_group
stats = _projects_service.stats


# ---------------------------------------------------------------- string editor
REF_ORDER = ('pl', 'cs', 'ru')
REF_LABEL = {'pl': 'Польська · головна довідка', 'cs': 'Чеська · довідка', 'ru': 'Російська · запасна довідка'}
NOT_CONTEXT = {'key', 'id', 'en', 'uk', 'pl', 'cs', 'ru', 'n'}
CTX_LABEL = {'cat': 'Категорія', 'ctx': 'Контекст', 'file': 'Файл гри', 'keys': 'Ключі в грі'}
STAGE_DIRS = (('review_out', 'Редактура'), ('proof_out', 'Коректура'), ('gender_out', 'Рід'))
# same checks as skill/scripts/pipeline.py (problems): placeholders/tags, line breaks, edge spaces, Russian letters
FILTERS = ('all', 'todo', 'done', 'reviewed', 'overrides', 'mine', 'warn', 'imp', 'clash', 'sugg')
SAVE_LOCK = threading.Lock()
START_LOCK = threading.Lock()


def one_start(fn):
    """«Does anything run?» and the start itself are one step: two clicks or two windows must not start (and pay for) two."""
    def run(body):
        with START_LOCK: return fn(body)
    return run


_editor_service = editor.EditorService(sys.modules[__name__])
problems = _editor_service.problems
overrides_path = _editor_service.overrides_path
journal_files = _editor_service.journal_files
journal = _editor_service.journal
my_role = _editor_service.my_role
suggestions = _editor_service.suggestions
sugg_decide = _editor_service.sugg_decide
clashes = _editor_service.clashes
overrides_map = _editor_service.overrides_map
stage_notes = _editor_service.stage_notes
edits_log = _editor_service.edits_log
built = _editor_service.built
own_run = _editor_service.own_run
built_at = _editor_service.built_at
unbuilt_edits = _editor_service.unbuilt_edits


# ---- someone else's finished localization: Studio copies its files to <project>/import/<name>/ (import.json lists them);
# Claude extracts the lines with skill/scripts/import_l10n.py -> imported_uk.json (the untouched original) + import_report.json
IMPORT_DIR = 'import'
IMPORT_MAX = 4 << 30  # a translation mod is never this big: the user picked the game itself
UE_PARTS = ('.pak', '.utoc', '.ucas', '.sig')  # one Unreal mod = files with the same name and these extensions
_picked = set()  # paths the user chose in Studio's own file dialogs; only those may be imported


from services.portability import PortabilityService
_portability_service = PortabilityService(sys.modules[__name__])
import_sources = _portability_service.import_sources
imported_map = _portability_service.imported_map
import_prompt = _portability_service.import_prompt
import_info = _portability_service.import_info
tree_size = _portability_service.tree_size
pick_import = _portability_service.pick_import


# ---- a whole Studio project handed to another translator: one archive out («Передати проєкт»), one archive in (the same
# dialog as someone else's translation). The same filter works both ways: what may not go out is never unpacked either.
EXPORT_DIR = 'exports'           # HOME/exports/<Name>_UA_<date>.zip (git ignores it)
EXPORT_MARK, RECEIVED = SH.EXPORT_MARK, SH.RECEIVED  # the archive's mark; in a received / joined project until Claude has looked it over
EXPORT_FILE_MAX, EXPORT_TOTAL_MAX, EXPORT_COUNT_MAX = 60 << 20, 2 << 30, 50_000


portable = SH.portable  # the same filter for the archive, the shared folder and unpacking


export_project = _portability_service.export_project
project_zip = _portability_service.project_zip
received_prompt = _portability_service.received_prompt
receive_project = _portability_service.receive_project
add_import = _portability_service.add_import
remove_import = _portability_service.remove_import


_rus = []


from services.glossary import GlossaryService
_glossary_service = GlossaryService(sys.modules[__name__])
rusisms = _glossary_service.rusisms


# ---- glossary.md / characters.md hints
IDENT = re.compile(r'\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\*?')


md_tables = _glossary_service.md_tables
row_matchers = _glossary_service.row_matchers
hint_index = _glossary_service.hint_index
hints = _glossary_service.hints


# ---- «Глосарій»: glossary.md and characters.md as tables to edit in place; the files stay the one source the skill reads
GLOSS = {'glossary': 'glossary.md', 'characters': 'characters.md'}
TABLE_SEP = re.compile(r'^\s*\|\s*:?-{2,}')
md_cells = lambda s: [c.strip() for c in s.strip().strip('|').split('|')]


gloss_path = _glossary_service.gloss_path
gloss_parse = _glossary_service.gloss_parse
one_text = _glossary_service.one_text
term_use = _glossary_service.term_use
gloss_info = _glossary_service.gloss_info
gloss_set = _glossary_service.gloss_set
dict_first = _glossary_service.dict_first
dict_find = _glossary_service.dict_find
dict_set = _glossary_service.dict_set
check_seen = _editor_service.check_seen
warned = _editor_service.warned
row_flags = _editor_service.row_flags
part_ids = _editor_service.part_ids
rows_query = _editor_service.rows_query
row_details = _editor_service.row_details
backup = _editor_service.backup
save_lines = _editor_service.save_lines
save_row = _editor_service.save_row


REPLACE_MAX = 500


replace_find = _editor_service.replace_find
replace_apply = _editor_service.replace_apply


class Speller:
    """spell_worker.py in venv_uk, started on first use and kept alive (VESUM loads once)."""
    def __init__(self): self.p = None; self.lock = threading.Lock()

    def check(self, text=None, rows=None):
        if not os.path.exists(VENV_PY): return None
        with self.lock:
            for _ in range(2):
                try:
                    if not self.p or self.p.poll() is not None:
                        self.p = subprocess.Popen([VENV_PY, '-I', os.path.join(HERE, 'spell_worker.py'),
                                                   os.path.join(SKILL, 'scripts', 'spellcheck_uk.py')],
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                  creationflags=0x08000000)
                        new = True
                    else: new = False
                    hung = threading.Timer(90, self.p.kill); hung.start()  # a stuck dictionary must not hold every check for ever
                    try:
                        if new and 'ready' not in json.loads(self.p.stdout.readline() or b'{}'): raise OSError('worker')
                        self.p.stdin.write((json.dumps({'text': text} if rows is None else {'rows': rows}) + '\n').encode()); self.p.stdin.flush()
                        res = json.loads(self.p.stdout.readline() or b'{}')
                    finally: hung.cancel()
                    if 'unknown' in res: return res
                except (OSError, ValueError):
                    pass
                try: self.p and self.p.kill()
                except OSError: pass
                self.p = None
            return None


SPELL = Speller()


# ---- «Перевірка»: everything suspicious in the whole translation, grouped; what the user marked as fine is remembered
CHECK_OK = 'check_ok.json'  # {"kind|key": checksum of the text it was said about ('' for words)}
CHECKS = (('ai', 'Зауваження ШІ'), ('tags', 'Змінні, теги, переноси'), ('gram', 'Граматика й механіка'), ('spell', 'Немає у словнику'), ('rus', 'Можливі русизми'),
          ('same', 'Різний переклад того самого'), ('long', 'Задовгі написи'))
UK_WORD = re.compile(r"[А-Яа-яІіЇїЄєҐґ'’ʼ]+(?:-[А-Яа-яІіЇїЄєҐґ'’ʼ]+)*")


from services.quality import QualityService
_quality_service = QualityService(sys.modules[__name__])
crc = _quality_service.crc
quality_items = _quality_service.quality_items


AI_FILE = 'ai_check.json'  # {"seen": {key: checksum Claude has read}, "items": {key: {sum, type, why, fix}}}
REVIEW = {}  # project id -> {on, stop, done, total, usd, error, found}
REVIEW_USD = 0.0002  # per English word, measured (150 lines, 1100 words: $0.13-0.23, more when there is much to fix); then by this project's own log
REVIEW_PROMPT = '''Ти — суворий коректор української локалізації гри. Для кожного рядка порівняй "uk" з "en" і знайди лише СПРАВЖНІ помилки:
- зміст: перекладено неправильно, пропущено чи додано;
- граматика: відмінок, рід, число, узгодження, керування, кличний відмінок, розділові знаки;
- русизм, калька, неіснуюче слово, описка;
- термін або ім'я не за глосарієм.
"ref" — офіційний переклад іншою мовою: лише для змісту, роду й «ти»/«ви».
Не чіпай стилю, синонімів і того, що просто можна сказати інакше. Сусідні рядки можуть бути уривками одного речення: це не помилка. Якщо сумніваєшся — не пиши.
"fix" — повний виправлений рядок: ті самі теги, змінні й переноси. "why" — коротко, до 12 слів, українською.
Відповідь — лише JSON: {"issues": [{"n": <номер>, "type": "зміст|граматика|русизм|термін", "why": "…", "fix": "…"}]}. Немає помилок — {"issues": []}.'''


ai_notes = _quality_service.ai_notes
ai_items = _quality_service.ai_items
review_rows = _quality_service.review_rows
usage_logs = _quality_service.usage_logs
review_info = _quality_service.review_info
review_log = _quality_service.review_log
review_part = _quality_service.review_part


review_start = one_start(_quality_service.review_start)


review_stop = _quality_service.review_stop
place = _quality_service.place


SENTENCE = re.compile(r'(?<=[.!?…])[»"”)]*\s+|\s*(?:\\n|\n)+\s*')


sentences = _quality_service.sentences
around = _quality_service.around
variants = _quality_service.variants
quality = _quality_service.quality
tags_left = _quality_service.tags_left
quality_prompt = _quality_service.quality_prompt
quality_ok = _quality_service.quality_ok
check_text = _quality_service.check_text


PARTS = [('translate', 'batches', 'out'), ('edit', 'review', 'review_out'), ('proof', 'proof', 'proof_out'), ('gender', 'gender', 'gender_out')]
STAGES = [('recon', 'Аналіз'), ('test_mod', 'Тестовий мод'), ('glossary', 'Глосарій'), ('translate', 'Переклад'),
          ('edit', 'Редактура'), ('proof', 'Коректура'), ('gender', 'Рід персонажів'), ('release', 'Реліз')]
STAGE_LABEL = dict(STAGES) | {'audit': 'Аудит глосарія', 'build': 'Збірка мода', 'fonts': 'Шрифти', 'idle': 'Очікування',
                              'import': 'Імпорт готового перекладу'}
LIVE_SEC = 150


from services.progress import ProgressService
_progress_service = ProgressService(sys.modules[__name__])
parts = _progress_service.parts
dir_mtime = _progress_service.dir_mtime


# ---- «Частини» in «Прогрес»: every part of every stage, who has taken it, what is free (skill/scripts/tasks.py)
TASK_DIRS = ('batches', 'out', 'review', 'review_out', 'proof', 'proof_out', 'gender', 'gender_out', TK.CLAIMS)
TASK_FILE = {'translate': 'stages/2-translate.md', 'review': 'stages/3-review.md', 'proof': 'stages/3-review.md', 'gender': 'stages/3-review.md'}
TASK_DO = {'translate': 'переклади', 'review': 'зроби редактуру', 'proof': 'зроби коректуру', 'gender': 'перевір рід у'}


tasks_board = _progress_service.tasks_board
tasks_prompt = _progress_service.tasks_prompt
tasks_set = _progress_service.tasks_set
pipeline = _progress_service.pipeline


# ---------------------------------------------------------------- live activity (Claude Code sessions + files + status.json)
_prompt_cache = {}


first_prompt = _progress_service.first_prompt
game_names = _progress_service.game_names
project_sessions = _progress_service.project_sessions
claude_activity = _progress_service.claude_activity
activity = _progress_service.activity
activity_full = _progress_service.activity_full
activity_all = _progress_service.activity_all


COVER = 'game_cover'  # <project>/game_cover-<crc>.jpg: the picture of the game the user chose; a new picture is a new name, so the page never shows the old one


from services.releases import ReleasesService
_releases_service = ReleasesService(sys.modules[__name__])
picture = _releases_service.picture
cover_set = _releases_service.cover_set
game_set = _releases_service.game_set
clean_title = _releases_service.clean_title
images = _releases_service.images
release_info = _releases_service.release_info
_release_info = _releases_service._release_info


# ---------------------------------------------------------------- Studio's own version (CHANGELOG.md) and updates via git
CHANGELOG = os.path.join(ROOT, 'CHANGELOG.md')
_update = {}  # {'version', 'notes'} when origin has a newer CHANGELOG.md
_update_state = {'error': '', 't': 0}  # why the last check failed ('' = it worked) and when it was
_update_lock = threading.Lock()
_update_checked = threading.Event()  # set once the first check after start is done


from services.updates import UpdatesService
_updates_service = UpdatesService(sys.modules[__name__])
changelog_sections = _updates_service.changelog_sections
app_info = _updates_service.app_info
check_update_git = _updates_service.check_update_git


RELEASE_FILE = re.compile(r'YiGeYe-Studio-Setup-(\d+(?:\.\d+)+)\.exe')


newer_releases = _updates_service.newer_releases
check_update_release = _updates_service.check_update_release
check_update = _updates_service.check_update


UPDATE_JOB = {}  # downloading the new installer: {on, share, error, ready}


at_work = _updates_service.at_work
update_install = _updates_service.update_install
download_update = _updates_service.download_update


# ---------------------------------------------------------------- «Цей комп'ютер»: what is found, what is missing, buttons to add it (computer.py)
CLAUDE_JOB = {}  # installing Claude Code: {on, text, error}


def setup_info(fresh=False):
    if fresh: _cache.pop('claude_state', None); _cache.pop('codex_status', None)
    home_ok = os.path.isdir(HOME); gs = installed_games()
    cl = cached('claude_state', (find_claude(), int(time.time() // 300)), lambda: PC.claude_state(claude_env(account=True))); AGENT_SEEN.update(signed=cl['signed'], how=cl['how'])
    return {'installed': WHERE.INSTALLED, 'home': HOME, 'home_ok': home_ok, 'free': round(shutil.disk_usage(HOME).free / 1e9) if home_ok else None, 'projects': len(project_dirs()),
            'skill': PC.skill_state(SKILL), 'claude': cl, 'codex': cached('codex_status', int(time.time() // 60), CX.status), 'job': dict(CLAUDE_JOB) or None,
            'agent': agent_info(), 'git': bool(PC.git_bash()), 'dict': os.path.exists(VENV_PY),
            'steam': STEAM if os.path.isdir(STEAM) else '', 'games': len(gs), 'models_dir': os.environ.get('OLLAMA_MODELS') or os.path.join(os.path.expanduser('~'), '.ollama', 'models')}


def setup_do(body):
    """Buttons of «Цей комп'ютер»."""
    global HOME
    do = body.get('do')
    if do == 'claude':
        if not CLAUDE_JOB.get('on'):
            CLAUDE_JOB.clear(); CLAUDE_JOB.update(on=True, text='Готую…', error='')
            def run():
                try: PC.claude_install(lambda t: CLAUDE_JOB.update(text=t))
                except RuntimeError as e: CLAUDE_JOB['error'] = str(e)
                except Exception as e: log_error('claude_install'); CLAUDE_JOB['error'] = f'{type(e).__name__}: {e}'
                CLAUDE_JOB['on'] = False; _cache.pop('claude_state', None)
            threading.Thread(target=run, daemon=True).start()
    elif do == 'codex_login':
        subprocess.Popen(CX.command()+['login'], env=CX.environment(), creationflags=subprocess.CREATE_NEW_CONSOLE)
        _cache.pop('codex_status', None)
    elif do == 'login': PC.claude_login(claude_env(account=True))
    elif do == 'skill': PC.skill_link(SKILL, force=True)
    elif do == 'seen': studio_set(seen=True)
    elif do == 'home':
        if not WHERE.INSTALLED: raise ValueError('У копії з git проєкти лежать поруч із програмою')
        if why := at_work(): raise ValueError(f'Зараз не можна змінити теку: {why}')
        d = pick_folder('Оберіть теку для проєктів')
        if d:
            d = home_check(d); os.makedirs(os.path.join(d, GAMES), exist_ok=True); studio_set(home=d); HOME = d
    elif do == 'models':
        if OLL.models(OLLAMA) is not None: raise ValueError('Ollama вже працює. Змініть теку моделей у її власних налаштуваннях')
        d = pick_folder('Оберіть теку для моделей (потрібно приблизно 8 ГБ)')
        if d: OLL.set_models_dir(d)
    else: raise ValueError('Невідома дія')
    return setup_info()


from services.preferences import PreferencesService
_preferences_service = PreferencesService(sys.modules[__name__])
home_check = _preferences_service.home_check


# ---------------------------------------------------------------- Studio's own settings: look, notifications, start with Windows (studio.json -> "prefs")
PREFS = {'zoom': 100, 'glass': True, 'glass_tint': 68, 'motion': True, 'term_font': 13, 'window': True,  # look: page zoom %, acrylic, animations, terminal font px, remember the window's place
         'side': True, 'focus_full': True,                                            # the sidebar is shown; focus mode takes the whole screen
         'n_ai': True, 'n_local': True, 'flash': True,                                # tell when the AI waits for you / a model has finished; blink on the taskbar
         'chat': True,                                                                 # an AI session is a talk on the page; off: Claude Code's terminal
         'updates': True, 'awake': True}                                              # look for updates by itself; keep Windows awake while the AI or a model works
PREF_RANGE = {'glass_tint': (0, 80), 'zoom': (80, 150), 'term_font': (10, 22)}
LICENSES = os.path.join(ROOT, 'LICENSES.txt')  # installer/licenses.py: only an installed copy has it


pref_clean = _preferences_service.pref_clean
prefs = _preferences_service.prefs
settings_info = _preferences_service.settings_info
settings_set = _preferences_service.settings_set
ai_working = _preferences_service.ai_working
long_work = _preferences_service.long_work
awake_loop = _preferences_service.awake_loop


# ---- what the page turns into Windows notifications: the AI waits for you, a model has finished.
# The page asks with a long request and gets the answer the moment something happens: timers of a minimized window run once a minute.
NOTICES = {'seq': 0, 'items': [], 'last': {}}
NOTICE_LOCK = threading.Lock()


notice_add = _preferences_service.notice_add
notice_scan = _preferences_service.notice_scan
notices = _preferences_service.notices


STUDIO_LOCK = threading.RLock()  # studio.json: two quick changes must not overwrite each other


def studio_set(**kw):
    with STUDIO_LOCK: os.makedirs(WHERE.APPDATA, exist_ok=True); PL.save(os.path.join(WHERE.APPDATA, 'studio.json'), {**WHERE.settings(), **kw})


update_now = _updates_service.update_now
check_updates = _updates_service.check_updates


# ---------------------------------------------------------------- hotfixes (skill/scripts/release_snapshot.py)
rs = _releases_service.rs
hotfix_info = _releases_service.hotfix_info
version_history = _releases_service.version_history
hotfix_prompt = _releases_service.hotfix_prompt
health = _projects_service.health
health_prompt = _projects_service.health_prompt
overview = _projects_service.overview
project_status = _projects_service.project_status
data_version = _projects_service.data_version
summary = _projects_service.summary
details = _projects_service.details
start_prompt = _projects_service.start_prompt
session_prompt = _projects_service.session_prompt
next_session = _projects_service.next_session
create = _projects_service.create
to_bin = _projects_service.to_bin
trash_project = _projects_service.trash_project


# ---------------------------------------------------------------- local model: translate_llm.py through Ollama, no Claude tokens
RUNS = {}  # project id -> {proc, t, done0, log}; the program stops by itself when Studio is gone (--with-parent)
MERGED = {}  # project folder -> change time of the translation_uk.json that Studio itself put together: not Claude's work
OLLAMA = OLL.address()
MODES = ('claude', 'mixed', 'local')


from services.models import ModelsService
_models_service = ModelsService(sys.modules[__name__])
local_running = _models_service.local_running
local_work = _models_service.local_work
local_info = _models_service.local_info


STALL = 1200  # seconds without a line in the log


project_provider = _models_service.project_provider
run_reason = _models_service.run_reason
local_warn = _models_service.local_warn
local_kill = _models_service.local_kill
read_tail = _models_service.read_tail


LOCAL_JOB = {}  # installing Ollama / downloading a model: {on, text, share, error}


local_models = _models_service.local_models
local_install = _models_service.local_install


LAST_ROW = [0, 0]  # local model on one line for the editor: how many now, when the last one ended


gpu_status = _models_service.gpu_status
claude_busy = _models_service.claude_busy
local_set = _models_service.local_set


local_start = one_start(_models_service.local_start)


_local_start = _models_service._local_start


class ClaudeOnce:
    """One answer of Claude Code without a session, tools, hooks or skills: cheap enough for a single line."""
    by, model = 'claude', 'Claude'
    def __init__(self): self.tin = self.tokens = self.seconds = self.wh = self.usd = 0; self.via = ''

    def ask(self, messages, keys=None, temperature=0):
        argv = claude_exe() + ['-p', '--safe-mode', '--tools', '', '--no-session-persistence', '--model', 'opus', '--effort', 'low', '--output-format', 'json',
                               '--system-prompt', 'You translate video games into Ukrainian. Answer with JSON only.']
        env = claude_env()
        self.via = 'key' if env.get('ANTHROPIC_API_KEY') else ''
        if self.via:
            # TL.one can retry before its finally block writes the usage record.
            usd, tokens = prov_left('anthropic')
            if (usd is not None and self.usd >= usd) or (tokens is not None and self.tokens + self.tin >= tokens):
                raise ValueError('ШІ вичерпав ліміт Anthropic під час попередньої спроби')
            if tokens is not None:
                raise ValueError('Claude Code не підтримує точний ліміт токенів. Для цього ліміту оберіть прямий Anthropic API.')
            if usd is not None: argv += ['--max-budget-usd', str(usd - self.usd)]
        if self.via and (why := prov_ready('anthropic')): raise ValueError(f'ШІ працює через ключ API, а {why}: налаштування Studio → «ШІ й моделі»')
        t = time.time()
        try:
            r = subprocess.run(argv, input='\n\n'.join(m['content'] for m in messages), capture_output=True, encoding='utf-8', errors='replace',
                               timeout=180, cwd=tempfile.gettempdir(), creationflags=0x08000000, env=env)
        except subprocess.TimeoutExpired: raise ValueError('ШІ не відповів за 3 хвилини') from None
        try: d = json.loads(r.stdout)
        except ValueError: d = {}
        u = d.get('usage') or {}; self.seconds += time.time() - t; self.usd += d.get('total_cost_usd') or 0; self.tokens += u.get('output_tokens') or 0
        self.cached_tokens = getattr(self, 'cached_tokens', 0) + (u.get('cache_read_input_tokens') or 0)
        self.tin += sum(u.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
        if r.returncode or d.get('is_error') or not d.get('result'):
            raise ValueError('ШІ не відповів: ' + (str(d.get('result') or '') or (r.stderr or r.stdout).strip()[-300:] or f'код {r.returncode}'))
        return d['result']


_billing_service = billing.BillingService(sys.modules[__name__])
usage = _billing_service.usage
ai_row = _models_service.ai_row
local_stop = _models_service.local_stop


RULES_WAIT = 'скрипт rules.py цієї гри прийшов від іншої людини. Спершу перегляньте його в «Огляді»'


rules_wait = _models_service.rules_wait
local_merge = _models_service.local_merge


# ---- the mod without an agent: the game's own script builds it (project.json → build), release_pack.py makes the archive of a hotfix
BUILDS = {}  # project id -> {on, kind: build | test | hotfix, step, t, end, error, note, stopped, proc}
NOTES_FILE = SH.NOTES  # «Що нового» while it is being written: {version, uk, en}
BUILD_BUSY = re.compile(r'PermissionError|WinError (5|32)\b|being used by another process', re.I)


mod_info = _releases_service.mod_info
mod_time = _releases_service.mod_time


build_start = one_start(_releases_service.build_start)


build_run = _releases_service.build_run
build_stop = _releases_service.build_stop
notes_save = _releases_service.notes_save
hotfix_extra = _releases_service.hotfix_extra
hotfix_check = _releases_service.hotfix_check


NOTES_PROMPT = '''Ти пишеш розділ «Що нового» для гравців, які ставлять фанатський українізатор гри. Нижче — рядки, змінені від попередньої версії: було й стало.
Напиши 2–6 пунктів простою людською мовою: що саме виправлено чи додано. Схожі зміни об'єднуй в один пункт, найпомітніше для гравця став першим. Де доречно, наведи одне-два слова з гри в «лапках».
Не вигадуй того, чого в рядках немає. Не згадуй ключів, файлів, ШІ й кількості рядків. Кожен пункт — одне речення з крапкою. Потім те саме англійською.
Відповідай лише JSON: {"uk": ["…"], "en": ["…"]}'''


hotfix_notes = _releases_service.hotfix_notes
code_trust = _releases_service.code_trust


# ---- a game several people translate: the shared cloud folder (skill/scripts/share.py), synced every minute in the background
SHARE = {}  # pid -> {'t', 'rep', 'error', 'merge'}: the last sync of a project
SHARE_LOCK = threading.Lock()


from services.collaboration import CollaborationService
_collaboration_service = CollaborationService(sys.modules[__name__])
share_run = _collaboration_service.share_run
share_loop = _collaboration_service.share_loop
share_info = _collaboration_service.share_info
share_pick = _collaboration_service.share_pick
picked = _collaboration_service.picked
share_create = _collaboration_service.share_create


SHARED_NAME = r'([A-Za-z0-9]+)_UA(-[A-Z0-9]{4})?'


subdirs = _collaboration_service.subdirs
cloud_roots = _collaboration_service.cloud_roots
share_found = _collaboration_service.share_found
share_join = _collaboration_service.share_join
share_leave = _collaboration_service.share_leave


# ---- backups in a cloud folder (Studio's settings): what «Передати проєкт» would take, of every project, mirrored every 30
# minutes into <folder>/<Name>_UA.<uid>/ with backup.json; files are only added and updated there, never deleted, and the cloud
# program keeps its own history of versions. «Новий проєкт» → «Відновити з резервної копії…» makes a project of one again.
BACKUP = {'t': 0, 'running': False, 'done': {}, 'error': ''}


_backups_service = backups.BackupsService(sys.modules[__name__])
backup_root = _backups_service.backup_root
backup_one = _backups_service.backup_one
backup_run = _backups_service.backup_run
_backup_run = _backups_service._backup_run
backup_loop = _backups_service.backup_loop
backup_info = _backups_service.backup_info
backup_set = _backups_service.backup_set
backup_restore = _backups_service.backup_restore


# ---- glossary proposals: a member suggests a term (proposals/<id>.jsonl), the coordinator accepts it into glossary.md or leaves it
proposals = _collaboration_service.proposals
is_coord = _collaboration_service.is_coord
propose = _collaboration_service.propose


GLOSSARY_ADDED = '## Прийняті пропозиції учасників'


gloss_term = _collaboration_service.gloss_term
decide_all = _collaboration_service.decide_all


# ---- labels two or more games share: once chosen, pipeline.py batches fills them in every new game by itself (memory.py)
memory_find = _collaboration_service.memory_find
memory_add = _collaboration_service.memory_add


# ---- texts for publishing are read and changed in «Реліз»
rel_text = _releases_service.rel_text
rel_text_set = _releases_service.rel_text_set
decide = _collaboration_service.decide
share_hand = _collaboration_service.share_hand


# Windows dialogs are shown by a separate PowerShell, which Windows does not let to come to the front by itself: without an
# owner that is shown, on top and in the foreground, the dialog opened behind Studio's window and seemed not to open at all.
DIALOG_OWNER = ("Add-Type -AssemblyName System.Windows.Forms;Add-Type -AssemblyName System.Drawing;[System.Windows.Forms.Application]::EnableVisualStyles();"
                "Add-Type -Name W -Namespace U -MemberDefinition '[DllImport(\"user32.dll\")]public static extern bool SetForegroundWindow(IntPtr h);"
                "[DllImport(\"user32.dll\")]public static extern void keybd_event(byte b,byte s,uint f,UIntPtr e);';"
                "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false;Opacity=0;FormBorderStyle='None';StartPosition='CenterScreen';Size=New-Object System.Drawing.Size(1,1)};"
                "$o.Show();[U.W]::keybd_event(0x12,0,0,[UIntPtr]::Zero);[U.W]::keybd_event(0x12,0,2,[UIntPtr]::Zero);[void][U.W]::SetForegroundWindow($o.Handle);$o.Activate();")


def pick_folder(title='Оберіть теку з грою'):
    ps = (DIALOG_OWNER +
          f"$f=New-Object System.Windows.Forms.FolderBrowserDialog;$f.Description='{title}';"
          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;if($f.ShowDialog($o) -eq 'OK'){$f.SelectedPath}")
    r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=600,
                       creationflags=0x08000000)
    return r.stdout.decode('utf-8', 'replace').strip()


def pick_image():
    ps = (DIALOG_OWNER + "$f=New-Object System.Windows.Forms.OpenFileDialog;$f.Title='Обкладинка гри';$f.Filter='Картинки|*.jpg;*.jpeg;*.png;*.webp';"
          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;if($f.ShowDialog($o) -eq 'OK'){$f.FileName}")
    r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=600, creationflags=0x08000000)
    path = r.stdout.decode('utf-8', 'replace').strip()
    if path: _picked.add(os.path.normcase(os.path.abspath(path))); picture(path)
    return {'path': path, 'name': os.path.basename(path)}


from services.estimates import EstimatesService
_estimates_service = EstimatesService(sys.modules[__name__])
run_script = _estimates_service.run_script
estimate = _estimates_service.estimate
cx_guess = _estimates_service.cx_guess


ROLE_STAGE = {'glossary': 'Аудит глосарія', 'translate': 'Переклад', 'edit': 'Літературна редактура', 'proof': 'Коректура', 'gender': 'Перевірка роду персонажів'}  # rows of cost_estimate.py


mode_prices = _estimates_service.mode_prices
estimate_args = _estimates_service.estimate_args
prov_estimate = _estimates_service.prov_estimate
fmt_n = _estimates_service.fmt_n
actual_sessions = _estimates_service.actual_sessions


def allowed_path(path):
    path = os.path.normcase(os.path.abspath(path))
    roots = [ROOT, HOME, LIBCACHE] + [load_project(os.path.basename(d)).get('game_path', '') for d in project_dirs()]
    return any(r and path.startswith(os.path.normcase(os.path.abspath(r)) + os.sep) for r in roots)


# ---------------------------------------------------------------- Claude Code: sessions, built-in terminal, Windows Terminal
# Studio starts Claude with --settings <project>/studio_hooks.json: tools/claude_hook.py then writes claude_status.json
# (what Claude is doing) and hands Claude studio_brief.md (the project state) at session start.
HOOK = os.path.join(ROOT, 'tools', 'claude_hook.py')
HOOK_EVENTS = ('SessionStart', 'UserPromptSubmit', 'Notification', 'Stop', 'SessionEnd')
HOOK_STATE = {'UserPromptSubmit': 'working', 'Notification': 'waiting', 'Stop': 'idle', 'SessionStart': 'idle', 'SessionEnd': 'ended'}
TERMS = {}  # project id -> its AI session, alive while Studio runs: agent.Agent (a talk, kind 'chat') or conpty.Pty (a terminal)
VENDOR = {'xterm.js': 'text/javascript; charset=utf-8', 'addon-fit.js': 'text/javascript; charset=utf-8', 'xterm.css': 'text/css; charset=utf-8'}
SESSION_ID = re.compile(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}')


find_claude = PC.find_claude


def claude_exe():
    c = find_claude()
    if not c: raise ValueError('Claude Code не знайдено (немає команди claude). Встановіть його в налаштуваннях Studio: шестерня внизу бічної панелі → «Цей комп\'ютер».')
    return ['cmd.exe', '/c', c] if c.lower().endswith(('.cmd', '.bat')) else [c]


# ---- keys: outside the repo and the projects, encrypted for this Windows user (DPAPI); the page never gets one back.
PAY_FILE = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'YiGeYe', 'claude_pay.json')  # up to 0.16: the agent's own key; agent_migrate() moves it to providers.json
API_KEY = re.compile(r'sk-ant-[A-Za-z0-9_\-]{20,200}')


class _Blob(ctypes.Structure):  # DATA_BLOB
    _fields_ = [('n', ctypes.c_uint32), ('p', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))); out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1: CRYPTPROTECT_UI_FORBIDDEN
        raise ValueError('Windows не змогла ' + ('зашифрувати' if protect else 'розшифрувати') + ' ключ API')
    try: return ctypes.string_at(out.p, out.n)
    finally: ctypes.windll.kernel32.LocalFree(ctypes.cast(out.p, ctypes.c_void_p))


def me_info():
    """Who works at this computer: the name your edits and spending are signed with in a shared project (pipeline.py me)."""
    m = PL.me(); return {**m, 'default': os.environ.get('USERNAME', ''), 'set': bool(PL.soft(os.path.join(PL.APPDATA, 'me.json')).get('name'))}


def me_set(body):
    name = re.sub(r'\s+', ' ', str(body.get('name') or '')).strip()
    if len(name) > 60: raise ValueError('Задовге ім\'я: до 60 знаків')
    if name and not re.search(r'\w', name): raise ValueError('В імені мають бути літери')
    f = os.path.join(PL.APPDATA, 'me.json'); os.makedirs(PL.APPDATA, exist_ok=True); PL.save(f, {**PL.soft(f), 'name': name}); return me_info()


# ---- the agent (Claude Code) works through the account it is signed in to, or through the key of the provider «Anthropic API»:
# one key for the agent and for translation. The choice is providers.json -> "agent": {"auth": "account" | "key"}.
AGENT_SEEN = {}  # what `claude auth status` said last: {signed, how}


from services.agent_settings import AgentSettingsService
_agent_settings_service = AgentSettingsService(sys.modules[__name__])
active_agent = _agent_settings_service.active_agent
once_client = _agent_settings_service.once_client
agent_info = _agent_settings_service.agent_info
agent_set = _agent_settings_service.agent_set
agent_migrate = _agent_settings_service.agent_migrate
claude_env = _agent_settings_service.claude_env


# ---- other translators: local programs and cloud APIs with a key (skill/scripts/providers.py): Studio's own settings (openGlobal), spending in «Витрати».
# Keys (encrypted), prices and monthly limits are in providers.json.
# What was spent is counted from your usage/<member>.jsonl (and the old llm_usage.jsonl) of every game, so a monthly limit holds across all of them.
PROV_FILE = os.path.join(os.path.dirname(PAY_FILE), 'providers.json')
PROV_LOCK = threading.RLock()  # providers.json is read, changed and written
URL_EDIT = ('ollama', 'lmstudio', 'custom')  # the others have one address


prov_raw = _billing_service.prov_raw
prov_key = _billing_service.prov_key
prov_cfg = _billing_service.prov_cfg
prov_price = _billing_service.prov_price
month_start = _billing_service.month_start
usage_files = _billing_service.usage_files
spent = _billing_service.spent
prov_left = _billing_service.prov_left
allowance = _billing_service.allowance
prov_ready = _billing_service.prov_ready
providers_info = _billing_service.providers_info
_num = _billing_service._num
providers_set = _billing_service.providers_set
_providers_set = _billing_service._providers_set
providers_check = _billing_service.providers_check


from services.conversations import ConversationsService
_conversations_service = ConversationsService(sys.modules[__name__])
hook_python = _conversations_service.hook_python
session_cwd = _conversations_service.session_cwd
context_size = _conversations_service.context_size
short_prompt = _conversations_service.short_prompt
sessions = _conversations_service.sessions
hook_state = _conversations_service.hook_state
brief = _conversations_service.brief
claude_cmd = _conversations_service.claude_cmd
codex_brief = _conversations_service.codex_brief
agent_terminal = _conversations_service.agent_terminal
codex_mode = _conversations_service.codex_mode
claude_argv = _conversations_service.claude_argv
ai_mode = _conversations_service.ai_mode
claude_info = _conversations_service.claude_info
open_wt = _conversations_service.open_wt
term_running = _conversations_service.term_running
term_start = _conversations_service.term_start
term = _conversations_service.term


# ---- the same session as a talk on the page (agent.py)
CHAT_LOCK = threading.Lock()  # two clicks must not start two sessions
limits_file = lambda: os.path.join(WHERE.APPDATA, 'limits.json')  # what the subscription has used, as Claude Code said last; read by cost_estimate.py calibrate


ai_open = _conversations_service.ai_open
chat = _conversations_service.chat
chat_part = _conversations_service.chat_part
chat_tell = _conversations_service.chat_tell
chat_stale = _conversations_service.chat_stale
chat_say = _conversations_service.chat_say
limits = _conversations_service.limits
chat_free = _conversations_service.chat_free
session_file = _conversations_service.session_file
chat_history = _conversations_service.chat_history
folder_trusted = _conversations_service.folder_trusted
chat_start = _conversations_service.chat_start
chat_model = _conversations_service.chat_model


HEAVY = 200_000  # tokens of context: from here a new session, which reads the state of the project instead, is cheaper (SKILL.md says the same)
PAUSE = ('Зроби паузу: нових кроків і нових помічників не починай, дочекайся вже запущених, збережи зроблене й рішення (work/coord_notes.md) і зупинись. '
         'Сесію етапу не завершуй (session.py end): я продовжу її пізніше.')
GO = 'Продовжуй з того місця, де зупинилися. Якщо чекав на мої рішення про терміни чи рядки, вони вже є (ask.py answers, журнал правок).'


chat_pause = _conversations_service.chat_pause
chat_go = _conversations_service.chat_go


CHAT_DO = {'start': chat_start, 'pause': chat_pause, 'go': chat_go, 'model': chat_model, 'say': chat_say, 'answer': lambda b: chat(b['id']).answer(str(b.get('rid')), b),
           'interrupt': lambda b: chat(b['id']).interrupt(), 'stop': lambda b: chat(b['id']).stop()}


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype='application/json; charset=utf-8', cache=False):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8') if ctype.startswith('application/json') else str(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'max-age=3600' if cache else 'no-store'); self.end_headers(); self.wfile.write(body)

    def stream(self, t, pos):
        """Terminal output as it comes (raw bytes, ends when the program exits). A newer stream of the same
        terminal ends this one, so a closed page never keeps a thread."""
        t.gen = my = getattr(t, 'gen', 0) + 1
        self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            while t.gen == my:
                pos, b = t.read_from(pos)
                if b: self.wfile.write(b); self.wfile.flush()
                elif not t.alive: break
        except OSError: pass  # the page went away

    def host(self):
        """Only by this computer's own address: a site whose name was turned to 127.0.0.1 must not get the page with the token."""
        if (self.headers.get('Host') or '').split(':')[0] in ('127.0.0.1', 'localhost'): return True
        self.send(403, {'error': 'host'}); return False

    def guard(self, q):
        if not self.host(): return False
        if q.get('t', [''])[0] != TOKEN and self.headers.get('X-Token') != TOKEN: self.send(403, {'error': 'token'}); return False
        return True

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query); a = lambda k, dflt='': q.get(k, [dflt])[0]
        if u.path in ('/', '/index.html'):
            if not self.host(): return
            page = ui.page()
            page = page.replace('__TOKEN__', TOKEN).replace('__WINDOW__', '%d,%d' % WINDOW).replace('__PREFS__', json.dumps(prefs()))
            return self.send(200, page.encode('utf-8'), 'text/html; charset=utf-8')
        if not self.guard(q): return
        try:
            if u.path == '/img':
                p = a('p')
                if os.path.splitext(p.lower())[1] not in ('.jpg', '.jpeg', '.png', '.webp') or not (allowed_path(p) or os.path.normcase(os.path.abspath(p)) in _picked) or not os.path.exists(p):
                    return self.send(404, {'error': 'no image'})
                return self.send(200, open(p, 'rb').read(), 'image/png' if p.lower().endswith('.png') else 'image/jpeg', cache=True)
            if u.path == '/api/projects':
                ps = [summary(os.path.basename(d)) for d in project_dirs()]
                for x in ps: x['twins'] = [y['id'] for y in ps if y is not x and x['uid'] and y['uid'] == x['uid']]  # copies of one translation
                return self.send(200, ps)
            if u.path == '/api/project': return self.send(200, details(a('id')))
            if u.path == '/api/rows':
                return self.send(200, rows_query(a('id'), a('q'), a('f', 'all'), a('g'), int(a('o', '0') or 0), min(int(a('n', '100') or 100), 500), a('p')))
            if u.path == '/api/quality': return self.send(200, quality(a('id'), a('part')))
            if u.path == '/api/review': return self.send(200, review_info(load_project(a('id')), a('part')))
            if u.path == '/api/memory/suggest': return self.send(200, memory.suggest(sys.modules[__name__], a('id'), a('k')))
            if u.path == '/api/cache': return self.send(200, memory.report(load_project(a('id'))['dir']))
            if u.path == '/api/row': return self.send(200, row_details(a('id'), a('k')))
            if u.path == '/api/share/found': return self.send(200, share_found())
            if u.path == '/api/games':
                have = {os.path.normcase(load_project(os.path.basename(d)).get('game_path', '')) for d in project_dirs()}
                gs = []
                for g_ in installed_games():
                    art = steam_art(g_['appid']) if g_['store'] == 'steam' else {}
                    gs.append({**g_, 'img': art.get('portrait') or art.get('header'), 'has_project': os.path.normcase(g_['path']) in have})
                return self.send(200, sorted(gs, key=lambda x: x['title'].lower()))
            if u.path == '/api/build': return self.send(200, mod_info(load_project(a('id'))))
            if u.path == '/api/build/log':
                f = os.path.join(load_project(a('id'))['dir'], SH.BUILD_LOG)
                with open(f, encoding='utf-8', errors='replace') as h: return self.send(200, {'text': h.read()[-60000:]})
            if u.path == '/api/hotfix/check': return self.send(200, hotfix_check(a('id')))
            if u.path == '/api/activity': return self.send(200, activity_full(a('id')))
            if u.path == '/api/activity_all': return self.send(200, activity_all())
            if u.path == '/api/estimate': return self.send(200, {'text': estimate(a('id'), a('cx', 'medium'))})
            if u.path == '/api/gpu': return self.send(200, {'gpu': gpu_status()})
            if u.path == '/api/local/models': return self.send(200, local_models())
            if u.path == '/api/usage': return self.send(200, usage(a('id')))
            if u.path == '/api/actual': return self.send(200, actual_sessions(a('id')))
            if u.path == '/api/text':
                return self.send(200, rel_text(a('id'), a('file')))
            if u.path == '/api/memory': return self.send(200, memory_find())
            if u.path.startswith('/vendor/') and u.path[8:] in VENDOR:  # xterm.js for the built-in terminal
                return self.send(200, open(os.path.join(HERE, 'vendor', u.path[8:]), 'rb').read(), VENDOR[u.path[8:]], cache=True)
            if u.path == '/api/app':
                if a('check'): update_now()  # «Перевірити оновлення»
                if a('wait'): _update_checked.wait(130)  # the page's first call waits for the start-up check (2 git calls, 60 s each)
                return self.send(200, app_info())
            if u.path == '/api/claude': return self.send(200, claude_info(a('id')))
            if u.path == '/api/me': return self.send(200, me_info())
            if u.path == '/api/setup': return self.send(200, setup_info(bool(a('fresh'))))
            if u.path == '/api/settings': return self.send(200, settings_info())
            if u.path == '/api/licenses': return self.send(200, {'text': open(LICENSES, encoding='utf-8').read() if os.path.isfile(LICENSES) else ''})
            if u.path == '/api/notices': return self.send(200, notices(int(a('since', '-1') or -1)))
            if u.path == '/api/backup': return self.send(200, backup_info())
            if u.path == '/api/glossary': return self.send(200, gloss_info(a('id'), a('kind') or 'glossary'))
            if u.path == '/api/dict': return self.send(200, dict_find(a('q') or '', int(a('o') or 0), own=a('own') == '1', letter=a('l'), section=a('s')))
            if u.path == '/api/providers': return self.send(200, providers_info())
            if u.path == '/api/mode_prices': return self.send(200, mode_prices(a('id')))
            if u.path == '/api/term/stream': return self.stream(term(a('id')), int(a('from', '0') or 0))
            if u.path == '/api/chat/events': return self.send(200, chat(a('id')).events(int(a('from', '0') or 0)))
            if u.path == '/api/chat/history': return self.send(200, chat_history(a('id'), a('session')))
            if u.path == '/api/idle': return self.send(200, {'idle': idle()})
            if u.path == '/api/ping': client_ping(a('cid')); return self.send(200, {'ok': True})
            self.send(404, {'error': 'not found'})
        except KeyError as e: self.send(404, {'error': f'проєкт {e} не знайдено'})
        except (ConnectionError, TimeoutError): pass  # the page went away
        except Exception as e: log_error('GET ' + u.path); self.send(500, {'error': f'{type(e).__name__}: {e}'})

    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if not self.guard(q): return
        try:
            n = int(self.headers.get('Content-Length') or 0); body = json.loads(self.rfile.read(n) or b'{}')
            if u.path == '/api/bye': client_bye(q.get('cid', [''])[0] or body.get('cid', '')); return self.send(200, {'ok': True})
            if u.path == '/api/create': return self.send(200, {'id': create(body)})
            if u.path == '/api/save': return self.send(*save_row(body))
            if u.path == '/api/review/start': return self.send(200, review_start(body))
            if u.path == '/api/review/stop': return self.send(200, review_stop(body))
            if u.path == '/api/quality/claude': return self.send(200, quality_prompt(body))
            if u.path == '/api/quality/ok': return self.send(200, quality_ok(body))
            if u.path == '/api/replace/find': return self.send(200, replace_find(body))
            if u.path == '/api/replace': return self.send(200, replace_apply(body))
            if u.path == '/api/check': return self.send(200, check_text(body))
            if u.path == '/api/trash': return self.send(200, trash_project(body))
            if u.path == '/api/claude/wt': return self.send(200, open_wt(body))
            if u.path == '/api/agent': return self.send(200, agent_set(body))
            if u.path == '/api/me': return self.send(200, me_set(body))
            if u.path == '/api/setup': return self.send(200, setup_do(body))
            if u.path == '/api/settings': return self.send(200, settings_set(body))
            if u.path == '/api/update': return self.send(200, update_install(body))
            if u.path == '/api/tasks': return self.send(200, tasks_set(body))
            if u.path == '/api/share/pick': return self.send(200, share_pick(body))
            if u.path == '/api/share/create': return self.send(200, share_create(body))
            if u.path == '/api/share/join': return self.send(200, share_join(body))
            if u.path == '/api/share/sync': return self.send(200, share_info(load_project(body.get('id', ''))) if share_run(body.get('id', '')) is not None else {})
            if u.path == '/api/share/leave': return self.send(200, share_leave(body))
            if u.path == '/api/share/hand': return self.send(200, share_hand(body))
            if u.path == '/api/share/role': p_ = load_project(body.get('id', '')); SH.set_role(p_['dir'], str(body.get('who')), str(body.get('role'))); share_run(p_['id']); return self.send(200, share_info(load_project(p_['id'])))
            if u.path == '/api/suggestion': return self.send(200, sugg_decide(body))
            if u.path == '/api/propose': return self.send(200, propose(body))
            if u.path == '/api/glossary/set': return self.send(*gloss_set(body))
            if u.path == '/api/backup/set': return self.send(200, backup_set(body))
            if u.path == '/api/backup/run': threading.Thread(target=backup_run, daemon=True).start(); return self.send(200, {**backup_info(), 'running': True})
            if u.path == '/api/backup/restore': return self.send(200, backup_restore(body))
            if u.path == '/api/dict/set': return self.send(200, dict_set(body))
            if u.path == '/api/decide': return self.send(200, decide(body))
            if u.path == '/api/decide/all': return self.send(200, decide_all(body))
            if u.path == '/api/memory': return self.send(200, memory_add(body))
            if u.path == '/api/text': return self.send(200, rel_text_set(body))
            if u.path == '/api/providers/set': return self.send(200, providers_set(body))
            if u.path == '/api/providers/check': return self.send(200, providers_check(body))
            if u.path == '/api/term/start': return self.send(200, term_start(body))
            if u.path == '/api/term/input': term(body['id']).write(body.get('data', '')); return self.send(200, {'ok': True})
            if u.path == '/api/term/resize': term(body['id']).resize(body['cols'], body['rows']); return self.send(200, {'ok': True})
            if u.path == '/api/term/stop': term(body['id']).stop(); return self.send(200, {'ok': True})
            if u.path.startswith('/api/chat/') and u.path[10:] in CHAT_DO: return self.send(200, CHAT_DO[u.path[10:]](body) or {'ok': True})
            if u.path == '/api/ai_row': return self.send(200, ai_row(body))
            if u.path.startswith('/api/local/') and (fn := {'install': local_install, 'set': local_set, 'start': local_start, 'stop': local_stop, 'merge': local_merge}.get(u.path[11:])):
                return self.send(200, fn(body))
            if u.path == '/api/hotfix': return self.send(200, hotfix_prompt(body))
            if fn := {'/api/build': build_start, '/api/build/stop': build_stop, '/api/hotfix/save': notes_save, '/api/hotfix/ai': hotfix_notes, '/api/code_trust': code_trust}.get(u.path): return self.send(200, fn(body))
            if u.path == '/api/pick_folder': f = pick_folder(); return self.send(200, folder_game(f) if f else {'path': ''})
            if u.path == '/api/pick_image': return self.send(200, pick_image())
            if u.path == '/api/game': return self.send(200, game_set(body))
            if u.path == '/api/import/pick': return self.send(200, pick_import(body.get('kind')))
            if u.path == '/api/export': return self.send(200, export_project(body))
            if u.path == '/api/receive': return self.send(200, receive_project(body))
            if u.path == '/api/import/remove': return self.send(200, remove_import(body))
            if u.path == '/api/import/add': return self.send(200, add_import(body))
            if u.path == '/api/open':
                p = load_project(body['id']); d = p['dir']
                target = {'game': p.get('game_path'), 'project': d, 'share': SH.folder(d), 'release': os.path.join(d, 'release'),
                          'glossary': first(d, 'glossary.md', 'work/glossary.md'),
                          'characters': first(d, 'characters.md', 'work/characters.md')}.get(body.get('what'))
                if target and os.path.exists(target): os.startfile(target); return self.send(200, {'ok': True})
                return self.send(404, {'error': 'Такого файлу чи теки немає'})
            if u.path == '/api/quit':  # no button any more (the window's X does it); kept for scripts and updates
                self.send(200, {'ok': True}); threading.Thread(target=lambda: (time.sleep(0.3), stop_now())).start(); return
            self.send(404, {'error': 'not found'})
        except (ConnectionError, TimeoutError): pass
        except ValueError as e: self.send(400, {'error': str(e)})
        except Exception as e: log_error('POST ' + u.path); self.send(400, {'error': f'{type(e).__name__}: {e}'})


def watchdog():
    t = time.time()
    while True:
        time.sleep(15)
        now = time.time()
        if now - t > 60: _last_ping[0] = now  # the PC slept: give the window time to ping again instead of quitting
        t = now
        if _last_ping[1] and now - _last_ping[0] > 120: stop_now()


SHELL = os.path.join(HERE, 'shell', 'bin', 'StudioShell.exe')  # built by setup.ps1 (studio/shell/build.ps1)


WINDOW = (1415, 1311)  # default window size (the owner's choice on a 2560×1440 screen); the same in shell/StudioShell.cs


def window_box():
    """Edge --app window: WINDOW, but never larger than 95% of the screen's work area (taskbar excluded), centred."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    if not ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
        return WINDOW, None
    aw, ah = r.right - r.left, r.bottom - r.top
    w, h = min(WINDOW[0], aw * 95 // 100), min(WINDOW[1], ah * 95 // 100)
    return (w, h), (r.left + (aw - w) // 2, r.top + max(0, (ah - h) // 3))


def open_window(url):
    if os.path.exists(SHELL) and '--edge' not in sys.argv:  # Windows 11 acrylic window; an older StudioShell.exe reads the address only
        pf = prefs(); subprocess.Popen([SHELL, url, '--zoom', str(pf['zoom'] / 100)] + ([] if pf['window'] else ['--default-size'])); return
    edge = next((e for e in EDGE if os.path.exists(e)), None)
    if edge:
        (w, h), pos = window_box()
        subprocess.Popen([edge, f'--app={url}', f'--window-size={w},{h}'] + ([f'--window-position={pos[0]},{pos[1]}'] if pos else []),
                         creationflags=0x08000000)
    else: webbrowser.open(url)


class Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second Studio bind the same busy port; without it the bind fails and the
    # second start just opens a window on the running one.
    request_queue_size = 128  # the default 5 is fewer than a starting page opens: Windows refuses the rest
    allow_reuse_address = False


def main():
    port = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else PORT
    window = '--no-window' not in sys.argv
    try:
        srv = Server(('127.0.0.1', port), H)
    except OSError:  # already running -> just show it (never for service starts)
        srv = take_over(port) if window else None
        if not srv:
            if window: open_window(f'http://127.0.0.1:{port}/')
            return
    threading.Thread(target=watchdog, daemon=True).start()
    try: agent_migrate()
    except (OSError, ValueError): log_error('agent_migrate')
    threading.Thread(target=check_updates, daemon=True).start()
    threading.Thread(target=share_loop, daemon=True).start()
    threading.Thread(target=backup_loop, daemon=True).start()
    threading.Thread(target=awake_loop, daemon=True).start()
    if window: open_window(f'http://127.0.0.1:{port}/')
    srv.serve_forever()


if __name__ == '__main__':
    main()
