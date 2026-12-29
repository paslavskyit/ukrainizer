"""Тест сторінки ЇҐЄ Studio в Edge без вікна: редактор (Esc, переноси \\r\\n, чернетка), «Перевірка», усі вкладки.

Запуск:  venv_uk\\Scripts\\python -I tools\\uitest.py [--shots ТЕКА] [--main | --build | --chat | --layout]     (без вибору — усі чотири, кожна в окремому процесі; їх можна пускати поруч)     Код виходу 0 і «OK» — усе гаразд.
Працює з вигаданим проєктом у тимчасовій теці й окремим профілем Edge: ваших проєктів і браузера не зачіпає.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64, json, os, shutil, socket, struct, subprocess, sys, tempfile, threading, time, urllib.request
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
# Browser discovery needs Windows' actual profile paths. Its data still goes to --user-data-dir.
_browser_paths = {k: os.environ[k] for k in ('LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'HOME') if k in os.environ}
import test_profile  # noqa: E402, F401
sys.path.insert(0, os.path.join(ROOT, 'studio'))
import studio as S  # noqa: E402

SHOTS = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
PARTS = ('--main', '--build', '--chat', '--layout')


class Page:
    """The smallest DevTools client: one page, commands one after another."""
    def __init__(self, url):
        host, path = url[5:].split('/', 1); name, port = host.split(':')
        self.s = socket.create_connection((name, int(port)), timeout=30); self.f = self.s.makefile('rb'); self.n = 0; self.errors = []
        self.s.sendall(f'GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: '
                       f'{base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
        while self.f.readline().strip(): pass

    def cmd(self, method, **params):
        self.n += 1; b = json.dumps({'id': self.n, 'method': method, 'params': params}).encode(); size = len(b)
        head = bytes([128 | size]) if size < 126 else bytes([254]) + struct.pack('>H', size)
        self.s.sendall(b'\x81' + head + b'\0\0\0\0' + b)
        while True:
            size = self.f.read(2)[1] & 127
            if size == 126: size = struct.unpack('>H', self.f.read(2))[0]
            elif size == 127: size = struct.unpack('>Q', self.f.read(8))[0]
            d = json.loads(self.f.read(size))
            if d.get('method') == 'Runtime.exceptionThrown':
                x = d['params']['exceptionDetails']; self.errors.append(x.get('exception', {}).get('description') or x.get('text'))
            if d.get('id') == self.n: return d.get('result', {})

    def js(self, code):
        r = self.cmd('Runtime.evaluate', expression=code, awaitPromise=True, returnByValue=True)
        if 'exceptionDetails' in r: raise AssertionError(code + ' -> ' + str(r['exceptionDetails'].get('exception', {}).get('description')))
        return r['result'].get('value')

    def wait(self, code, what, sec=15):
        end = time.time() + sec
        while time.time() < end:
            if self.js(f'!!({code})'): return
            time.sleep(0.1)
        if os.environ.get('UITEST_DEBUG'): print('DEBUG', self.js(os.environ['UITEST_DEBUG']))
        raise AssertionError('не дочекалися: ' + what)

    def key(self, key, vk):
        for t in ('keyDown', 'keyUp'): self.cmd('Input.dispatchKeyEvent', type=t, key=key, code=key, windowsVirtualKeyCode=vk)

    def size(self, w): self.cmd('Emulation.setDeviceMetricsOverride', width=w, height=900, deviceScaleFactor=1, mobile=False)

    def shot(self, name):
        if not SHOTS: return
        os.makedirs(SHOTS, exist_ok=True)
        with open(os.path.join(SHOTS, name + '.png'), 'wb') as f: f.write(base64.b64decode(self.cmd('Page.captureScreenshot')['data']))


A11Y = """(()=>{const F='button,a[href],select,input,textarea,summary,[tabindex]',out=[],seen=e=>e.getClientRects().length&&e.checkVisibility();
for(const e of document.querySelectorAll('.wrap *')){if(!seen(e)||e.closest('svg,.xterm'))continue;const n=e.tagName+'.'+e.className;
 if(e.hasAttribute('onclick')&&!e.matches(F)&&!e.querySelector(F)&&!e.closest('[role=listbox]'))out.push('лише миша: '+n);
 if(e.matches('button,select,input,textarea')&&!(e.innerText.trim()||e.getAttribute('aria-label')||e.title||e.labels&&e.labels.length||e.querySelector('img[alt]:not([alt=""])')))out.push('без назви: '+n);
 if(e.matches('img:not([alt])'))out.push('без alt: '+n);
 if([...e.childNodes].some(c=>c.nodeType===3&&c.textContent.trim())&&parseFloat(getComputedStyle(e).fontSize)<11)out.push('дрібно: '+n);}
return JSON.stringify(out)})()"""


def put(p, x):
    with open(p, 'w', encoding='utf-8') as f: json.dump(x, f, ensure_ascii=False)


def test(pg, d):
    tr = os.path.join(d, 'translation_uk.json'); count = lambda k: pg.js(f'CK.kinds.find(k=>k.key==="{k}").count')
    pg.wait("typeof DET!=='undefined'&&DET", 'проєкт')

    # editor: a line with \r\n is not "changed" when opened, Esc and the button undo, saving keeps \r\n
    pg.js("setTab('editor')"); pg.wait('ED.rows.length===4', 'рядки'); pg.js("edOpen('a')"); pg.wait("ED.row&&ED.row.id==='a'", 'рядок a')
    assert pg.js('ED.base.includes("\\r\\n")&&!edDirty()'), 'щойно відкритий рядок не змінено'

    def typed(t):
        pg.js("$('eduk').focus()"); pg.cmd('Input.insertText', text=t)
        assert pg.js('edDirty()&&!$("edcancel").disabled'), 'текст уведено'
    typed('X'); pg.key('Escape', 27); assert pg.js('!edDirty()'), 'Esc скасовує'
    typed('X'); pg.js("$('edcancel').click()"); assert pg.js('!edDirty()&&!localStorage["draft:"+CUR]'), '«Скасувати» скасовує'
    typed('!'); pg.js('edSave(false,false)'); pg.wait('!edDirty()', 'збереження')
    with open(tr, encoding='utf-8') as f: assert json.load(f)['a'].count('\r\n') == 1, 'збереження лишає \\r\\n'
    assert os.path.isdir(os.path.join(d, 'studio_backup')), 'копія перекладу перед першою правкою'
    typed('?'); pg.js("claudeTask('Запит')"); assert pg.js("TAB==='editor'&&!CL_AUTO"), 'незбережений рядок: завдання не лишається чекати іншої гри'
    pg.key('Escape', 27); pg.js("claudeTask('Запит','Інша_UA')"); assert pg.js("TAB==='editor'&&!CL_AUTO"), 'завдання іншої гри не починається тут'
    assert pg.js("(()=>{const b=document.createElement('button');b.textContent='<img src=x>';busy(b,()=>new Promise(()=>{}));return !b.querySelector('img')&&fmt('<img src=x>')==='0'})()"), 'чужий текст не стає розміткою'

    # draft: unsaved text survives a reload
    pg.js("edOpen('b')"); pg.wait("ED.row&&ED.row.id==='b'", 'рядок b'); typed(' чернетка')
    pg.js('CLOSING=true;window.old=1'); pg.cmd('Page.reload')
    pg.wait("typeof window.old==='undefined'&&typeof DET!=='undefined'&&DET", 'перезавантаження')
    pg.js("setTab('editor')"); pg.wait("ED.row&&ED.row.id==='b'&&$('eduk').value.endsWith(' чернетка')&&edDirty()", 'чернетку відновлено')
    pg.key('Escape', 27); assert pg.js('!edDirty()&&!localStorage["draft:"+CUR]'), 'чернетку скасовано'

    # A draft based on an earlier file must survive a reload and remain recoverable.
    pg.js('localStorage["draft:"+CUR]=JSON.stringify({k:"b",base:"інша версія",text:"моя чернетка"});renderEditor()')
    pg.wait("edDirty()&&$('eduk').value==='моя чернетка'&&$('edmsg').querySelector('.conf')", 'конфлікт чернетки')
    assert pg.js("edDraft().text==='моя чернетка'")
    pg.js('edTake()')
    assert pg.js('!edDirty()&&!edDraft()')
    # «Перевірка»
    pg.js("setTab('check')"); pg.wait('CK&&CK.items', 'перевірка')
    assert count('tags') == 1, 'зламана змінна'
    assert count('same') == 1, 'різний переклад того самого'
    pg.js('CKK="same";ckDraw()'); x = pg.js('$("page").innerText')
    assert all(s in x for s in ('Убити їх', 'Убийте їх', 'перед ним:', 'після нього:')), ('варіанти показано з контекстом', x); pg.shot('same')
    pg.js('document.querySelector(\'.spot button[data-k="c"]\').click()'); pg.wait("TAB==='editor'&&ED.row&&ED.row.id==='c'", 'клік по місцю відкриває саме цей рядок'); pg.js("setTab('check')"); pg.wait('CK&&CK.items', 'знову перевірка')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'check_{w}')
        assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: немає горизонтальної прокрутки'
        x = json.loads(pg.js('(()=>{const r=e=>document.querySelector(e).getBoundingClientRect(),t=r("#cltab"),o=r(".tools");return JSON.stringify([o.bottom,t.top])})()'))
        assert x[0] <= x[1], f'{w}px: вкладки не налазять на кнопки {x}'
    pg.js('CKK="tags";ckDraw();ckOk(CK.items.findIndex(x=>x.kind==="tags"),document.querySelector("#page table button:last-child"))')
    pg.wait('CK.kinds.find(k=>k.key==="tags").count===0', '«Залишити»')
    pg.wait('!$("toast").classList.contains("on")', 'сповіщення зникає', 8)
    pg.js('CK=null;renderCheck()'); pg.wait('CK&&CK.items', 'повторна перевірка'); assert count('tags') == 0, 'рішення запам\'ятано'
    assert S.rows_query('T_UA')['counts']['warn'] == 0, '«З попередженнями» теж зважає на «Залишити»'
    pg.js('CKK="same";ckDraw();ckOpen(CK.items.findIndex(x=>x.kind==="same"))')
    pg.wait("TAB==='editor'&&ED.row&&['b','c'].includes(ED.row.id)", '«Виправити» відкриває рядок')

    # Claude as a proofreader: the price first, then remarks with a ready fix; one click writes it
    S.ClaudeOnce = FakeClaude
    pg.js("setTab('overview');CK=null;setTab('check')"); pg.wait("$('rev')&&$('rev').textContent.includes('Почати · ≈ $')", 'ціна перед початком'); pg.shot('review_start')
    pg.js("[...document.querySelectorAll('#rev button')].find(b=>b.textContent.includes('Почати')).click()")
    pg.wait("CK&&CKK==='ai'&&CK.items.some(x=>x.kind==='ai')&&$('page').textContent.includes('Прийняти')", 'зауваження Claude', 20); pg.shot('review_done')
    assert pg.js("CK.kinds[0].count") == 1 and pg.js("$('page').textContent.includes('Вбийте їх')"), 'зауваження з виправленням'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'рецензент: {bad}'
    pg.js("[...document.querySelectorAll('#page table button')].find(b=>b.textContent.includes('Прийняти')).click()"); pg.wait("CK.kinds[0].count===0", 'прийнято')
    with open(tr, encoding='utf-8') as f: assert json.load(f)['b'] == 'Вбийте їх', 'виправлення записано'
    S.save_row({'id': 'T_UA', 'k': 'b', 'uk': 'Убити їх'}); pg.js("CK=null")

    # find and replace: preview, replace, take it back; the history brings an old text back into the field
    pg.js("setTab('overview');setTab('editor')"); pg.wait("ED.info&&ED.row", 'редактор')
    if pg.js('edDirty()'): pg.key('Escape', 27)
    pg.js("rpOpen();$('rp-f').value='їх';$('rp-r').value='усіх';rpFind()"); pg.wait('RP.length===2', 'знайдено рядки'); pg.shot('replace')
    pg.js('rpDo()'); pg.wait('RPUNDO.length===2', 'замінено')
    with open(tr, encoding='utf-8') as f: x = json.load(f); assert (x['b'], x['c']) == ('Убити усіх', 'Убийте усіх'), x
    pg.js('rpDo()'); pg.wait('!RPUNDO.length&&!RP.length', 'заміну скасовано')
    with open(tr, encoding='utf-8') as f: assert json.load(f)['b'] == 'Убити їх', 'скасування заміни'
    pg.js("rpStale();$('rp-f').value='значення';$('rp-r').value='';rpFind()"); pg.wait('RP.length===1', 'порожній рядок')
    assert pg.js('RP[0].bad.length>0&&!RP[0].on&&$("rp-do").disabled'), 'рядок, що зламається, не позначено'
    pg.js("closeM('m-rep');ED.q='';edOpen('b',true)"); pg.wait("ED.row.id==='b'&&ED.row.history.some(h=>h.old==='Убити усіх')", 'історія')
    # typing while another row is still being read: the late answer must not take the text away
    assert pg.js("(async()=>{const k=api;window.api=(p,b)=>k(p,b).then(async r=>{if(p.startsWith('/api/row?')){window.api=k;await new Promise(f=>setTimeout(f,400));}return r;});"
                 "const late=edOpen('c',true);edPut('Убити усіх');await late;return edDirty()&&ED.sel==='b'&&ED.row.id==='b'&&$('eduk').value==='Убити усіх'&&document.querySelector('.er.on').dataset.k==='b'})()"), 'набране лишається, коли інший рядок довантажився'
    pg.js("edPut('Убити усіх')"); assert pg.js('edDirty()'), 'варіант з історії в полі'
    pg.key('Escape', 27); assert pg.js('!edDirty()'), 'Esc'

    # problems of a project's files are shown on the overview
    pj = os.path.join(d, 'project.json'); put(pj, {'format': 1, 'game_path': d, 'title': 'Тестова гра', 'build': 'tools/нема.py'})
    pg.js("setTab('overview')"); pg.wait("$('page').textContent.includes('скрипту збірки «tools/нема.py»')", 'проблеми з файлами проєкту'); pg.shot('health')
    put(pj, {'game_path': d, 'title': 'Тестова гра'})

    # the next stage's session is offered on the overview and the «Claude» tab, not while Claude works
    sj = os.path.join(d, 'session.json'); put(sj, {'now': None, 'next': {'stage': 'review', 't': 1, 'done': 'Усе перекладено.', 'open': 'ти чи ви'}})
    pg.js("setTab('strings');setTab('overview');refreshDetails()"); pg.wait("$('page').textContent.includes('Почати сесію «Редактура')&&$('page').textContent.includes('ти чи ви')", 'наступна сесія в «Огляді»'); pg.shot('session')
    pg.js("window.keepTask=claudeTask;claudeTask=p=>{window.task=p};TERMS[CUR]={running:true};window.keepAct=DET.activity;DET.activity={claude:{state:'working'}};clNext();delete TERMS[CUR];DET.activity=keepAct")
    time.sleep(0.5); assert pg.js("typeof task==='undefined'"), 'працюючий Claude не обривається'
    pg.js("window.keepTask=claudeTask;claudeTask=p=>{window.task=p};clNext()"); pg.wait("window.task&&task.includes('stages/3-review.md')", 'запит нової сесії'); pg.js('claudeTask=keepTask')
    pg.js("setTab('claude')"); pg.wait("CL&&$('clbar')&&$('clbar').textContent", 'вкладка Claude')
    assert pg.js("CL.claude=true;clBar();stgDraw();$('ch-stage').textContent.includes('Почати сесію')&&$('ch-stage').textContent.includes('ти чи ви')"), 'наступний етап на вкладці «ШІ»'
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'session_claude_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: вкладка Claude без горизонтальної прокрутки'
    # «Завдання»: parts of every stage, who has taken which; a part taken here is the user's, someone else's is not taken silently
    for f in ('batches', 'out', S.TK.CLAIMS): os.makedirs(os.path.join(d, f), exist_ok=True)
    put(os.path.join(d, 'batches', 'b01.json'), [{'id': 'a', 'en': 'One'}]); put(os.path.join(d, 'batches', 'b02.json'), [{'id': 'b', 'en': 'Kill them all'}])
    put(os.path.join(d, 'batches', 'b03.json'), [{'id': 'c', 'en': 'Two'}]); put(os.path.join(d, 'out', 'b01.json'), [{'id': 'a', 'uk': 'Один'}])
    put(os.path.join(d, S.TK.CLAIMS, 'b03.json'), {'who': 'olena', 'by': 'Олена', 't': time.time()})
    pg.js("setTab('overview');setTab('strings');refreshDetails()"); pg.wait("$('tkcard')&&document.querySelectorAll('#tkcard button.tk').length===3", 'картка «Завдання»')
    assert pg.js("$('tkcard').textContent.includes('Редактура')&&document.querySelector('#tkcard button.tk.done b').textContent==='1'&&document.querySelector('#tkcard button.tk.taken').title.includes('Олена')"), 'стани частин'
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'tasks_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Завдання» без горизонтальної прокрутки'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'завдання: {bad}'
    pg.js("tkOpen('b03')"); pg.wait("$('tkd')&&$('tkd').textContent.includes('домовилися')&&!document.querySelector('.modal.on')", 'чужа частина: попередження під сіткою, без вікна')
    pg.js("document.querySelector('#tkcard button.tk.free').click()"); pg.wait("$('tkd').textContent.includes('частина 2')&&document.querySelector('#tkcard button.tk[aria-expanded=true] b').textContent==='2'", 'подробиці частини'); pg.shot('task_part')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'подробиці частини: {bad}'
    pg.js("[...$('tkd').querySelectorAll('button')].find(b=>b.textContent==='Взяти собі').click()")
    pg.wait("document.querySelector('#tkcard button.tk.mine')&&document.querySelector('#tkcard button.tk.mine b').textContent==='2'", 'частину взято')
    assert S.jload(os.path.join(d, S.TK.CLAIMS, 'b02.json'))['who'] == S.PL.me()['id'], 'захоплення записано на цього учасника'
    pg.js("window.keepTask=claudeTask;claudeTask=p=>{window.task=p}")
    pg.js("[...document.querySelectorAll('#tkcard button')].find(b=>b.textContent.includes('Продовжити мої з ШІ')).click()")
    pg.wait("window.task&&task.includes('лише частини: b02')&&!task.includes('b03')", 'агент отримує лише ваші частини'); pg.js('claudeTask=keepTask;delete window.task')
    # all translated and edited: one line a stage; unfolded, the cells show how much the checks corrected; a part opens in the editor and in «Перевірка»
    shutil.rmtree(os.path.join(d, S.TK.CLAIMS)); put(os.path.join(d, 'out', 'b02.json'), [{'id': 'b', 'uk': 'Убити їх'}]); put(os.path.join(d, 'out', 'b03.json'), [{'id': 'c', 'uk': 'Убийте їх'}])
    for f in ('review', 'review_out'): os.makedirs(os.path.join(d, f))
    put(os.path.join(d, 'review', 'review1.json'), [{'id': 'a', 'en': 'One'}, {'id': 'b', 'en': 'Kill them all'}, {'id': 'c', 'en': 'Two'}]); put(os.path.join(d, 'review_out', 'review1.json'), [{'id': 'b', 'uk': 'Убити їх', 'why': 'звучання'}])
    pg.js("TKP=null;refreshDetails()"); pg.wait("$('tkcard')&&$('tkcard').textContent.includes('3 частини · виправлено на перевірках 1 рядок')&&$('tkcard').textContent.includes('1 частина · виправлено 1 рядок')&&!document.querySelector('#tkcard .tk')", 'готові етапи згорнуто в рядок')
    assert not pg.js("/Взяти|Ви тут/.test($('tkcard').textContent)"), 'про інших людей — лише коли вони є'
    pg.js("document.querySelector('#tkcard button[aria-label^=\"Показати: Переклад\"]').click()"); pg.wait("document.querySelectorAll('#tkcard .tkparts .tk').length===3", 'етап розгорнуто')
    assert pg.js("[...document.querySelectorAll('#tkcard .tkparts .tk')].map(x=>x.innerText.replace(/\\s+/g,' ')).join('|')") == '1 0 %|2 100 %|3 0 %', 'частка виправлених рядків'
    pg.js("[...document.querySelectorAll('#tkcard .seg button')][1].click()"); assert pg.js("document.querySelector('#tkcard .tk b').textContent") == '2', 'спершу найбільше правок'
    pg.js("tkOpen('b02')"); pg.wait("$('tkd')&&$('tkd').textContent.includes('Перечитати з ШІ')", 'готова частина')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'parts_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: частини без горизонтальної прокрутки'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'частини: {bad}'
    pg.js("[...$('tkd').querySelectorAll('button')].find(b=>b.textContent.includes('Показати виправлені')).click()"); pg.wait("TAB==='editor'&&ED.info&&ED.total===1&&ED.rows[0].id==='b'&&$('edp').textContent.includes('частина 2')", 'рядки частини в редакторі')
    pg.shot('part_editor'); pg.js("$('edp').click()"); pg.wait("!$('edp')&&ED.total>1", 'фільтр частини знято')
    pg.js("tkReread('b02')"); pg.wait("TAB==='check'&&$('rev')&&$('rev').textContent.includes('частина 2»: ШІ вже прочитав')", 'частину вже прочитано')
    ai = S.jload(os.path.join(d, S.AI_FILE)); ai['seen'].pop('b'); put(os.path.join(d, S.AI_FILE), ai); pg.js("setTab('strings');tkReread('b02')")
    pg.wait("TAB==='check'&&$('rev')&&$('rev').textContent.includes('Переклад, частина 2 (1)')&&/Почати · ≈/.test($('rev').textContent)", '«Перевірка» питає про частину'); assert not S.REVIEW.get('T_UA', {}).get('on'), 'клік сам не запускає ШІ'; pg.shot('part_check')
    # the stages are buttons: a panel under the strip, the keyboard, no AI by a mere click
    pg.js("window.keepTask=claudeTask;delete window.task;claudeTask=p=>{window.task=p};setTab('overview');$('stagepick').click()"); pg.wait("document.querySelectorAll('.stepb').length===8", 'етапи — кнопки')
    pg.js("document.querySelector('.stepb[data-k=edit]').focus();document.activeElement.click()"); pg.wait("$('stp')&&$('stp').textContent.includes('Виправлено 1 рядок')&&document.activeElement.dataset.k==='edit'", 'панель етапу')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'stage_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: панель етапу вміщується'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'панель етапу: {bad}'
    pg.key('ArrowRight', 39); assert pg.js("document.activeElement.dataset.k") == 'proof', 'стрілка — наступний етап'
    quiet = "DET.activity={};DET.pipeline[0].state='done';"  # the files were written a second ago: to Studio the AI seems to be at work
    assert pg.js("DET.activity={live:true};document.activeElement.click();$('stp').textContent.includes('Почати')") is False, 'поки ШІ працює, запуску немає'
    assert pg.js(quiet + "stpDraw();document.querySelector('.stepb[data-k=proof]').parentElement.classList.contains('next')"), 'наступний етап виділено'
    assert pg.js(quiet + "stpDraw();$('stp').textContent.includes('Почати сесію')&&typeof task==='undefined'"), 'сам клік не запускає ШІ'
    pg.js("window.keepNext=clNext;clNext=()=>claudeTask(DET.next.prompt);" + quiet + "stpDraw();[...$('stp').querySelectorAll('button')].find(b=>b.textContent.includes('Почати сесію')).click()"); pg.wait("window.task&&task.includes('stages/3-review.md')", 'запуск — окрема кнопка')
    pg.js("if($('stepsbox').hidden)stageToggle()"); pg.key('Escape', 27); assert pg.js("$('stepsbox').hidden&&document.activeElement.id==='stagepick'"), 'Esc закриває панель'
    pg.js("if($('stepsbox').hidden)stageToggle();stpOpen('release')"); assert pg.js("$('stp').textContent.includes('Чекає, поки закінчиться')&&!$('stp').textContent.includes('Почати')"), 'етап, що чекає, не запускається'
    pg.js("STP=null;stpDraw();clNext=keepNext;claudeTask=keepTask;delete window.task;setTab('strings')")
    for f in ('batches', 'out', 'review', 'review_out'): shutil.rmtree(os.path.join(d, f))
    pg.js("refreshDetails()"); pg.wait("!$('tkcard')", 'без частин картки немає')
    # «Глосарій»: glossary.md as tables to edit in place; how often a term occurs; the dictionary with own additions
    gp = os.path.join(d, 'glossary.md'); S.GTERMS.EXTRA = os.path.join(tempfile.mkdtemp(), 'extra.csv')
    open(gp, 'w', encoding='utf-8').write('# Глосарій\n\n## Бій\n- На «ти».\n\n| EN | UK | Примітка |\n|---|---|---|\n| Kill | вбити | дієслово |\n| Value | значення | |\n\nКінець.\n')
    pg.js("GL.kind='glossary';GL.q='';setTab('gloss')"); pg.wait("document.querySelectorAll('#glbody table.gl tr.row').length===2", 'вкладка «Глосарій»')
    assert pg.js("document.querySelector('#glbody tr.row td.use button').textContent.includes('2')&&document.querySelector('#glbody tr.row td.use .warn').textContent.includes('інакше 2')"), 'термін у грі: 2 рядки, обидва інакше'
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'gloss_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1&&document.querySelector(".tabs").scrollWidth<=document.querySelector(".tabs").clientWidth+1'), f'{w}px: «Глосарій» і вкладки вміщуються'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'глосарій: {bad}'
    pg.js("document.querySelector('#glbody tr.row td.act button').click()"); pg.wait("document.querySelectorAll('#gl-ed input').length===3", 'рядок у полях')
    pg.js("{const i=document.querySelectorAll('#gl-ed input');i[1].value='убити';glSave(document.querySelector('#gl-ed .primary'))}"); pg.wait("!$('gl-ed')&&$('glbody').textContent.includes('убити')", 'збережено')
    assert '| Kill | убити | дієслово |' in open(gp, encoding='utf-8').read() and 'Кінець.' in open(gp, encoding='utf-8').read(), 'рядок замінено на місці, решта файлу ціла'
    pg.js("glAdd(1,0)"); pg.js("{const i=document.querySelectorAll('#gl-ed input');i[0].value='Boss';i[1].value='бос | головний';glSave(document.querySelector('#gl-ed .primary'))}"); pg.wait("$('glbody').textContent.includes('Boss')", 'додано')
    assert '| Value | значення | |\n| Boss | бос / головний | |\n\nКінець.' in open(gp, encoding='utf-8').read(), ('новий рядок у кінці таблиці', open(gp, encoding='utf-8').read())
    open(gp, 'a', encoding='utf-8').write('ШІ дописав\n'); pg.js("glEdit([...document.querySelectorAll('#glbody tr.row td.act button')].map(b=>b.getAttribute('onclick').match(/'(.*)'/)[1]).pop())")
    g_ = open(gp, encoding='utf-8').read(); open(gp, 'w', encoding='utf-8').write(g_.replace('| Boss |', '| Boss! |'))
    pg.js("glSave(document.querySelector('#gl-ed .primary'),true)"); pg.wait("!$('gl-ed')&&$('glbody').textContent.includes('Boss!')", 'чужа зміна — не перезаписано, перечитано')
    g_ = open(gp, encoding='utf-8').read(); open(gp, 'w', encoding='utf-8').write(g_.replace('| Boss! |', "| Devil's Den |")); pg.js('glLoad()'); pg.wait("$('glbody').textContent.includes('Devil')", 'апостроф')
    pg.js("[...document.querySelectorAll('#glbody tr.row')].pop().querySelector('td.act button').click()"); pg.wait("$('gl-ed')", 'рядок відкрито'); pg.js("document.querySelectorAll('#gl-ed input')[1].value='Лігво'")
    pg.js("setTab('overview');select('Інша_UA');glFind('x');(async()=>{await refreshDetails(true);window.calm=1})()"); pg.wait('window.calm', 'дані перечитано')
    assert pg.js("TAB==='gloss'&&CUR==='T_UA'&&document.querySelectorAll('#gl-ed input')[1].value==='Лігво'"), 'набране в глосарії не губиться'
    pg.js("glCancel();[...document.querySelectorAll('#glbody tr.row')].pop().querySelector('td.use button').click()"); pg.wait("TAB==='editor'&&$('edq')&&$('edq').value===\"Devil's Den\"", 'термін з апострофом: клік на «У грі»'); pg.js("setTab('gloss')"); pg.wait("$('glq')&&document.querySelector('#glbody tr.row')", 'назад')
    pg.js("$('glq').value='значення';$('glq').dispatchEvent(new Event('input'))"); pg.wait("document.querySelectorAll('#glbody tr.row').length===1", 'пошук')
    pg.js("glFind('Kill')"); pg.wait("TAB==='editor'&&$('edq')&&$('edq').value==='Kill'", 'клік на «У грі» — рядки в редакторі')
    pg.js("GL.q='';GL.kind='characters';setTab('gloss')"); pg.wait("$('glbody').textContent.includes('Персонажів ще немає')", 'персонажів ще немає')
    pg.js("glNew()"); pg.js("{const i=document.querySelectorAll('#gl-ed input');i[0].value='Freya';i[1].value='Фрея';i[2].value='ж';glSave(document.querySelector('#gl-ed .primary'))}"); pg.wait("$('glbody').textContent.includes('Фрея')", 'перший персонаж')
    assert '| Freya | Фрея | ж |' in open(os.path.join(d, 'characters.md'), encoding='utf-8').read(), 'characters.md створено'
    pg.js("setTab('overview')"); pg.wait("[...document.querySelectorAll('#page button')].some(b=>b.textContent==='Персонажі')", 'кнопки глосарія в «Огляді»')
    pg.js("[...document.querySelectorAll('#page button')].find(b=>b.textContent==='Персонажі').click()"); pg.wait("TAB==='gloss'&&GL.kind==='characters'", '«Персонажі» з «Огляду» — у вкладку')
    pg.js("glKind('dict')"); pg.wait("GL.dict&&GL.dict.rows.length===100&&GL.dict.rows.every(e=>/^[^a-z]*a/i.test(e.en))&&$('glbody').textContent.includes('Показати ще')", 'словник: літера A, 100 і «Показати ще»')
    pg.js("dictLetter('S')"); pg.wait("GL.dict.rows.length&&GL.dict.rows.every(e=>/^[^a-z]*s/i.test(e.en))", 'словник: літера S')
    n = pg.js("GL.dict.total"); pg.js("[...document.querySelectorAll('#glbody button')].find(b=>b.textContent==='Показати ще').click()"); pg.wait(f"GL.dict.rows.length===Math.min({n},200)", 'ще 100')
    pg.js("$('glq').value='checkpoint';GL.q='checkpoint';glDraw()"); pg.wait("$('glbody').textContent.includes('контрольна точка')", 'словник: пошук')
    pg.shot('dict'); bad = json.loads(pg.js(A11Y)); assert not bad, f'словник: {bad}'
    pg.js("[...document.querySelectorAll('#glbody button')].find(b=>b.textContent==='У глосарій').click()"); pg.wait("GL.data.glossary&&GL.data.glossary.text.includes('контрольна точка')", 'зі словника в глосарій')
    pg.js("dictNew();$('dc-en').value='Zzzterm';$('dc-uk').value='тестик; інший';dictSave(document.querySelector('#dictform .primary'))"); pg.wait("$('glbody').textContent.includes('Zzzterm')&&$('glbody').textContent.includes('ваш')", 'своє доповнення словника')
    assert [e['uk'] for e in S.GTERMS.entries() if e['en'] == 'Zzzterm'] == [['тестик', 'інший']] and S.GTERMS.find('A zzzterm here'), 'доповнення в extra.csv, підказки його бачать'
    pg.js("GL.kind='glossary';GL.q=''")

    # «Спільна робота»: the project goes to a shared folder, the user is its coordinator; someone else joins from that folder
    cloud = tempfile.mkdtemp(); S._picked.add(os.path.normcase(os.path.abspath(cloud)))
    pg.js("setTab('settings')"); pg.wait("$('sharecard')&&$('sharecard').textContent.includes('Зробити спільним')", 'картка «Спільна робота»')
    uid = S.load_project('T_UA')['uid']; assert pg.js(f"$('page').textContent.includes('Ідентифікатор перекладу: {uid}')"), 'ідентифікатор у «Налаштуваннях»'
    pg.js(f"api('/api/share/create',{{id:CUR,path:{json.dumps(cloud)}}}).then(r=>{{DET.share=r;$('sharecard').innerHTML=shareCard()}})")
    pg.wait("DET.share&&$('sharecard').textContent.includes('Координатор: ви')&&$('sharecard').textContent.includes('надіслано')", 'проєкт спільний, ви — координатор')
    # the invitation: ready to send, with the link and the name of the folder; the invited person's Studio finds the project itself
    x = pg.js("$('sh-link').value='https://drive.example/abc';inviteText($('sh-link').value.trim())"); assert all(s in x for s in ('«Тестова гра»', 'https://drive.example/abc', '→ T_UA.')) and pg.js("inviteText('')").count('(посилання на теку)') == 1, x
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.js("$('sharecard').scrollIntoView()"); pg.shot(f'invite_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: запрошення вміщується'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'запрошення: {bad}'
    S.cloud_roots = lambda: [cloud]; assert not S.share_found(), 'власний спільний проєкт не пропонується'
    sc = os.path.join(cloud, 'T_UA'); assert os.path.isfile(os.path.join(sc, 'members.json')) and os.path.isfile(os.path.join(sc, 'units.json')) and not os.path.exists(os.path.join(sc, S.PL.LOCAL)), 'файли в спільній теці, local.json — ні'
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'share_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Спільна робота» без горизонтальної прокрутки'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'спільна робота: {bad}'
    put(os.path.join(sc, 'members', "bo'b.json"), {'name': 'Боб'}); pg.js("refreshDetails()"); pg.wait("$('sharecard')&&$('sharecard').querySelector('select')", 'учасник у списку')
    pg.js("{const s=$('sharecard').querySelector('select');s.value='editor';s.dispatchEvent(new Event('change'))}"); pg.wait("$('toast').textContent==='Роль змінено'&&$('sharecard').querySelector('select').value==='editor'", 'роль змінено')
    os.remove(os.path.join(sc, 'members', "bo'b.json"))
    # roles: a proposal waits for the coordinator in «Огляд»; two people's versions of one line show in the editor
    pg.js("setTab('overview')"); pg.wait("[...document.querySelectorAll('button')].some(b=>b.textContent.includes('Запропонувати термін'))", 'кнопка пропозиції')
    pg.js("[...document.querySelectorAll('button')].find(b=>b.textContent.includes('Запропонувати термін')).click()"); pg.wait("$('m-prop').classList.contains('on')&&document.activeElement===$('pr-en')", 'вікно пропозиції')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'пропозиція: {bad}'
    # the details read before the proposal arrive after it: the new card must stay
    assert pg.js("(async()=>{const k=api;let got;const read=new Promise(f=>got=f);window.api=(p,b)=>k(p,b).then(async r=>{if(p.startsWith('/api/project?')){window.api=k;got();await new Promise(f=>setTimeout(f,700));}return r;});"
                 "const old=refreshDetails(true);await read;$('pr-en').value='Checkpoint';$('pr-uk').value='контрольна точка';await propSend(document.querySelector('#m-prop .primary'));await old;"
                 "return $('page').textContent.includes('Пропозиції учасників (1)')})()"), 'застаріла відповідь не затирає нової пропозиції'
    pg.wait("!$('m-prop').classList.contains('on')&&$('page').textContent.includes('Пропозиції учасників (1)')&&[...document.querySelectorAll('#page button')].some(b=>b.textContent==='Прийняти')", 'пропозиція в картці глосарія'); pg.shot('proposal')
    pg.js("[...document.querySelectorAll('#page button')].find(b=>b.textContent==='Прийняти').click()"); pg.wait("!$('page').textContent.includes('Пропозиції учасників')", 'прийнято')
    t = open(os.path.join(d, 'glossary.md'), encoding='utf-8').read().lower(); assert t.count('| checkpoint |') == 1 and '| checkpoint | контрольна точка |' in t, ('термін у glossary.md один раз', t)
    jd = os.path.join(d, S.PL.EDITS); os.makedirs(jd, exist_ok=True); cur = S.load_project('T_UA') and S.project_data(d)['rows'][S.project_data(d)['index']['c']]['uk']
    for n, (who_, txt, t_) in enumerate((('olena', 'Варіант Олени', 1), ('petro', 'Варіант Петра', 2))):
        with open(os.path.join(jd, who_ + '.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps({'ts': time.time() + t_, 'id': 'c', 'old': cur, 'new': txt, 'by': who_.capitalize(), 't': f'12:0{n}'}, ensure_ascii=False) + '\n')
    pg.js("ED.f='clash';setTab('editor')"); pg.wait("$('edf')&&[...$('edf').options].some(o=>o.value==='clash'&&o.text.includes('(1)'))&&ED.rows.length===1", 'фільтр «Різні правки людей»')
    pg.js("edOpen('c')"); pg.wait("ED.row&&ED.row.id==='c'&&$('page').textContent.includes('Двоє змінили цей рядок водночас')&&$('page').textContent.includes('Варіант Олени')", 'банер конфлікту'); pg.shot('clash')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'конфлікт: {bad}'
    shutil.rmtree(os.path.join(d, S.SH.PROPOSALS), ignore_errors=True); os.remove(os.path.join(jd, 'olena.jsonl')); os.remove(os.path.join(jd, 'petro.jsonl')); pg.js("ED.f='all'")
    # a translator's edit is a suggestion; an editor / the coordinator accepts it in the same panel
    keep_role = S.my_role; S.my_role = lambda d_: 'translator'
    pg.js("ED.f='all';edOpen('v',true)"); pg.wait("ED.row&&ED.row.id==='v'&&$('edsave').textContent.includes('Запропонувати')", 'перекладач: «Запропонувати»')
    pg.js("$('eduk').value='Значення {0} нове';edInput();edSave(false,false)"); pg.wait("ED.row.suggestions&&ED.row.suggestions.length===1&&$('page').textContent.includes('чекають рішення редактора')", 'пропозиція збережена, рядок не змінено')
    assert S.project_data(d)['rows'][S.project_data(d)['index']['v']]['uk'] != 'Значення {0} нове', 'переклад не змінився'
    S.my_role = keep_role; pg.js("edOpen('v',true)"); pg.wait("[...document.querySelectorAll('#page button')].some(b=>b.textContent==='Прийняти')", 'координатор бачить «Прийняти»'); pg.shot('suggestion')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'пропозиції: {bad}'
    pg.js("[...document.querySelectorAll('#page button')].find(b=>b.textContent==='Прийняти').click()"); pg.wait("$('toast').textContent==='Прийнято'", 'прийнято')
    assert S.project_data(d)['rows'][S.project_data(d)['index']['v']]['uk'] == 'Значення {0} нове' and not S.suggestions(d), 'пропозицію прийнято в переклад'
    assert pg.js("!document.documentElement.innerHTML.replace(/<script[\\s\\S]*?<\\/script>/g,'').includes('${')"), 'на сторінці немає неопрацьованих ${…}'
    pg.js("setTab('settings')"); pg.wait("$('sharecard')&&$('sharecard').textContent.includes('Відключити')", 'назад до «Налаштувань»')
    pg.js("api('/api/share/leave',{id:CUR}).then(()=>{DET.share=null;$('sharecard').innerHTML=shareCard()})"); pg.wait("$('sharecard').textContent.includes('Зробити спільним')", 'відключено')
    app_was = S.PL.APPDATA; S.PL.APPDATA = tempfile.mkdtemp(); put(os.path.join(S.PL.APPDATA, 'me.json'), {'name': 'Олена'})  # someone else joins
    lbu = S.local_by_uid; S.local_by_uid = lambda uid: []  # another computer: this translation is not there yet
    pg.js("openNew()"); pg.wait("$('g-found').textContent.includes('Тестова гра')&&$('g-found').querySelector('button').textContent==='Приєднатися'", 'спільний проєкт знайдено сам'); pg.shot('found')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'знайдений проєкт: {bad}'
    pg.js("closeM('m-new')"); j = S.share_join({'path': sc}); jd = S.project_path(j['id'])
    assert j['id'] != 'T_UA' and os.path.isfile(os.path.join(jd, 'units.json')) and 'спільного проєкту' in S.received_prompt(S.load_project(j['id'])), 'приєднання: новий проєкт, ШІ спершу перегляне'
    S.local_by_uid = lbu
    try: S.share_join({'path': sc}); assert False, 'двічі приєдналися'
    except ValueError as e: assert 'вже приєдналися' in str(e), e
    assert 'Гру перекладають кілька людей' in S.brief(j['id']) and 'не координатор' in S.brief(j['id']), 'бриф учасника'
    assert 'members/олена.json' in os.listdir(os.path.join(sc, 'members')) or os.path.isfile(os.path.join(sc, 'members', 'олена.json')), 'учасник записав себе'
    shutil.rmtree(jd); S.PL.APPDATA = app_was
    pg.js("openNew()"); pg.wait("$('m-new').classList.contains('on')", 'новий проєкт'); pg.size(1024); time.sleep(0.2); pg.shot('new_join_1024')
    assert pg.js("[...document.querySelectorAll('#m-new button')].some(b=>b.textContent.includes('Приєднатися'))&&$('m-new').querySelector('.dlg').scrollWidth<=$('m-new').querySelector('.dlg').clientWidth+1"), 'кнопка «Приєднатися» вміщується'
    pg.js("closeM('m-new')")
    pg.js("setTab('claude')"); pg.wait("CL&&$('clbar')&&$('clbar').textContent", 'назад на вкладку Claude')

    # the agent works through the account or the key of «Anthropic API»: one key, chosen in the settings, shown elsewhere
    key = 'sk-ant-api03-' + 'x' * 40 + 'WXYZ'; pc = {'path': 'c', 'version': '2.1', 'signed': True, 'how': 'підписка Max'}; sk = {'state': 'ok', 'at': ''}
    S.PC.claude_state = lambda env=None: dict(pc); S.PC.skill_state = lambda k: dict(sk); S._cache.pop('claude_state', None)
    pg.js("$('cl-agent').click()"); pg.wait("CUR===null&&$('ag-body')&&$('ag-body').textContent.includes('підписка Max')", 'картка «Агент»')
    pg.js("$('ag-provider').value='codex';$('ag-provider').dispatchEvent(new Event('change'))")
    pg.wait("AG.provider==='codex'&&$('ag-body').textContent.includes('Вхід виконано')", 'Codex через ChatGPT')
    assert S.active_agent() == 'codex' and 'OPENAI_API_KEY' not in S.CX.environment()
    pg.shot('codex_settings')
    pg.js("$('ag-provider').value='claude';$('ag-provider').dispatchEvent(new Event('change'))")
    pg.wait("AG.provider==='claude'&&$('ag-body').querySelector('input[value=key]')", 'знову Claude Code')
    pg.js("$('ag-body').querySelector('input[value=key]').click()"); pg.wait("$('ag-key')&&document.activeElement===$('ag-key')", 'без ключа — поле для нього'); assert S.agent_info()['auth'] == 'account', 'сам вибір без ключа нічого не змінює'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'агент, новий ключ: {bad}'; pg.shot('agent_newkey')
    pg.js("$('ag-key').value='не ключ';$('ag-save').click()"); pg.wait("$('toast').textContent.includes('sk-ant-')&&!$('ag-save').disabled", 'помилковий ключ відхилено'); assert S.agent_info()['auth'] == 'account'
    pg.js("$('ag-key').value=" + json.dumps(key) + ";$('ag-save').click()"); pg.wait("AG.auth==='key'&&!$('ag-key')&&$('ag-body').textContent.includes('…WXYZ')", 'агент через ключ'); pg.js('agKey()'); pg.wait("$('pv-form')&&$('pv-form').textContent.includes('агент і переклад')", 'ключ і ліміт — у провайдері')
    assert key not in open(S.PROV_FILE, encoding='utf-8').read() and S.claude_env()['ANTHROPIC_API_KEY'] == S.prov_key('anthropic') == key, 'ключ зашифровано, він один для агента й провайдера'
    assert key not in pg.js("JSON.stringify([PROV,PCS,AG])+document.body.innerHTML"), 'сторінка ключа не бачить'
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'agent_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Агент» без горизонтальної прокрутки'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'агент: {bad}'
    pg.js("select('T_UA')"); pg.wait("CUR==='T_UA'&&DET", 'назад до гри'); pg.js("setTab('claude')"); pg.wait("$('cl-agent')&&$('cl-agent').textContent.includes('Ключ API …WXYZ')", 'вкладка «ШІ» показує вибір')
    pg.js("setTab('settings')"); pg.wait("$('trset')&&$('trset').textContent.includes('Агент працює через: Ключ API …WXYZ')", 'налаштування гри показують вибір'); pg.shot('agent_game')
    pg.js("agOpen()"); pg.wait("$('ag-body')&&$('ag-body').querySelector('input[value=account]')", 'знову «Агент»'); pg.js("$('ag-body').querySelector('input[value=account]').click()"); pg.wait("AG.auth==='account'", 'агент через акаунт')
    assert 'ANTHROPIC_API_KEY' not in S.claude_env() and S.prov_key('anthropic') == key, 'через акаунт — без ключа, а провайдер його має'
    pg.js("agSet('key')"); pg.wait("AG.auth==='key'", 'знову ключ'); pg.js("PSEL='anthropic';provDraw();provForget(document.querySelector('#prov-body .danger'))"); pg.wait("AG.auth==='account'&&!AG.key&&$('ag-body').querySelector('input[value=account]').checked", 'забутий ключ повертає агента на акаунт')
    pg.js("select('T_UA')"); pg.wait("CUR==='T_UA'&&DET", 'гра')
    # other providers: the key is kept encrypted and never shown; the monthly limit counts every game and does not let a run start
    S.PROV_FILE = os.path.join(tempfile.mkdtemp(), 'providers.json'); gk = 'gsk_' + 'y' * 40 + 'QRST'; os.environ.pop('GROQ_API_KEY', None)
    pg.js("setTab('cost')"); pg.wait("$('provcard')&&$('provcard').textContent.includes('Окрім агента')", 'картка провайдерів')
    pg.js("provOpen(null,'groq')"); pg.wait("CUR===null&&$('provset')&&PSEL==='groq'&&$('pv-key')&&document.activeElement===$('pv-key')", 'налаштування Studio: Groq')
    # «Цей комп'ютер»: all states of Claude Code and the skill, buttons that match them
    look = lambda text, what: (pg.js("for(const b of [$('pc-body'),$('ag-body')]){b.textContent='';b._h=''}++PC_SEQ;api('/api/setup?fresh=1').then(r=>{PCS=r;pcDraw()})"), pg.wait(f"$('ag-body').textContent.includes({json.dumps(text)})", what))
    look('підписка Max', 'Claude Code готовий'); pg.wait("$('pc-body').textContent.includes('Відеокарт')", 'Ollama в картці комп\'ютера')
    pc.update(signed=False); sk.update(state='other', at='D:\\інша'); look('Лишилося увійти', 'пропонує увійти'); assert pg.js("$('ag-body').textContent.includes('Перемкнути на цю копію')"), 'інша копія скіла'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'цей комп\'ютер: {bad}'
    pc.update(path='', signed=None); look('Встановити', 'пропонує встановити Claude Code')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.js("$('pcset').scrollIntoView()"); pg.shot(f'computer_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Цей комп\'ютер» без горизонтальної прокрутки'
    pc.update(path='c', signed=True); sk.update(state='ok')
    pg.js("APPI={...APPI,installed:true,update:{version:'9.0',notes:'- нове',size:9e7}};showUpdate()"); pg.wait("$('m-text').classList.contains('on')&&$('t-body').textContent.includes('Оновити зараз (90 МБ)')", 'оновлення встановленої копії')
    pg.js("updNow(document.querySelector('#t-body .primary'))"); pg.wait("$('upd-st').textContent.includes('через git')", 'помилку оновлення видно'); pg.shot('update'); pg.js("closeM('m-text');APPI.installed=false;APPI.update=null")
    pg.js("APPI.first=true;firstRun()"); pg.wait("document.querySelector('#main h1')&&document.querySelector('#main h1').textContent.includes('Вітаємо')", 'перший запуск'); pg.shot('welcome'); pg.js("APPI.first=false;provOpen(null,'groq')"); pg.wait("$('pv-key')&&document.activeElement===$('pv-key')", 'знову Groq')
    assert pg.js("!document.querySelector('.pcard.on')&&!!document.querySelector('.verrow button[aria-label^=\"Налаштування\"]')"), 'шестерня біля версії, проєкт не відкритий' 
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'settings_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Налаштування» без горизонтальної прокрутки' 
    bad = json.loads(pg.js(A11Y)); assert not bad, f'провайдери: {bad}'
    # a refused key says why and stays; an accepted one opens the rest; every field is saved by itself, nothing is lost on the way to another provider
    pv_models, pv_bal = S.PV.models, S.PV.balance; S.PV.balance = lambda n, k: None
    def refuse(*a): raise ValueError('Провайдер не прийняв ключ')
    S.PV.models = refuse; pg.js("$('pv-check').click()"); pg.wait("$('pv-state').textContent.includes('Вставте ключ')", 'без ключа')
    pg.js(f"$('pv-key').value='{gk}';$('pv-check').click()"); pg.wait("$('pv-state').textContent.includes('не прийняв')&&!$('pv-key')&&$('pv-form').textContent.includes('…QRST')", 'відмова провайдера'); pg.shot('prov_refused')
    S.PV.models = lambda n, k=None, url=None: (['llama-x', 'llama-y'], {}); pg.js("$('pv-check').click()"); pg.wait("$('pv-state').textContent.includes('Моделей: 2')&&$('pv-model').value==='llama-x'", 'підключено')
    pg.js("for(const[i,v]of[['pv-pin','0,5'],['pv-pout','1'],['pv-bu','1']]){$(i).value=v;$(i).dispatchEvent(new Event('change'))}window.KEPT=$('pv-bt')"); pg.wait("PROV.providers.find(p=>p.name==='groq').budget_usd===1&&document.querySelector('[data-pv=groq]').textContent.includes('з $1')", 'поля збережено самі')
    assert pg.js("KEPT===$('pv-bt')"), 'збереження не перемальовує форми'
    pg.js("$('pv-bu').value='багато';$('pv-bu').dispatchEvent(new Event('change'))"); pg.wait("$('pv-bu').getAttribute('aria-invalid')==='true'&&$('pv-state').textContent.includes('не число')", 'хибне число'); assert S.prov_cfg('groq')['budget_usd'] == 1.0
    pg.js("$('pv-bu').value='1';$('pv-bu').dispatchEvent(new Event('change'))"); pg.wait("!$('pv-bu').hasAttribute('aria-invalid')", 'виправлено')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.js("$('provset').scrollIntoView()"); pg.shot(f'prov_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: провайдери без горизонтальної прокрутки'
    bad = json.loads(pg.js(A11Y)); assert not bad, f'форма провайдера: {bad}'
    pg.js("document.querySelector('[data-pv=openai]').click()"); pg.wait("PSEL==='openai'&&document.querySelectorAll('.provform').length===1", 'відкрито інший рядок'); pg.js("document.querySelector('[data-pv=openai]').click()"); assert pg.js("PSEL===null&&!$('pv-form')"), 'рядок згорнуто'
    S.PV.models, S.PV.balance = pv_models, pv_bal
    assert gk not in open(S.PROV_FILE, encoding='utf-8').read() and S.prov_key('groq') == gk, 'ключ Groq зашифровано'
    assert gk not in pg.js("JSON.stringify(PROV)+document.body.innerHTML"), 'сторінка ключа Groq не бачить'
    g = S.prov_cfg('groq'); assert (g['model'], g['budget_usd'], g['price_in']) == ('llama-x', 1.0, 0.5), g
    # who works here: the name that signs edits and spending (edits/<id>.jsonl, usage/<id>.jsonl)
    pg.js("setSec('general')"); pg.wait("$('me-name')&&$('me-name').placeholder!==\"Ім'я\"", 'розділ «Загальні»')
    S.PL.APPDATA = tempfile.mkdtemp(); pg.js("$('me-name').value='  Олена   Ткач ';meSave($('me-save'))")
    pg.wait("$('me-name').value==='Олена Ткач'&&$('me-note').textContent===''", "ім'я збережено")
    assert S.PL.me() == {'name': 'Олена Ткач', 'id': 'олена-ткач'}, S.PL.me()
    pg.js("setSec('projects')"); pg.wait("$('bkcard')&&$('bkcard').textContent.includes('Обрати теку')", 'картка «Резервні копії в хмару»')
    bk = tempfile.mkdtemp(); S._picked.add(os.path.normcase(os.path.abspath(bk))); pg.js(f"api('/api/backup/set',{{path:{json.dumps(bk)}}}).then(backupCard)")
    pg.wait("$('bkcard').textContent.includes('Остання копія')&&$('bkcard').textContent.includes('Зробити зараз')", 'резервну копію зроблено', 30); pg.shot('backup')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'резервні копії: {bad}'
    assert any(x.startswith('T_UA.') for x in os.listdir(os.path.join(bk, 'ЇҐЄ Studio — резервні копії'))), 'тека проєкту з ідентифікатором'
    pg.js("api('/api/backup/set',{off:true})")
    # every section of the settings, switches, search and keys; the real Run key and folders of Windows are not touched
    run = ['']; S.PC.autostart = lambda: run[0]; S.PC.autostart_set = lambda c: run.__setitem__(0, c)
    for k in ('general', 'look', 'notify', 'projects', 'keys', 'about'):
        pg.js(f"setSec('{k}')"); time.sleep(0.3)
        for w in (1024, 1440):
            pg.size(w); time.sleep(0.15); pg.shot(f'set_{k}_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{k}, {w}px: без горизонтальної прокрутки'
        bad = json.loads(pg.js(A11Y)); assert not bad, f'налаштування «{k}»: {bad}'
    pg.js("setSec('general')"); pg.wait("$('pf-autostart')&&!$('pf-autostart').disabled", 'стан автозапуску'); pg.js("$('pf-autostart').click()"); pg.wait("SI.autostart", 'автозапуск увімкнено')
    assert run[0] == S.PC.start_command(S.ROOT), run
    pg.js("setSec('look')"); pg.js("$('pf-motion').click();$('pf-term_font').value='16';$('pf-term_font').onchange()"); pg.wait("SI.prefs.motion===false&&SI.prefs.term_font===16", 'вигляд збережено')
    assert pg.js("document.documentElement.classList.contains('still')") and S.prefs()['term_font'] == 16 and pg.js("$('pf-zoom').disabled&&$('pf-glass').disabled"), 'поза власним вікном масштаб і прозорість недоступні'
    pg.js("$('set-q').value='заснути';setFind()"); assert pg.js("$('set-nav').children.length") == 1, 'пошук'; pg.js("$('set-nav').firstChild.click()"); pg.wait("SEC==='general'&&document.activeElement===$('pf-awake')", 'пошук веде до перемикача')
    pg.js("$('heart').click()"); pg.wait("SEC==='about'&&document.querySelector('#setpage a[href*=\"send.monobank.ua\"]')&&document.querySelector('#setpage a[href*=\"twitch.tv\"]')", 'підтримка автора'); time.sleep(.3); pg.shot('support')
    pg.js("setSec('about')"); time.sleep(0.2); pg.js("prefReset([...document.querySelectorAll('#set-body button')].pop())"); pg.wait("PF.motion===true&&!document.documentElement.classList.contains('still')", 'типові налаштування'); assert run[0], 'скидання не чіпає автозапуску'
    pg.js("window.SAID=[];noticeShow=(a,b)=>SAID.push(a+': '+b);document.hasFocus=()=>false;notice({kind:'ai',id:'x',title:'Гра',text:'чекає'});PF.n_ai=false;notice({kind:'ai',id:'x',title:'Гра',text:'ще'});PF.n_ai=true;delete document.hasFocus")
    assert pg.js("SAID.join('|')") == 'Гра: чекає', 'вимкнене сповіщення не показується'
    pg.js("dispatchKey=()=>document.dispatchEvent(new KeyboardEvent('keydown',{ctrlKey:true,code:'Comma',key:',',bubbles:true}));dispatchKey()"); pg.wait("CUR==='T_UA'&&DET", 'Ctrl+, повертає до гри')
    pg.js("dispatchKey()"); pg.wait("$('setpage')&&CUR===null", 'Ctrl+, відкриває налаштування')
    # the sidebar hides and comes back; focus mode leaves only the open tab, the text being typed stays
    pg.js("dispatchKey()"); pg.wait("CUR==='T_UA'&&DET", 'назад до гри'); pg.js("setTab('editor')"); pg.wait("$('eduk')", 'редактор')
    press = lambda code, ctrl='false': pg.js(f"document.dispatchEvent(new KeyboardEvent('keydown',{{ctrlKey:{ctrl},code:'{code}',key:'{code}',bubbles:true}}))")
    vis = lambda q: pg.js(f"!!document.querySelector('{q}').getClientRects().length")
    assert vis('aside') and not vis('.sideshow') and not vis('.focusbar'), 'звичайний вигляд'
    for w in (1024, 1440):
        pg.size(w); press('KeyB', 'true'); pg.wait("SI.prefs.side===false", 'панель сховано й запам\'ятовано'); assert vis('.sideshow') and vis('#gear') and not vis('#side') and not vis('.sidehide') and pg.js("document.querySelector('aside').offsetWidth") == 48, 'у смужці — «Розгорнути» й налаштування'; time.sleep(0.2); pg.shot(f'noside_{w}')
        assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1&&$("main").clientWidth>innerWidth-70'), f'{w}px: вкладка на всю ширину'
        bad = json.loads(pg.js(A11Y)); assert not bad, f'без панелі: {bad}'
        pg.js("document.querySelector('.sideshow').click()"); pg.wait("SI.prefs.side===true", 'панель повернуто'); assert vis('#side') and vis('#gear') and not vis('.sideshow')
        pg.js("$('eduk').value+=' ще'"); draft = pg.js("$('eduk').value"); press('F11'); time.sleep(0.3)
        assert vis('.focusbar') and not vis('aside') and not vis('.toolbar') and not vis('.hero') and pg.js("$('eduk').value") == draft, 'фокус: лише редактор, набране на місці'
        pg.shot(f'focus_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1&&$("main").scrollHeight<=$("main").clientHeight+1'), f'{w}px: фокус без прокрутки сторінки'
        bad = json.loads(pg.js(A11Y)); assert not bad, f'фокус: {bad}'
        pg.js("$('focus-out').click()"); assert vis('aside') and vis('.toolbar') and not pg.js('FOCUS'), 'вихід з фокусу'; pg.js("edCancel()")
    press('F11'); assert pg.js('FOCUS'); pg.js("openGlobal(false,'look')"); pg.wait("$('setpage')&&!FOCUS", 'налаштування виходять з фокусу')
    # the provider told 14 models: all of them are in the list, not only those that look like the chosen one
    raw = S.prov_raw(); raw['groq']['models'] = [f'llama-{i}' for i in range(14)]; S.PL.save(S.PROV_FILE, raw)
    pg.js("provOpen(null,'groq')"); pg.wait("$('pv-model')&&$('pv-model').tagName==='SELECT'&&$('pv-model').options.length===16&&$('pv-model').value==='llama-x'", 'усі 14 моделей у списку')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'список моделей: {bad}'
    pg.js("$('pv-model').value='__other__';$('pv-model').dispatchEvent(new Event('change'))"); pg.wait("$('pv-model').tagName==='INPUT'&&document.activeElement===$('pv-model')", '«Інша модель…» — поле')
    ul = os.path.join(d, 'llm_usage.jsonl'); ul_was = open(ul, encoding='utf-8').read() if os.path.exists(ul) else None
    with open(ul, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'t': round(time.time()), 'by': 'groq', 'model': 'llama-x', 'kind': 'batch', 'lines': 10, 'words': 50, 'in': 9000, 'out': 900,
                            'sec': 3, 'wh': 0, 'usd': 1.5, 'rl': {'remaining-requests': '13', 'remaining-tokens': '4000'}}) + '\n')
    pg.js("select('T_UA')"); pg.wait("CUR==='T_UA'&&DET", 'назад до гри'); pg.js("setTab('cost')")
    pg.wait("$('provcard').textContent.includes('$1,50 з $1,00')&&$('provcard').textContent.includes('13 запитів')&&$('provcard').querySelector('.bar i.over')", 'витрати й ліміт у картці')
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'providers_card_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: «Витрати» без горизонтальної прокрутки'
    S.local_set({'id': 'T_UA', 'mode': 'local', 'provider': 'groq'})
    try: S.local_start({'id': 'T_UA'}); assert False, 'ліміт вичерпано, а переклад почався'
    except ValueError as e: assert 'вичерпано' in str(e), e
    pg.js("setTab('overview')"); pg.wait("DET.local&&DET.local.provider==='groq'", 'проєкт перекладає Groq')
    pg.js("$('page').insertAdjacentHTML('afterbegin',localCard(DET,0.5))")  # the test game is translated: the card shows only while there is work
    pg.wait("$('loccard')&&$('loccard').textContent.includes('вичерпано')&&$('lprov').value==='groq'&&$('lmodel').value==='llama-x'", 'картка перекладача: Groq, ліміт')
    pg.js("$('loccard').querySelector('details').open=true"); pg.shot('translator_card'); bad = json.loads(pg.js(A11Y)); assert not bad, f'картка перекладача: {bad}'
    pg.js("setTab('settings')"); pg.wait("$('sprov')&&$('sprov').value==='groq'&&$('smodel').value==='llama-x'&&$('trset').textContent.includes('вичерпано')", '«Налаштування»: Groq, модель, ліміт')
    pg.shot('settings_groq'); bad = json.loads(pg.js(A11Y)); assert not bad, f'налаштування: {bad}'
    assert pg.js("document.querySelectorAll('#trset input[name=trmode]').length===3&&document.querySelector('#trset input[value=local]').checked&&!document.querySelector('#trset table')"), 'три варіанти списком, без таблиці'
    pg.wait("[...document.querySelectorAll('#trset .trchip')].every(c=>/≈ \\$\\d|після аналізу/.test(c.textContent))", 'ціна біля кожного варіанта')
    pg.js("document.querySelector('#trset input[value=claude]').click()"); pg.wait("DET.local.mode==='claude'&&$('sprov').disabled&&document.querySelector('#trset input[value=claude]').checked", 'режим ШІ з «Налаштувань»')
    pg.js("document.querySelector('#trset input[value=mixed]').click()"); pg.wait("DET.local.mode==='mixed'&&!$('sprov').disabled&&!$('smodel').disabled", 'з «ШІ» назад: поля доступні')
    pg.js("document.querySelector('#trset input[value=claude]').click()"); pg.wait("DET.local.mode==='claude'&&$('sprov').disabled", 'знову «ШІ»')
    # the same with Ollama, whose list of models comes from Ollama itself
    S.local_set({'id': 'T_UA', 'mode': 'claude', 'provider': 'ollama'}); pg.js("LOC=null;setTab('overview')"); pg.wait("DET.local&&DET.local.provider==='ollama'", 'Ollama')
    pg.js("setTab('settings')"); pg.wait("document.querySelector('#trset input[value=claude]')&&document.querySelector('#trset input[value=claude]').checked", 'ШІ з Ollama')
    pg.js("document.querySelector('#trset input[value=mixed]').click()"); pg.wait("DET.local.mode==='mixed'&&!$('sprov').disabled", 'Ollama: провайдер доступний')
    pg.wait("$('smodel').disabled&&$('trset').textContent.includes('Перевірити ще раз')", 'Ollama без моделей: поле неактивне, є «Перевірити ще раз»')
    was = Ollama.have; Ollama.have = ['fake:1b']; time.sleep(3.2)  # Ollama got a model after Studio asked: switching back asks again
    pg.js("document.querySelector('#trset input[value=claude]').click()"); pg.wait("DET.local.mode==='claude'", 'ШІ')
    pg.js("document.querySelector('#trset input[value=mixed]').click()"); pg.wait("DET.local.mode==='mixed'&&!$('sprov').disabled&&!$('smodel').disabled&&$('smodel').value==='fake:1b'", 'з «ШІ» назад: модель Ollama доступна')
    pg.shot('trset_ollama_mixed'); Ollama.have = was
    S.local_set({'id': 'T_UA', 'mode': 'claude', 'provider': 'ollama'}); pg.js("LOC=null")
    for w in (1024, 1440):
        pg.size(w); time.sleep(0.2); pg.shot(f'trset_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: картка перекладача без горизонтальної прокрутки' 
    # «Що нового»: CHANGELOG.md as markdown, the three newest versions unfolded, the rest folded
    pg.js("showMd('Що нового',APPI.changelog)"); pg.wait("$('m-text').classList.contains('on')&&$('t-body').querySelector('details')", 'що нового')
    assert pg.js("[...$('t-body').querySelectorAll('details')].map(x=>x.open).join()").startswith('true,true,true,false'), 'розгорнуто три останні версії'
    assert pg.js("!/^##|\\*\\*|^- /m.test($('t-body').innerText)&&$('t-body').querySelectorAll('li').length>10&&T_RAW===APPI.changelog"), 'markdown без сирих знаків, копіюється як є'
    pg.shot('changelog'); bad = json.loads(pg.js(A11Y)); assert not bad, f'що нового: {bad}'; pg.js("closeM('m-text')")
    # «Новий проєкт»: who translates is chosen right away; without a key the project opens on «Налаштування»
    pg.js("openNew()"); pg.wait("$('m-new').classList.contains('on')&&$('g-prov').options.length>5", 'вибір перекладача в новому проєкті')
    pg.js("$('g-mode').value='local';$('g-prov').value='openai';newTr()"); pg.wait("$('g-provw').style.visibility===''&&$('g-hint').textContent.includes('налаштування Studio')", 'підказка про ключ')
    pg.shot('new_project'); bad = json.loads(pg.js(A11Y)); assert not bad, f'новий проєкт: {bad}'; pg.js("closeM('m-new')")
    # a game outside Steam: the name is guessed and can be corrected, the project folder follows it; a cover is never required
    odd = os.path.join(os.path.dirname(d), 'other', 'my_game_v1.2'); os.makedirs(odd); jpg = os.path.join(odd, 'c.png'); pf, pi = S.pick_folder, S.pick_image
    with open(jpg, 'wb') as f: f.write(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='))
    S.pick_folder = lambda *a: odd; S.pick_image = lambda: (S._picked.add(os.path.normcase(jpg)), {'path': jpg, 'name': 'c.png'})[1]
    try:
        pg.js("openNew()"); pg.wait("$('m-new').classList.contains('on')&&$('g-title').disabled&&$('g-create').disabled", 'нічого не обрано'); pg.js("pickFolder([...document.querySelectorAll('#m-new button')].find(b=>b.textContent.includes('Обрати теку')))")
        pg.wait("$('g-title').value==='my game'&&$('g-name').value==='MyGame'&&!$('g-create').disabled", 'назва з теки'); pg.js("$('g-title').value='Моя гра 2';newTitle()"); assert pg.js("$('g-name').value") == '2', 'латиниця з назви'
        pg.js("$('g-title').value=' ';newTitle()"); assert pg.js("$('g-create').disabled"), 'без назви не створюється'; pg.js("$('g-title').value='Лісова гра';newTitle()"); assert pg.js("$('g-name').value") == 'MyGameV12', 'кирилична назва: тека проєкту — з теки гри'
        pg.js("[...document.querySelectorAll('#g-cov button')][0].click()"); pg.wait("document.querySelector('#g-cov img')&&document.querySelector('#g-cov img').naturalWidth===1", 'обкладинку видно')
        for w in (1024, 1440): pg.size(w); time.sleep(.2); pg.shot(f'new_folder_{w}'); assert pg.js("$('m-new').querySelector('.dlg').scrollWidth<=$('m-new').querySelector('.dlg').clientWidth+1"), f'новий проєкт на {w}px'
        bad = json.loads(pg.js(A11Y)); assert not bad, bad; pg.js("COV=null;newCov();$('g-create').click()"); pg.wait("CUR==='MyGameV12_UA'&&DET&&DET.project.title==='Лісова гра'&&!DET.images.own&&document.querySelector('.pcard.on .thumb.ltr')", 'створено без обкладинки: літери', 25)
        pg.js("setTab('settings')"); pg.wait("$('gm-title')", 'назва в налаштуваннях'); pg.js("[...document.querySelectorAll('#page button')].find(b=>b.textContent.trim()==='Обкладинка…').click()"); pg.wait("DET.images.own&&document.querySelector('.pcard.on img.thumb')&&$('gm-title')", 'обкладинку додано')
        pg.js("(()=>{const i=$('gm-title');i.value='Ліс';i.onchange()})()"); pg.wait("DET.project.title==='Ліс'&&document.querySelector('.pcard.on .pname').textContent==='Ліс'&&$('gm-title')", 'назву змінено'); time.sleep(.3); pg.shot('game_settings')
        bad = json.loads(pg.js(A11Y)); assert not bad, bad; pg.js("[...document.querySelectorAll('#page button')].find(b=>b.textContent.trim()==='Прибрати свою').click()"); pg.wait("!DET.images.own&&$('gm-title')", 'обкладинку прибрано')
    finally: S.pick_folder, S.pick_image = pf, pi
    shutil.rmtree(S.project_path('MyGameV12_UA')); pg.js("(async()=>{await loadProjects(false,true);await select('T_UA')})()"); pg.wait("CUR==='T_UA'&&DET&&DET.project.id==='T_UA'", 'назад до гри')
    np = S.project_path(S.create({'game_path': d, 'name': 'Zz', 'title': 'Zz', 'translator': 'local', 'provider': 'openai'}))
    assert S.load_project(os.path.basename(np)).get('llm_provider') == 'openai' and S.jload(os.path.join(np, S.PL.LOCAL))['translator'] == 'local' and 'translator' not in S.jload(os.path.join(np, 'project.json')), 'перекладач нового проєкту'
    shutil.rmtree(np)
    S.local_set({'id': 'T_UA', 'mode': 'claude', 'provider': 'ollama'})
    if ul_was is None: os.remove(ul)
    else: open(ul, 'w', encoding='utf-8').write(ul_was)
    os.remove(sj); pg.js("setTab('overview')"); pg.wait("DET.next===null", 'сесію почато')

    # «Передати проєкт» -> «Отриманий проєкт»
    pg.js("setTab('overview')"); r = S.export_project({'id': 'T_UA', 'show': False}); S._picked.add(os.path.normcase(r['path']))
    item = {'path': r['path'], 'name': 'a.zip', 'size': r['size'], 'dir': False, 'auto': False, 'project': S.project_zip(r['path'])}
    pg.js(f'openImport();IMP=[{json.dumps(item)}];renderImp()'); pg.shot('receive')
    assert pg.js('$("imp-go").textContent.includes("Відкрити проєкт")&&!$("imp-go").disabled'), 'архів проєкту розпізнано'
    pg.js('impGo($("imp-go"))'); pg.wait("CUR==='T2_UA'&&DET&&DET.received&&$('page').textContent.includes('передав інший перекладач')", 'отриманий проєкт відкрито')
    pg.shot('received')
    pg.js("select('T_UA')"); pg.wait("DET&&DET.project.id==='T_UA'", 'назад')
    assert pg.js("PROJECTS[0].id") != 'T_UA', 'T_UA не перший у списку'  # else the next check proves nothing
    pg.cmd('Page.reload'); time.sleep(0.5); pg.wait("typeof CUR!=='undefined'&&CUR==='T_UA'&&DET&&DET.project.id==='T_UA'", 'після перезапуску відкрито останній проєкт, а не перший')

    # keyboard: the list of lines is one Tab stop, arrows move and keep the cursor there, Enter goes to the translation
    pg.js("setTab('overview');setTab('editor')"); pg.wait("ED.row&&ED.rows.length===4&&document.activeElement===$('eduk')", 'редактор для клавіатури')
    pg.js("$('edlist').focus()"); was = pg.js('ED.sel'); pg.key('ArrowDown', 40); pg.wait(f"ED.sel!=={json.dumps(was)}&&ED.row.id===ED.sel&&!ED.kb", 'стрілка вниз у списку')
    assert pg.js("document.activeElement===$('edlist')&&document.getElementById($('edlist').getAttribute('aria-activedescendant')).dataset.k===ED.sel"), 'курсор лишився у списку'
    pg.key('Enter', 13); assert pg.js("document.activeElement===$('eduk')"), 'Enter — до перекладу'

    # everything is translated: the choice is still there, without a start button
    pg.js("setTab('overview')"); pg.wait("$('lmode')&&!$('locgo')", 'у перекладеній грі є вибір, а запуску немає'); pg.shot('local_fin')
    pg.js("setTab('claude')"); pg.wait("$('clloc')&&CL", 'вкладка «ШІ»'); assert pg.js("!$('loccard')"), 'моделі нема що робити — смужки немає'

    # a local model: choose it, prepare the parts, translate, stop-safe progress, add to the translation (a made-up Ollama)
    tr_was = open(tr, encoding='utf-8').read(); ov = os.path.join(d, S.PL.EDITS); os.replace(ov, ov + '.off'); put(tr, {'a': 'Один\r\nДва'})  # the editor's edits would win over the model's lines
    pg.js("setTab('strings');LOC=null;setTab('overview');refreshDetails()"); pg.wait("$('lmode')", 'картка «Хто перекладає»')
    pg.wait("PROV&&[...$('lmode').options].some(o=>o.value==='mixed:ollama')", 'провайдери в «Перекладає»')
    t = pg.js("[...$('lmode').options].map(o=>o.text).join('|')")
    assert 'Ollama' in t.split('|') and 'Агент + Ollama' in t and 'Налаштувати…' in t and 'Локально' not in t, f'«Перекладає» називає провайдерів: {t}'
    pg.js("$('lmode').value='local:ollama';$('lmode').dispatchEvent(new Event('change'))")
    pg.wait("$('locgo')&&$('lmode').value==='local:ollama'&&!$('loccard')", 'з «Огляду» — перехід до запуску'); pg.shot('local_tile'); pg.js("$('locgo').click()")
    pg.wait("TAB==='claude'&&$('loccard')&&$('loccard').textContent.includes('Завантажити модель')", 'моделі ще немає'); pg.shot('local_none')
    pg.js("[...document.querySelectorAll('#loccard button')].find(b=>b.textContent.includes('Завантажити')).click()")
    pg.wait("$('loccard')&&$('loccard').textContent.includes('1.0 з 4.0 ГБ · 25%')", 'прогрес завантаження'); pg.shot('local_pull')
    pg.wait("$('lmodel')&&$('lmodel').value==='fake:1b'&&$('loccard').textContent.includes('Почати переклад')", 'модель з Ollama'); pg.shot('local_ready')
    pg.js("$('loccard').querySelector('details').open=true"); pg.js('poll()'); time.sleep(0.5); assert pg.js("$('loccard').querySelector('details').open"), 'оновлення не згортає смужки'
    for w in (1024, 1440): pg.size(w); time.sleep(0.2); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1&&$("main").scrollHeight<=$("main").clientHeight+1'), f'{w}px: смужка вміщується'; assert pg.js("!$('ch-stage').getClientRects().length"), f'{w}px: порожня панель етапу не займає місця'; pg.shot(f'local_open_{w}')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'картка: {bad}'
    pg.js("[...document.querySelectorAll('#loccard button')].find(b=>b.textContent.includes('Почати')).click()")
    pg.wait("$('loccard').textContent.includes('нагріта до 88')", 'застереження перед початком'); pg.shot('local_ask')
    pg.js("[...document.querySelectorAll('#loccard button')].find(b=>b.textContent.includes('Усе одно')).click()")
    pg.wait("DET.local.total===3&&DET.local.running&&$('loccard').textContent.includes('з 3 рядків')&&$('loccard').textContent.includes('Зупинити')&&(a=>{DET.activity={};const h=clTabHTML();DET.activity=a;return h.includes('перекладає модель: ')})(DET.activity)", 'переклад почався: хід видно у вкладці «ШІ»'); pg.shot('local_run'); pg.js('poll()'); pg.wait("$('aistat').textContent.includes('41 °C · 97% · 10,3 з 12 ГБ')", 'стан відеокарти внизу')
    bad = json.loads(pg.js(A11Y)); assert not bad, f'стан відеокарти: {bad}'; pg.shot('gpu')
    pg.js('refreshDetails()')
    S.RUNS['T_UA']['proc'].wait(60); assert Ollama.freed >= 1, 'відеопам\'ять звільнено після роботи'; pg.js('poll()'); pg.wait("!GPU&&!$('aistat').textContent.includes('°C')", 'відеокарта вільна — рядка немає')
    pg.wait("DET.local.done===2&&!DET.local.running||(refreshDetails(),0)", 'переклад закінчився', 60); pg.js('locDraw()'); pg.shot('local_done')
    assert pg.js("$('loccard').textContent.includes('не подолала: 1')"), 'зламаний рядок видно'
    pg.js("[...document.querySelectorAll('#loccard button')].find(b=>b.textContent.includes('Додати')).click()"); pg.wait("DET.local.merged", 'додано в переклад', 30)
    with open(tr, encoding='utf-8') as f: x = json.load(f); assert x['b'] == 'Переклад' and 'v' not in x and x['a'] == 'Один\r\nДва', x
    # the editor: one line through the AI goes into the field, unsaved; the rest of the translation can be started from here too
    pg.js("ED=edNew();setTab('editor')"); pg.wait("$('edinfo').textContent.includes('Продовжити: Ollama')&&$('edinfo').textContent.includes('Перекласти все з ШІ')", 'запуск перекладу з редактора: провайдер і агент')
    pg.shot('editor_todo'); bad = json.loads(pg.js(A11Y)); assert not bad, f'банер перекладу: {bad}'
    assert pg.js("todoPrompt(3).includes('рядків без українського тексту')&&todoPrompt(3).includes('--missing')&&todoPrompt(3).includes('не чіпай')"), 'запит агентові'
    pg.js("setTab('strings')"); pg.wait("$('page').textContent.includes('Перекласти все з ШІ')", '«Прогрес»: той самий банер'); pg.shot('strings_todo')
    pg.js("setTab('editor')"); pg.wait("$('edinfo')&&$('edinfo').textContent.includes('Перекласти все з ШІ')", 'назад у редактор')
    pg.js("edOpen('b')"); pg.wait("ED.row&&ED.row.id==='b'&&$('eduk')", 'рядок b')
    ai = "[...document.querySelectorAll('.ep-act button')].find(b=>b.textContent.includes('Локальна'))"
    pg.js(ai + ".click()"); pg.wait("$('eduk').value==='Один рядок'&&edDirty()", 'переклад рядка з ШІ'); pg.shot('editor_ai')
    with open(tr, encoding='utf-8') as f: assert json.load(f)['b'] == 'Переклад', 'ШІ нічого не зберігає сам'
    for w in (1024, 1440): pg.size(w); time.sleep(0.2); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: редактор вміщується'
    pg.js("[...document.querySelectorAll('#edmsg button')].find(b=>b.textContent.includes('Повернути')).click()"); pg.wait('!edDirty()', '«Повернути, що було»')
    assert pg.js("!document.querySelector('.toolbar').textContent.includes('Команда для')"), 'зайвої кнопки немає'
    pg.js("setTab('overview')")
    with open(tr, 'w', encoding='utf-8') as f: f.write(tr_was)
    os.replace(ov + '.off', ov)

    # «Витрати»: what the local model took
    pg.js("setTab('cost')"); pg.wait("$('use')&&$('use').textContent.includes('на цьому комп')&&$('use').querySelectorAll('tr').length===3", 'витрати локальної моделі')
    pg.js("DET.local.mode='mixed';runEst()"); pg.wait("$('est').textContent.includes('РАЗОМ')", 'прогноз', 60); pg.shot('cost_local')
    for w in (1024, 1440): pg.size(w); time.sleep(0.2); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: витрати вміщуються'

    # an added translation nobody has used can be taken back
    os.makedirs(os.path.join(d, 'import', 'Чужий')); put(os.path.join(d, 'import', 'import.json'), [{'name': 'Чужий', 'files': ['a.rar'], 'size': 1, 'author': '', 'url': '', 'added': 'x'}])
    binned = []; was_bin = S.to_bin; S.to_bin = lambda f: (binned.append(os.path.basename(f)), shutil.rmtree(f))
    pg.js("setTab('overview');refreshDetails()"); pg.wait("document.querySelector('button[data-n=\"Чужий\"]')", 'кнопка «Прибрати»'); pg.js("document.querySelector('button[data-n=\"Чужий\"]').click()")
    pg.wait("!DET.import&&!document.querySelector('button[data-n]')", 'готовий переклад прибрано'); assert binned == ['Чужий'] and not os.path.exists(os.path.join(d, 'import')), binned
    S.to_bin = was_bin

    # dialogs: focus goes in, the page behind is inert, Esc closes and focus comes back
    pg.js("setTab('overview');document.querySelector('.side-top button').focus();openNew()"); pg.wait("$('m-new').classList.contains('on')", 'діалог')
    assert pg.js("$('m-new').contains(document.activeElement)&&document.querySelector('.wrap').inert"), 'фокус у діалозі'
    pg.key('Escape', 27); assert pg.js("!document.querySelector('.modal.on')&&!document.querySelector('.wrap').inert&&document.activeElement===document.querySelector('.side-top button')"), 'фокус повернувся'

    # everything clickable is reachable from the keyboard, has a name, and no text is smaller than 11 px
    for t in ('overview', 'strings', 'check', 'cost', 'release', 'claude', 'editor'):
        pg.js(f"setTab('{t}')"); time.sleep(0.4); bad = json.loads(pg.js(A11Y)); assert not bad, f'{t}: {bad}'

    for t in ('overview', 'strings', 'check', 'cost', 'release', 'claude', 'editor'):
        pg.js(f"setTab('{t}')"); time.sleep(0.6); pg.shot(t)
    assert not pg.errors, 'помилки на сторінці: ' + '; '.join(pg.errors)


class FakeClaude:
    by, model, tin, tokens, seconds, wh, usd = 'claude', 'Claude', 10, 5, 1, 0, 0.01
    def ask(self, messages, keys=None, temperature=0):
        rows = [json.loads(x) for x in messages[-1]['content'].split('# Рядки\n')[1].splitlines()]
        return json.dumps({'issues': [{'n': r['n'], 'type': 'зміст', 'why': 'Наказ до гурту', 'fix': 'Вбийте їх'} for r in rows if r['uk'] == 'Убити їх']})


class Ollama(BaseHTTPRequestHandler):
    """Enough of Ollama for translate_llm.py: one model, every line becomes «Переклад» (so «Value {0}» stays broken)."""
    def log_message(self, *a): pass
    def answer(self, x):
        b = json.dumps(x).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    have, trouble, freed = [], ['відеокарта вже нагріта до 88 °C'], 0
    def do_GET(self): self.answer({'models': [{'name': x} for x in self.have]})
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length']))); time.sleep(0.5)
        if self.path == '/api/generate': Ollama.freed += 1; return self.answer({})
        if self.path == '/api/pull':
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"status":"x","total":4000000000,"completed":1000000000}\n'); self.wfile.flush()
            time.sleep(4); Ollama.have = ['fake:1b']; self.wfile.write(b'{"status":"success"}\n'); return
        rows = [json.loads(r) for r in q['messages'][-1]['content'].split('# Перекласти\n')[1].split('\n\n')[0].splitlines()]
        if len(rows) == 1 and '{' not in rows[0]['en']: return self.answer({'message': {'content': '{"1": "Один рядок"}'}})
        self.answer({'message': {'content': json.dumps({r['n']: {'en': r['en'], 'uk': 'Переклад'} for r in rows})}})


TALK = '''Готово. Ось що вийшло:

1. Глосарій — **128 термінів**
2. Персонажі — `characters.md`

| Термін | Переклад | Де |
|---|---|---|
| Checkpoint | контрольна точка | інтерфейс |
| Stamina | витривалість | бій |

```
python -I tools/build.py --install
```
<img src=x onerror="window.hacked=1">'''


def test_build(pg, home):
    """The mod and a hotfix by buttons, without the AI."""
    sys.path.insert(0, os.path.join(ROOT, 'tools')); import make_game as MG
    d, g = MG.make(home); mod = os.path.join(g, 'Mods', 'ua.txt'); read = lambda f: open(f, encoding='utf-8').read(); assert S.save_row({'id': 'B_UA', 'k': 'b', 'uk': 'Вихід'})[0] == 200
    pg.wait("typeof loadProjects==='function'&&document.querySelector('.pcard')", 'сторінка'); pg.js("(async()=>{await loadProjects(true);select('B_UA')})()"); pg.wait("CUR==='B_UA'&&DET&&DET.mod&&$('page')&&$('page').innerText.includes('ще не в грі')", 'гра з правкою'); pg.shot('build_overview')
    click = lambda t, w='#page': pg.js(f"[...document.querySelectorAll('{w} button')].find(b=>b.textContent.trim()==={json.dumps(t)}).click()")
    open(os.path.join(d, 'slow'), 'w').close(); click('Перезібрати мод'); pg.wait("$('livebox').innerText.includes('Збираю мод')&&$('livebox').innerText.includes('збираю повільно')", 'хід збірки'); pg.shot('build_run')
    assert pg.js("(async()=>{await poll();return closeRisks().length})()") == 1, 'закриття вікна під час збірки питає'
    click('Зупинити', '#livebox'); pg.wait("!DET.mod.on&&!$('livebox').innerText.includes('Збираю')", 'зупинено'); os.remove(os.path.join(d, 'slow'))
    MG.put(d, 'fail', 'Немає шрифту'); click('Перезібрати мод'); pg.wait("$('livebox').innerText.includes('Мод не зібрано. Немає шрифту')", 'помилка'); pg.shot('build_fail'); click('Журнал', '#livebox'); pg.wait("$('m-text').classList.contains('on')&&$('t-body').innerText.includes('Немає шрифту')", 'журнал'); pg.js("closeM('m-text')")
    pg.js("document.querySelector('#livebox .iconly').click()"); pg.wait("!$('livebox').innerText.includes('Мод не зібрано')", 'повідомлення прибрано'); os.remove(os.path.join(d, 'fail'))
    click('Тестовий мод'); pg.wait("$('livebox').innerText.includes('У грі зараз тестовий мод')", 'тестовий мод'); assert read(mod).startswith('[ЇҐЄ] Play'); pg.shot('build_test'); click('Повернути переклад', '#livebox')
    pg.wait("!DET.mod.on&&!DET.mod.marked&&!DET.overview.unbuilt&&$('page').innerText.includes('можна випускати хотфікс')", 'переклад у грі'); assert read(mod) == 'Грати\nВихід'

    # the steps of a hotfix
    S.ClaudeOnce = MG.Notes; pg.js("setTab('release')"); pg.wait("$('hf-check')&&$('hf-check').innerText.includes('Зауважень немає')", 'перевірка змінених рядків')
    click('Випустити v1.1'); assert pg.js("document.activeElement.id==='hf-uk'") and not S.BUILDS['B_UA']['on'], 'без «Що нового» не випускає'
    pg.cmd('Input.insertText', text='Моє')
    deadline = time.monotonic() + 15
    while (S.jload(os.path.join(d, S.NOTES_FILE)) or {}).get('uk') != 'Моє':
        assert time.monotonic() < deadline, 'написане не збережено за 15 секунд'
        time.sleep(.1)
    pg.js("(async()=>{DET.hotfix.mine=7;RENDER.release()})()"); assert pg.js("document.activeElement.id==='hf-uk'&&document.activeElement.value==='Моє'"), 'перемальовування не забирає тексту й курсора'
    click('Написати з ШІ'); pg.wait("$('page').innerText.includes('Замінити написане?')", 'питає, чи замінити'); click('Замінити написане?'); pg.wait("$('hf-en').value==='Fixed the Exit label.'", 'текст від ШІ')
    for w in (1024, 1440):
        pg.size(w); time.sleep(.2); pg.shot(f'hotfix_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: сторінка вміщується'; bad = json.loads(pg.js(A11Y)); assert not bad, bad
    click('Випустити v1.1'); pg.wait("DET.release.packages[0].version==='1.1'&&$('page').innerText.includes('Від v1.1 змін у перекладі немає')", 'версію випущено'); pg.shot('hotfix_done')
    put(os.path.join(d, S.SH.CODE_NEW), ['tools/build.py']); pg.js('refreshDetails(true)'); pg.wait("$('livebox').innerText.includes('змінені скрипти: tools/build.py')", 'чужі скрипти'); pg.shot('build_code'); click('Довіряю', '#livebox'); pg.wait("DET.mod.can&&!$('livebox').innerText.includes('скрипти')", 'довіра')

    # long lists in their own tabs: terms the AI asks about, labels all games share, texts of a release
    import ask; put(os.path.join(d, 'session.json'), {'now': {'stage': 'translate', 't': 1, 'step': 1}, 'next': None})
    ask.terms(d, [{'en': 'Perk', 'uk': 'перк', 'alt': ['уміння', 'здібність'], 'why': 'у жанрі звично, але слово чуже'}, {'en': 'Loot', 'uk': 'здобич', 'alt': ['лут']}, {'en': 'Stamina', 'uk': 'витривалість', 'why': 'зі словника'}])
    pg.js("(async()=>{await refreshDetails(true);setTab('overview')})()"); pg.wait("$('page')&&$('page').innerText.includes('ШІ питає про терміни: 3')", 'терміни в «Огляді»'); click('Вирішити'); pg.wait("document.querySelectorAll('#glask .askt').length===3", 'терміни в «Глосарії»'); pg.shot('ask_terms')
    pg.size(1024); time.sleep(.2); assert pg.js("$('glq').closest('.edbar').offsetHeight<40"), '1024px: кнопки глосарія в один рядок'; pg.shot('ask_terms_1024'); bad = json.loads(pg.js(A11Y)); assert not bad, bad; pg.size(1440)
    click('уміння', '#glask'); pg.wait("document.querySelectorAll('#glask .askt').length===2&&$('glbody').innerText.includes('уміння')", 'варіант вибрано'); assert pg.js("!!document.activeElement.closest('#glask')"), 'фокус лишається в списку'
    pg.js("document.querySelector('#glask .askt input').focus()"); pg.cmd('Input.insertText', text='трофеї'); pg.key('Enter', 13); pg.wait("$('glbody').innerText.includes('трофеї')", 'свій варіант'); click('Прийняти всі, що радить ШІ', '#glask'); pg.wait("$('glask').innerText.includes('Усі терміни вирішено')", 'усе вирішено'); pg.js("DET.activity.live=false;DET.activity.claude=null;glDraw()"); assert pg.js("$('glask').innerText.includes('Продовжити')"), 'ШІ чекає — кнопка'
    t = read(os.path.join(d, 'glossary.md')); assert '| Perk | уміння |' in t and '| Loot | трофеї |' in t and '| Stamina | витривалість |' in t, t
    os.remove(os.path.join(d, 'session.json')); keep, S.MEM.FILE = S.MEM.FILE, os.path.join(home, 'ui_memory.json'); e = os.path.join(home, 'C_UA'); os.makedirs(e)
    put(os.path.join(e, 'project.json'), {'title': 'Друга'}); put(os.path.join(e, 'units.json'), [{'key': 'x', 'en': 'Zqx mode'}]); put(os.path.join(e, 'translation_uk.json'), {'x': 'Режим зкх'}); put(os.path.join(d, 'units.json'), [{'key': 'a', 'en': 'Play'}, {'key': 'b', 'en': 'Exit'}, {'key': 'c', 'en': 'Zqx mode'}]); put(os.path.join(d, 'translation_uk.json'), {'a': 'Грати', 'b': 'Вихід', 'c': 'Режим «зкх»'})
    click('Спільні написи'); pg.wait("$('mem-go')&&$('glbody').innerText.includes('у різних іграх')", 'спільні написи'); assert pg.js("$('mem-go').disabled"); pg.shot('memory')
    pg.js("$('mem-0').focus();$('mem-0').select()"); pg.cmd('Input.insertText', text='Режим ЗКХ'); assert pg.js("!$('mem-go').disabled&&$('mem-go').textContent.endsWith(': 1')"), 'правка позначає рядок'; bad = json.loads(pg.js(A11Y)); assert not bad, bad
    pg.js("$('mem-go').click()"); pg.wait("$('glbody').innerText.includes('Нових спільних написів немає')", 'запам\'ятано'); assert S.MEM.auto(S.MEM.load(), 'ZQX MODE') == 'РЕЖИМ ЗКХ'; S.MEM.FILE = keep; shutil.rmtree(e)
    pg.js("setTab('release')"); pg.wait("$('page')&&document.querySelector('#page [aria-label=\"Написати: Telegram\"]')", 'тексти релізу'); pg.js("document.querySelector('#page [aria-label=\"Написати: Telegram\"]').click()"); pg.wait("$('m-gltext').classList.contains('on')&&document.activeElement.id==='gl-text'", 'вікно тексту')
    pg.cmd('Input.insertText', text='Грайте українською'); pg.shot('rel_text'); click('Зберегти', '#m-gltext'); pg.wait("!$('m-gltext').classList.contains('on')&&!!document.querySelector('#page [aria-label=\"Змінити: Telegram\"]')", 'текст збережено'); assert read(os.path.join(d, 'release', 'telegram_post.txt')) == 'Грайте українською'
    assert not pg.errors, pg.errors; pg.js("select('T_UA')"); pg.wait("CUR==='T_UA'&&DET", 'гра')


def test_chat(pg, d):
    """«ШІ» as a talk, with tools/fake_claude.py instead of Claude Code."""
    home, real = S.HOME, os.path.expanduser; os.environ.update(FAKE_CLAUDE_HOME=home, FAKE_CLAUDE_HELPER='2.5', FAKE_CLAUDE_TEXT=TALK)
    os.path.expanduser = lambda p: home + p[1:] if str(p).startswith('~/.claude') else real(p)
    S.claude_exe = lambda: [sys.executable, '-I', os.path.join(ROOT, 'tools', 'fake_claude.py')]
    if os.path.exists(sj := os.path.join(d, 'session.json')): os.remove(sj)
    # the first answers do not come (a busy computer): the page tries again instead of turning its wheel for ever
    js = "window.LOST=0;{const f=window.fetch;window.fetch=(u,o)=>/api\\/projects?\\b/.test(u)&&LOST<3?(LOST++,Promise.reject(new TypeError('Failed to fetch'))):f(u,o)}"
    one = pg.cmd('Page.addScriptToEvaluateOnNewDocument', source=js)['identifier']
    pg.js('CLOSING=true;window.old=1'); pg.cmd('Page.reload'); pg.wait("typeof window.old==='undefined'&&typeof DET!=='undefined'&&DET&&window.LOST===3", 'перезавантаження'); pg.cmd('Page.removeScriptToEvaluateOnNewDocument', identifier=one)
    pg.js("select('T_UA')"); pg.wait("CUR==='T_UA'&&DET", 'гра')
    text = lambda: pg.js("$('ch-list').innerText")

    def say(t): pg.js("$('ch-in').focus()"); pg.cmd('Input.insertText', text=t); pg.cmd('Input.dispatchKeyEvent', type='keyDown', key='Enter', code='Enter', windowsVirtualKeyCode=13, text='\r'); pg.cmd('Input.dispatchKeyEvent', type='keyUp', key='Enter', code='Enter', windowsVirtualKeyCode=13)
    idle = "CHATS[CUR]&&CHATS[CUR].info&&CHATS[CUR].info.state==='idle'"
    pg.js("setTab('claude')"); pg.wait("$('ch-in')&&$('ch-list').innerText.includes('ще не було')", 'порожня вкладка «ШІ»'); pg.shot('chat_empty')
    say('Склади глосарій'); pg.wait(idle, 'відповідь'); t = text()
    assert 'Склади глосарій' in t and 'Використай скіл' not in t and pg.js("document.querySelectorAll('#ch-list td').length===6&&document.querySelectorAll('#ch-list ol li').length===2&&!!document.querySelector('#ch-list pre')&&!window.hacked&&!document.querySelector('#ch-list img')"), ('таблиця, список, код; чужий HTML — лише текст', t)
    a = S.TERMS['T_UA']; assert a.items[0]['text'] == 'Склади глосарій' and 'Використай скіл ukrainizer' in S.first_prompt(S.session_file(a.session)), 'ШІ отримує, яка це гра; сторінка показує лише сказане людиною'
    assert pg.js("$('ch-lim').textContent.includes('31%')&&$('ch-lim').textContent.includes('64%')&&[...document.querySelectorAll('#ch-sets select')].length===2"), 'ліміти, модель і дозволи під полем'
    assert S.jload(S.limits_file())['plan'] == 'max' and S.limits()['week']['used'] == .64 and S.WHERE.settings()['ai_models'], 'ліміти й моделі збережено'
    del os.environ['FAKE_CLAUDE_TEXT']
    assert a.mode == 'auto' and pg.js("document.querySelectorAll('#ch-sets select')[1].value==='auto'"), 'без вибору дозволи — «Авто»'
    pg.js("(()=>{const s=document.querySelectorAll('#ch-sets select');s[0].value='haiku';s[0].onchange();s[1].value='acceptEdits';s[1].onchange()})()"); pg.wait("CL.mode==='acceptEdits'&&CL.model==='haiku'", 'модель і дозволи обрано')
    assert a.model == 'haiku' and a.mode == 'acceptEdits' and S.WHERE.settings()['ai_model'] == 'haiku', 'вибір діє одразу й запам\'ятовується'

    # a question: answered here by the keyboard, then one more from another tab
    say('питання'); pg.wait("document.querySelector('#ch-list .askc:not(.done) fieldset')", 'картка запитання'); pg.shot('chat_ask')
    pg.js("document.querySelector('#ch-list .askc .primary').click()"); assert pg.js("document.activeElement.type==='radio'") and S.TERMS['T_UA'].open(), 'без вибору не надсилається'
    pg.key(' ', 32); pg.js("document.activeElement.click();document.querySelector('#ch-list .askc .primary').click()"); pg.wait(idle, 'після відповіді'); assert 'Пишу так: 24 грудня.' in text(), text()
    say('питання'); pg.wait("document.querySelector('#ch-list .askc:not(.done) fieldset')", 'друге запитання'); pg.js("setTab('overview')"); pg.wait("document.querySelector('#askbox .askc')", 'картка на іншій вкладці', 10)
    pg.js("(()=>{const i=document.querySelector('#askbox .own input[type=text]');i.focus()})()"); pg.cmd('Input.insertText', text='24/12'); pg.js('poll()'); time.sleep(.6)
    said, end = lambda: [x['text'] for x in S.NOTICES['items'] if x['id'] == 'T_UA'][-1:], time.time() + 6  # Studio looks every 2 s
    while said() != ['ШІ питає: Як писати дати?'] and time.time() < end: time.sleep(.1)
    assert said() == ['ШІ питає: Як писати дати?'], S.NOTICES['items'][-3:]
    assert pg.js("document.activeElement.value==='24/12'&&document.querySelector('#askbox .own input[type=radio]').checked"), 'опитування не забирає того, що пишуть'
    for w in (1024, 1440):
        pg.size(w); time.sleep(.2); pg.shot(f'chat_card_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1'), f'{w}px: картка вміщується'; bad = json.loads(pg.js(A11Y)); assert not bad, bad
    pg.js("document.querySelector('#askbox .askc .primary').click()"); pg.wait("!document.querySelector('#askbox .askc')", 'картку закрито'); pg.js("setTab('claude')"); pg.wait("$('ch-list')&&$('ch-list').innerText.includes('Пишу так: 24/12.')", 'відповідь з іншої вкладки дійшла')

    # permissions, helpers, stop, a picture
    pg.js("DET.activity.asks=[]"); say('дозвіл'); pg.wait("document.querySelector('#ch-list .askc:not(.done) pre')", 'картка дозволу'); pg.shot('chat_allow')
    pg.js("[...document.querySelectorAll('#ch-list .askc:not(.done) button')].find(b=>b.textContent==='Ні…').click()"); assert pg.js("document.activeElement.placeholder.startsWith('Що зробити')"), 'пояснення до відмови'
    pg.cmd('Input.insertText', text='спершу тест'); pg.key('Enter', 13); pg.wait(idle, 'після відмови'); t = text(); assert 'They said: спершу тест' in t and 'Не дозволено: Збирає й установлює мод — «спершу тест»' in t, t
    say('дозвіл'); pg.wait("document.querySelector('#ch-list .askc:not(.done) .wrapb')", 'ще дозвіл'); pg.js("document.querySelector('#ch-list .askc:not(.done) .wrapb').click()"); pg.wait(idle, 'назавжди'); assert 'Назавжди.' in text()
    say('помічник'); pg.wait("$('ch-live').innerText.includes('Перекладає b01 — Читає b01.json')", 'помічника видно'); pg.shot('chat_helper'); pg.wait(idle, 'помічник закінчив')
    # the course of the stage beside the talk
    assert pg.js("getComputedStyle($('ch-stage')).display==='none'"), 'без етапу панелі немає'; sj = os.path.join(d, 'session.json'); stage = lambda: pg.js("$('ch-stage').innerText")
    put(sj, {'now': {'stage': 'translate', 't': time.time(), 'step': 4, 'note': 'чекаю перекладача'}, 'next': None}); say('помічник'); pg.js('poll()'); pg.wait("$('ch-stage').innerText.includes('чекаю перекладача')&&$('ch-stage').innerText.includes('Помічники: 1')", 'хід етапу')
    t = stage(); assert 'Глосарій і переклад' in t and 'Перекладає b01' in t and 'Продовжити' not in t and pg.js("document.querySelectorAll('#ch-stage li.done').length===3&&document.querySelector('#ch-stage li[aria-current]').innerText.includes('Переклад')&&getComputedStyle(document.querySelector('.chlive .hl')).display==='none'"), t; pg.shot('stage_run')
    btn = lambda t, w: pg.js(f"[...document.querySelectorAll('{w} button')].find(b=>b.textContent.includes({json.dumps(t)})).click()")
    btn('Пауза', '#ch-stage'); pg.wait("$('ch-stage').innerText.includes('Закінчує почате')&&$('ch-list').innerText.includes('Пауза: закінчити почате')", 'пауза'); assert 'Зроби паузу' not in text() and pg.js("!!CHATS[CUR].info.tasks.length"), 'помічник допрацьовує'
    pg.wait(idle + "&&$('ch-list').innerText.includes('Почате закінчено')", 'зупинився'); assert not a.pausing; pg.js('poll()'); pg.wait("$('ch-stage').innerText.includes('Продовжити етап')", 'продовжити')
    pg.size(1024); time.sleep(.3); assert pg.js("$('ch-stage').offsetHeight<110&&$('ch-stage').getBoundingClientRect().bottom<=$('ch-list').getBoundingClientRect().top"), 'вузьке вікно: смужка з поточним кроком'; pg.shot('stage_1024'); btn('Усі кроки', '#ch-stage'); assert pg.js("$('ch-stage').innerText.includes('Аудит глосарія')"); pg.shot('stage_1024_open'); bad = json.loads(pg.js(A11Y)); assert not bad, bad; btn('Згорнути', '#ch-stage'); pg.size(1440)
    pg.js("setTab('overview')"); pg.wait("$('page')&&$('page').innerText.includes('Сесію «Глосарій і переклад» не закінчено: крок 4 з 6, «Переклад»')", 'незакінчений етап в «Огляді»'); pg.shot('stage_overview'); btn('Продовжити етап', '#page'); pg.wait("TAB==='claude'&&$('ch-list')&&$('ch-list').innerText.includes('Продовжуй з того місця')&&" + idle, 'етап продовжено'); assert S.TERMS['T_UA'] is a, 'та сама сесія'
    put(sj, {'now': None, 'next': None}); pg.js('poll()'); pg.wait("!$('ch-stage').innerText", 'етапу немає')
    say('довго'); pg.wait("$('ch-list').innerText.includes('20 21 22')", 'потік'); assert pg.js("closeRisks().length===1"), 'закриття вікна під час роботи питає'
    pg.js("[...$('ch-btns').querySelectorAll('button')].find(b=>b.textContent.includes('Зупинити')).click()"); pg.wait(idle, 'зупинено'); assert 'Зупинено' in text(); pg.js('poll()'); time.sleep(.5); assert pg.js("closeRisks().length===0"), 'сесія, що відповіла, закриттю не заважає'
    pg.js("(async()=>{const c=document.createElement('canvas');c.width=3200;c.height=1800;c.getContext('2d').fillRect(0,0,9,9);await chAdd([await new Promise(r=>c.toBlob(r))])})()"); pg.wait("document.querySelector('#ch-imgs img')", 'знімок додано'); say('що тут?'); pg.wait(idle + "&&$('ch-list').innerText.includes('Знімків екрана: 1')", 'знімок дійшов'); assert [x for x in a.items if x['kind'] == 'user'][-1]['images'] == 1
    say('вхід'); pg.wait("[...document.querySelectorAll('#ch-list .nt.bad button')].some(b=>b.textContent==='Увійти…')", 'немає входу — кнопка')
    say('ліміт'); pg.wait("$('livebox').innerText.includes('Ліміт підписки Claude вичерпано')&&[...document.querySelectorAll('#ch-list .nt.bad button')].some(b=>b.textContent==='Агент…')", 'ліміт вичерпано — смужка'); pg.shot('chat_full')
    for w in (1024, 1440):
        pg.size(w); time.sleep(.2); pg.shot(f'chat_{w}'); assert pg.js('$("main").scrollWidth<=$("main").clientWidth+1&&$("ch-list").scrollWidth<=$("ch-list").clientWidth+1'), f'{w}px: немає горизонтальної прокрутки'
        assert pg.js("(()=>{const r=$('ch-in').closest('.chbox').getBoundingClientRect();return r.bottom<=innerHeight&&r.top>200})()"), 'поле вводу внизу вікна'; bad = json.loads(pg.js(A11Y)); assert not bad, bad

    # a folder with someone's own Claude settings: no talk before Claude Code itself has asked
    x = os.path.join(home, 'X_UA'); os.makedirs(os.path.join(x, '.claude')); put(os.path.join(x, 'project.json'), {'game_path': home, 'title': 'Чужа'}); put(os.path.join(x, '.claude', 'settings.json'), {'hooks': {}})
    try: S.chat_start({'id': 'X_UA', 'text': 'привіт'}); raise SystemExit('чужі налаштування Claude прийнято мовчки')
    except ValueError as e: assert 'довіряєте' in str(e) and 'X_UA' not in S.TERMS, e
    put(home + '/.claude.json', {'projects': {home.replace('\\', '/'): {'hasTrustDialogAccepted': True}}})
    assert not S.folder_trusted(x), 'довіра до батьківської теки не поширюється на імпортований проєкт'
    put(home + '/.claude.json', {'projects': {x: {'hasTrustDialogAccepted': True}}})
    assert S.folder_trusted(x), 'теку, погоджену в Claude Code, прийнято'; shutil.rmtree(x)

    # the list of sessions; a closed one opens for reading without starting anything, the next message goes on in it
    sid = a.session; pg.js("chAll()"); pg.wait("document.querySelectorAll('#ch-list .srow').length===1&&$('ch-list').innerText.includes('Склади глосарій')", 'список сесій'); pg.shot('chat_list')
    S.TERMS['T_UA'].stop(); pg.js("setTab('overview')"); pg.js("setTab('claude')"); pg.wait("$('ch-list')&&CL&&!CL.running", 'сесію закрито')
    pg.js("chAll()"); pg.wait("document.querySelector('#ch-list .srow button')", 'список'); pg.js("document.querySelector('#ch-list .srow button').click()"); pg.wait("$('ch-list').innerText.includes('Пишу так: 24/12.')", 'стара розмова'); assert not S.term_running('T_UA') and pg.js("$('clbar').innerText.includes('Сесію закрито')"), 'читання нічого не запускає'
    say('ще раз'); pg.wait(idle + "&&$('ch-list').innerText.includes('режим acceptEdits')", 'сесію продовжено'); a = S.TERMS['T_UA']; assert a.session == sid and a.model == 'haiku' and len(a.items) > 10, 'та сама сесія, та сама модель'

    # a ready request of a button starts a new session; while the AI works it waits in the box
    pg.js("claudeTask('довго перезбирай')"); pg.wait("CHATS[CUR].info&&CHATS[CUR].info.state==='working'&&$('ch-list').innerText.includes('довго перезбирай')", 'запит кнопки'); assert S.TERMS['T_UA'].session != sid, 'нова сесія'
    pg.js("claudeTask('другий запит')"); pg.wait("$('ch-in')&&$('ch-in').value==='другий запит'", 'запит чекає в полі')
    pg.wait("$('ch-list').innerText.includes('0 1 2 3')", 'потік нової сесії')
    pg.js("chCut()"); pg.wait(idle, 'зупинено')
    pg.js("(async()=>{await setPref('chat',false);renderClaude()})()"); pg.wait("$('ch-list')", 'розпочата розмова лишається розмовою'); S.TERMS['T_UA'].stop(); pg.js('renderClaude()'); pg.wait("!$('ch-list')&&$('clbar').innerText.includes('Нова сесія')", 'вимкнено: термінал'); pg.js("setPref('chat',true)")
    assert not pg.errors, pg.errors; os.path.expanduser = real
    test_codex(pg, d)


def test_codex(pg, d):
    """Exercise both sides of Studio's actual chat bridge using an offline JSON-RPC fixture."""
    from unittest.mock import patch
    cmd = [sys.executable, '-I', os.path.join(ROOT, 'tools', 'fake_codex.py')]
    with patch.object(S.CX, 'command', return_value=cmd):
        S.agent_set({'provider': 'codex'})
        assert S.active_agent() == 'codex'
        pg.js("chLeave(chGet(CUR));delete CHATS[CUR];PF.chat=true;renderClaude()")
        pg.wait("CL.agent.provider==='codex'&&$('ch-in')&&$('cl-agent').textContent.includes('Codex')", 'Codex у вкладці ШІ')
        pg.js("$('ch-in').value='approve';chSend()")
        pg.wait("document.querySelector('#ch-list .askc button.primary')", 'запит дозволу Codex')
        t = S.TERMS['T_UA']
        try:
            try: S.agent_set({'provider':'claude'}); raise AssertionError('перемикання посеред дії')
            except ValueError: pass
            pg.js("document.querySelector('#ch-list .askc button.primary').click()")
            pg.wait("$('ch-list').innerText.includes('Дозвіл отримано')", 'відповідь Codex')
            pg.shot('codex_chat')
            assert t.ctx == 40 and t.models[0]['value'] == 'test-codex'
            S.chat_model({'id':'T_UA', 'what':'mode', 'value':'untrusted'})
            S.chat_say({'id':'T_UA','text':'question'})
            pg.wait("$('ch-list').textContent.includes('Згодні?')", 'запитання Codex')
            t.answer('ask', {'answers':{'Згодні?':'Так'}})
            assert t.done.wait(5) and t.items[-1]['text'] == 'Відповідь отримано'
            sid = t.session
            t.stop()
            assert S.chat_history('T_UA', sid)['items'][-1]['text']=='Відповідь отримано'
            assert S.sessions(S.load_project('T_UA'))[0]['id']==sid
            S.chat_start({'id':'T_UA','session':sid,'text':'wait'})
            t = S.TERMS['T_UA']
            t.interrupt()
            assert t.done.wait(5) and not t.busy
            cl = S.once_client(d)
            assert json.loads(cl.ask([{'content':'test'}]))['uk']=='Готово' and cl.tokens==9
        finally:
            t.stop()
            S.agent_set({'provider':'claude'})
        assert not pg.errors, pg.errors


def drag_splitter(pg, key, dx, dy):
    pg.js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
    x, y = pg.js(f"""(()=>{{
      const g=$('grip-{key}');g.scrollIntoView({{block:'nearest'}});
      const r=g.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];
    }})()""")
    before = pg.js(f"edMeasure('{key}')")
    pg.cmd('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y, buttons=0)
    pg.cmd('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y, button='left', buttons=1, clickCount=1)
    pg.cmd('Input.dispatchMouseEvent', type='mouseMoved', x=x+dx, y=y+dy, button='left', buttons=1)
    pg.cmd('Input.dispatchMouseEvent', type='mouseReleased', x=x+dx, y=y+dy, button='left', clickCount=1)
    pg.js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
    after = pg.js(f"edMeasure('{key}')")
    assert after > before, (key, before, after, x, y, pg.js(f"[document.elementFromPoint({x},{y})?.id, edSizes, navigator.userAgent]"))


def test_layout(pg):
    """Exercise real tab renderers, including a resize back up without rebuilding the editor."""
    pg.wait("typeof DET!=='undefined'&&DET", 'проєкт')
    # Exercise WebView2 CSS independently of the native DWM compositor.
    acrylic_test = """(async()=>{
      const painted=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())));
      const root=document.documentElement,old=PF.glass_tint;
      const probe=document.createElement('div');probe.hidden=true;document.body.append(probe);
      try{
        const bg=e=>getComputedStyle(e).backgroundColor,side=document.querySelector("aside");
        root.classList.remove("acrylic");
        applyTint();
        await painted();
        const solid=bg($("main"));
        if(!solid.startsWith("rgb(")||!bg(side).startsWith("rgb("))return "fallback "+solid+" "+bg(side);
        root.classList.add("acrylic");
        for(const tint of [0,20,68,80]){
          PF.glass_tint=tint;applyTint();
          await painted();
          if(bg($("main"))!==solid)return "main "+bg($("main"))+" vs "+solid;
          if(matchMedia("(prefers-reduced-transparency:reduce)").matches||matchMedia("(forced-colors:active)").matches){
            if(!bg(side).startsWith("rgb("))return "reduced "+bg(side);
          }else{
            probe.style.backgroundColor="rgba(8,9,12,"+tint/100+")";
            if(bg(side)!==bg(probe))return JSON.stringify([bg(side),bg(probe),root.className,
              side.style.backgroundColor,
              [...document.styleSheets[0].cssRules].filter(r=>r.selectorText&&side.matches(r.selectorText)).map(r=>r.cssText)]);
          }
        }
        return true;
      }finally{probe.remove();PF.glass_tint=old;applyPrefs()}
    })()"""
    problems = []
    for preference in ('no-preference', 'reduce'):
        pg.cmd('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-transparency', 'value': preference}])
        acrylic_result = pg.js(acrylic_test)
        if acrylic_result is not True:
            problems.append(f'акрил лише під бічним меню ({preference}): {acrylic_result}')
    pg.cmd('Emulation.setEmulatedMedia', features=[])
    if problems: print(problems)
    for tab in ('overview', 'strings', 'gloss', 'editor', 'check', 'cost', 'release', 'settings', 'claude'):
        pg.js(f"setTab('{tab}')")
        pg.wait({"editor": "$('eduk')&&$('edrefs').querySelectorAll('.ref').length===3",
                 "check": "CK&&CK.items", "settings": "$('gm-title')", "claude": "$('clbar')&&$('clbar').textContent",
                 "gloss": "$('glq')"}.get(tab, "$('page').innerText.trim()"), tab)
        if tab == 'editor':
            pg.js("edPut('Чернетка');edDock();edDock()")
            pg.js("document.querySelector('[data-panel=memory] button').click()")
            pg.wait("$('tmResults')&&$('tmResults').textContent.length>0", 'памʼять перекладів')
            assert pg.js("edVal()==='Чернетка'"), 'пошук не перезаписав чернетку'
        if tab == 'cost':
            pg.wait("$('cacheStats')&&$('cacheStats').textContent.includes('повторно використано')", 'статистика кешу')
        for width, height in ((1440, 900), (1024, 768), (901, 680), (760, 480), (1280, 720)):
            pg.cmd('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)
            pg.js(f"document.documentElement.classList.toggle('acrylic',{width}===1280)")
            pg.js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
            if tab == 'editor' and width == 1440:
                pg.js("if(ED.fold)edDock();edLayout()")
                assert pg.js("$('edLayout').textContent==='Список ліворуч'")
                drag_splitter(pg, 'pane', 0, -30)
                pg.js('edLayout()')
                assert pg.js("$('edLayout').textContent==='Список зверху'")
                for args in [('dock', -35, 0), ('list', 20, 0), ('num', 18, 0), ('src', 45, 0),
                             ('original', 0, 18), ('text', 0, 26)]:
                    drag_splitter(pg, *args)
                sizes = pg.js("JSON.parse(localStorage.editorSizes)")
                assert len(sizes) == 7, sizes
            if tab == 'editor' and width == 1024:
                assert pg.js("getComputedStyle($('edrefs')).position==='absolute'")
                pg.shot('overlay')
                pg.js('edDock()')
            if tab == 'editor' and width == 1280:
                pg.js('edDock()')
            pg.js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
            bad = pg.js("""(()=>{
              const out=[];
              for(const e of document.querySelectorAll('aside,main,.toolbar,.card,.edbar,.ep,#edrefs,.cl-bar,button')){
                if(!e.getClientRects().length||!e.checkVisibility()||e.closest('.modal,.xterm'))continue;
                if(e.scrollWidth>e.clientWidth+2&&e.clientWidth>0&&getComputedStyle(e).display!=='inline')
                  out.push([e.id||e.className||e.tagName,e.innerText.slice(0,32),e.scrollWidth-e.clientWidth]);
              }
              return out;
            })()""")
            bad += pg.js("""[...document.querySelectorAll('main button,aside button,main input,main select,main textarea')]
              .filter(e=>e.checkVisibility()&&!e.closest('.modal,.xterm')&&e.type!=='hidden')
              .filter(e=>{const r=e.getBoundingClientRect();return r.width>1&&(r.left < -1||r.right>innerWidth+1)})
              .map(e=>e.id||e.innerText.slice(0,30)||e.tagName)""")
            if tab == 'editor':
                assert pg.js("$('edsave').getBoundingClientRect().bottom<=innerHeight"), (width, 'збереження')
            if tab == 'overview' and width in (1024, 1440):
                assert pg.js("""(()=>{
                  const pl=DET.pipeline.map((x,i)=>({...x,state:i<4?'done':i===4?'partial':'todo',
                    total:i===3?109:i===4?81:0,done:i===3?109:i===4?55:0,pct:0}));
                  window.realStages=[DET.pipeline,DET.activity];
                  DET.pipeline=pl;DET.activity={stage:'edit',label:'Редактура',done:55,total:81,age:2220};
                  stpDraw();$('stagepick').click();
                  const steps=[...document.querySelectorAll('.stepb')],rect=e=>e.getBoundingClientRect();
                  return steps.length===8&&steps[3].innerText.includes('109 / 109')&&steps[4].innerText.includes('55 / 81')
                    &&Math.abs(parseFloat(steps[4].querySelector('.steptrack i').style.width)-55/81*100)<.01
                    &&steps.every(e=>e.scrollWidth<=e.clientWidth+1)
                    &&rect($('stepsbox')).bottom<=innerHeight&&rect($('stepsbox')).right<=innerWidth
                    &&rect($('stagepick')).top===rect(document.querySelector('.tab')).top
                    &&$('stagepick').title.includes('68%')&&$('stagepick').title.includes('37 хв')
                    &&$('stagepick').textContent.includes('Пауза')&&$('stagepick').innerText.includes('55/81')&&!!document.querySelector('.resumeStage');
                })()"""), (width, 'етапи та вкладки')
                pg.shot(f'stages_{width}')
                pg.js('stageHide();[DET.pipeline,DET.activity]=realStages;stpDraw()')
            if bad: problems.append((tab, width, bad))
            if bad or width in (760, 1024, 1440): pg.shot(f'layout_{tab}_{width}')
        if tab == 'editor':
            assert pg.js("edDirty()&&$('eduk').value==='Чернетка'"), 'після зміни розміру чернетка лишається'
            assert pg.js("JSON.parse(localStorage.editorSizes)") == sizes
            pg.size(1440)
            pg.js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))')
            assert abs(pg.js("edMeasure('dock')") - sizes['dock']) <= 1
            pg.js("$('grip-src').dispatchEvent(new MouseEvent('dblclick',{bubbles:true,detail:2}))")
            pg.wait("!('src' in edSizes)&&Math.abs(edMeasure('src')-50)<1", 'скидання ширини колонок')
            pg.js('edCancel()')
            # A reply for the same key in another project cannot update this list.
            assert pg.js("""(async()=>{
              const original=api,id=CUR,old=ED.info;
              let resolve;
              try{
                api=()=>new Promise(done=>resolve=done);
                const pending=edLoad(true,ED.sel,true,true);
                CUR="Other_UA";
                resolve({...old,counts:{...old.counts,todo:999}});
                await pending;
                return ED.info===old;
              }finally{api=original;CUR=id;}
            })()"""), 'відповідь попередньої гри'
            # The last missing translation updates the actual filter counts from disk.
            pg.js("edOpen('b')")
            pg.wait("ED.row?.id==='b'", 'короткий рядок')
            pg.js("edPut('');edSave(true,false)")
            pg.wait("ED.info.counts.todo===1&&!ED.saving", 'лічильник після очищення')
            pg.js("edPut('Убити їх');edSave(false,false)")
            pg.wait("ED.info.counts.todo===0&&!ED.saving&&$('edprogress').textContent.includes('4 / 4')", 'останній переклад')
    if SHOTS:
        from visual_check import compare
        compare(SHOTS)
    assert not problems, problems
    assert not pg.errors, pg.errors


def main():
    edge = next((e for e in S.EDGE if os.path.exists(e)), None)
    if not edge:
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            raise SystemExit('Edge не знайдено — у CI перевірка інтерфейсу обов’язкова')
        print('Edge не знайдено — тест пропущено'); return
    tmp = os.path.realpath(tempfile.mkdtemp(prefix='ukr_uitest_')); pr = None
    try:
        S.WHERE.APPDATA = os.path.join(tmp, 'app'); S.PROV_FILE = os.path.join(tmp, 'app', 'providers.json'); S.find_claude = S.PC.find_claude = lambda: 'claude.exe'; os.environ.pop('ANTHROPIC_API_KEY', None); S.WHERE.INSTALLED = False; S.HOME = tmp; d = os.path.join(tmp, 'T_UA'); os.makedirs(d)
        put(os.path.join(d, 'project.json'), {'game_path': tmp, 'title': 'Тестова гра'})
        refs = {'pl': 'Jeden', 'cs': 'Jedna', 'ru': 'Один'} if '--layout' in sys.argv else {}
        put(os.path.join(d, 'units.json'), [{'key': 'a', 'en': 'One\r\nTwo', **refs}, {'key': 'b', 'en': 'Kill them'},
                                            {'key': 'c', 'en': 'Kill them'}, {'key': 'v', 'en': 'Value {0}'}])
        put(os.path.join(d, 'translation_uk.json'), {'a': 'Один\r\nДва', 'b': 'Убити їх', 'c': 'Убийте їх', 'v': 'Значення'})
        S.CX.status = lambda: 'chatgpt'
        S.CX.find = lambda: 'fake-codex.exe'
        S.cloud_roots = lambda: [os.path.join(tmp, 'cloud')]  # never the clouds of this computer
        S.client_bye = lambda cid: None  # a reload must not stop the test's own server
        fake = ThreadingHTTPServer(('127.0.0.1', 0), Ollama); threading.Thread(target=fake.serve_forever, daemon=True).start(); S.OLL.obstacles = lambda m, u=None: Ollama.trouble; S.OLL.load = lambda: {'name': 'NVIDIA GeForce RTX 4070 SUPER', 'temp': 41, 'use': 97, 'mem': 10.3, 'total': 12}; S.OLLAMA = f'http://127.0.0.1:{fake.server_port}'
        srv = S.Server(('127.0.0.1', 0), S.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        prof = os.path.join(tmp, 'edge')
        pr = subprocess.Popen([edge, '--headless=new', '--remote-debugging-port=0', f'--user-data-dir={prof}', '--inprivate',
                               '--disable-extensions', '--disable-sync', '--no-first-run', '--no-default-browser-check',
                               f'http://127.0.0.1:{srv.server_port}/'], env={**os.environ, **_browser_paths}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, page = os.path.join(prof, 'DevToolsActivePort'), None
        for _ in range(150):
            time.sleep(0.2)
            if not os.path.exists(port): continue
            try:
                with open(port) as f: n = f.readline().strip()
                tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{n}/json', timeout=5))
                page = next((t for t in tabs if t['type'] == 'page' and f':{srv.server_port}/' in t['url']), None)
            except (OSError, ValueError): pass
            if page: break
        assert page, 'Edge не відкрив сторінку'
        pg = Page(page['webSocketDebuggerUrl'])
        for c in ('Runtime.enable', 'Page.enable'): pg.cmd(c)
        pg.size(1440)
        try:
            todo = {'--main': lambda: test(pg, d), '--build': lambda: test_build(pg, tmp), '--chat': lambda: test_chat(pg, d),
                    '--layout': lambda: test_layout(pg)}
            for k, fn in todo.items():
                if k in sys.argv: fn()
        except AssertionError:
            pg.shot('fail'); print('review:', S.REVIEW); print('помилки на сторінці:', pg.errors); print('на екрані:', pg.js("$('toast').textContent+' | '+($('loccard')||$('page')||document.body).innerText.slice(0,1500)")); raise
        finally:
            try: pg.cmd('Browser.close')
            except (OSError, IndexError, ValueError): pass
        print('OK')
    finally:
        if pr:
            try: pr.wait(5)
            except subprocess.TimeoutExpired: pr.kill()
        if S.SPELL.p: S.SPELL.p.kill()
        time.sleep(0.5); shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    if any(k in sys.argv for k in PARTS): main()
    else:
        from concurrent.futures import ThreadPoolExecutor

        def run_part(part):
            # Each child imports test_profile again after capturing Edge's real profile paths.
            return subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.abspath(__file__), part, *sys.argv[1:]],
                                  env={**os.environ, **_browser_paths}).returncode

        with ThreadPoolExecutor(max_workers=len(PARTS) if os.environ.get('GITHUB_ACTIONS') == 'true' else 1) as pool:
            sys.exit(int(any(list(pool.map(run_part, PARTS)))))
