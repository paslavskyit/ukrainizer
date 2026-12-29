/* «Налаштування»: who translates this game (project.json) and every provider's key, price and limits (shared by all games) */
/* Studio's own settings (the gear next to the version): the agent, providers' keys, prices and limits.
   They are for every game, so no project is open meanwhile; a project card in the sidebar goes back. */
/* «Цей комп'ютер»: what Studio found, what is missing and one button to add it (studio.py setup_info / setup_do) */
let PCS=null,PC_SEQ=0,PC_LOGIN=0,PC_TIMER=0,WELCOME=false;
async function pcLoad(btn){const n=++PC_SEQ;try{const r=await busy(btn,()=>api("/api/setup"+(btn?"?fresh=1":"")));if(n!==PC_SEQ)return;PCS=r;}catch(e){if(btn)toast(e.message);return;}pcDraw();pcWatch();}
async function pcDo(what,btn,more){++PC_SEQ;try{PCS=await busy(btn,()=>api("/api/setup",{do:what,...more}));
  if(what==="login"){PC_LOGIN=Date.now();toast("Відкрито вікно входу: підтвердьте вхід у браузері, Studio побачить це сама");}
  if(what==="home")loadProjects(false,true);}catch(e){toast(e.message);return;}pcDraw();pcWatch();}
function pcWatch(){clearTimeout(PC_TIMER);const waiting=PC_LOGIN&&Date.now()-PC_LOGIN<300e3&&PCS&&PCS.claude.signed===false;
 if(!$("pcset")||!PCS||!(PCS.job&&PCS.job.on||waiting))return;
 PC_TIMER=setTimeout(async()=>{try{PCS=await api("/api/setup"+(waiting?"?fresh=1":""));}catch(e){}if(PC_LOGIN&&PCS.claude.signed){PC_LOGIN=0;toast("Вхід виконано");}pcDraw();pcWatch();},waiting?4000:1500);}
const pcBtn=(js,x,cls="ghost")=>`<button class="${cls}" onclick="${js}">${x}</button>`;
const pcRow=(ok,name,text,go="")=>`<div class="pcrow"><span class="${ok===true?"ok":ok===false?"warn":"muted"}" aria-hidden="true">${ok===true?I.check:ok===false?I.warn:"○"}</span><div><b>${name}</b><div class="small muted">${text}</div></div><div class="rowflex">${go}</div></div>`;
/* «Агент»: Claude Code, what it works through (the account or the shared key of «Anthropic API») and its instructions.
   AG: the same choice for every other place that shows it; api() takes it from any answer that has it. */
let AG=null,AG_ASK=false;
const isCodex=()=>AG?.provider==="codex";
const agentName=()=>isCodex()?"Codex":"Claude Code";
const agentLabel=()=>{const a=AG||{};if(isCodex())return a.signed?"Codex · ChatGPT":"Codex · потрібен вхід";return a.auth==="key"?`Ключ API …${esc(a.tail)}`:a.signed===false?"Акаунт Claude: потрібен вхід":a.how?esc(cap(a.how)):"Акаунт Claude";};
const agentCost=()=>isCodex()?"Codex використовує ліміти ChatGPT. Оцінка Claude не прогнозує витрати Codex":AG&&AG.auth==="key"?"агент працює через ключ API, тож це справжні гроші з балансу Anthropic":"API-еквівалент: на підписці окремо не списується, але витрачає її ліміт";
function agOpen(){openGlobal(false,"ai");}
function agKey(){PSEL="anthropic";PVKEY=false;provDraw();provFocus();}
async function agSet(auth,btn){const i=$("ag-key"),key=auth==="key"&&i?i.value.trim():"";
 if(auth==="key"&&!key&&!(AG&&AG.key)){AG_ASK=true;agDraw();$("ag-key").focus();return;}
 if(auth==="account"&&AG&&AG.auth==="account"){AG_ASK=false;agDraw();return;}
 try{PROV=await busy(btn,()=>api("/api/agent",{auth,...(key?{key}:{})}));}catch(e){toast(e.message);agDraw(true);return;}
 AG_ASK=false;agDraw(true);if($("prov-body"))provDraw();const on=document.querySelector("#ag-body input:checked");if(on)on.focus();
 toast((auth==="key"?"Агент працює через ключ API":"Агент працює через акаунт Claude")+(Object.values(TERMS).some(t=>t.running)?". Сесія, що вже працює, перейде після перезапуску":""));}
async function agChoose(el){
 const provider=el.value;
 el.disabled=true;
 try{
  PROV=await api("/api/agent",{provider});
  AG_ASK=false;
  for(const c of Object.values(CHATS))chLeave(c);
  for(const pid of Object.keys(CHATS))delete CHATS[pid];
  for(const rid of Object.keys(ASKS))delete ASKS[rid];
  CL=null;CL_AUTO=null;
  if(PCS)PCS.agent=AG;
  if($("prov-body"))provDraw();
  toast("Агент Studio · "+agentName());
 }catch(e){toast(e.message);}
 finally{agDraw(true);}
}
function agDraw(force){const box=$("ag-body");if(!box||!PCS)return;const s=PCS,c=s.claude,a=AG||s.agent,key=a.auth==="key"||AG_ASK;let h="";
 h=`<div class="rowflex" style="margin:6px 0 14px"><label for="ag-provider">Агент для всіх проєктів</label>
  <select id="ag-provider" style="margin-left:auto;min-width:190px" onchange="agChoose(this)">
   <option value="claude" ${!isCodex()?"selected":""}>Claude Code</option>
   <option value="codex" ${isCodex()?"selected":""} ${s.codex==="missing"?"disabled":""}>Codex${s.codex==="missing"?" · не встановлено":""}</option>
  </select></div>`;
 if(s.codex==="missing")h+=pcRow(null,"Codex","Установіть Codex для Windows або Codex CLI. Потім оновіть перевірку.",
  '<a href="https://developers.openai.com/codex/cli/" target="_blank" rel="noopener">Інструкція</a>'+pcBtn("pcLoad(this)","Оновити"));
 if(isCodex()){
  const signed=s.codex==="chatgpt";
  h+=pcRow(signed,"Codex · ChatGPT",signed?"Вхід виконано. Чат, переклад рядків, перевірка та опис релізу використовують ліміт Codex у ChatGPT.":s.codex==="key"?"CLI працює через ключ API. Для Studio увійдіть через ChatGPT.":"Увійдіть через ChatGPT у вікні Codex, потім оновіть перевірку.",
   (signed||s.codex==="missing"?"":pcBtn("pcDo('codex_login',this)","Увійти","primary"))+pcBtn("pcLoad(this)","Оновити"));
  h+=pcRow(true,"Скіл ukrainizer","Studio передає Codex інструкції цієї копії програми. Ключі провайдерів налаштовуються окремо.");
 }else{
 if(s.job&&s.job.on)h+=pcRow(null,"Claude Code",`<span class="spin"></span> ${esc(s.job.text)} Це може тривати кілька хвилин.`);
 else if(!c.path)h+=pcRow(false,"Claude Code","ШІ-агент, що веде проєкт: аналіз гри, глосарій, редактура, збірка. Без нього працюють лише редактор і перевірки. Потрібна платна підписка Claude або ключ API."+(s.job&&s.job.error?`<div class="warn">${esc(s.job.error)}</div>`:""),pcBtn("pcDo('claude',this)","Встановити","primary"));
 else{const opt=(k,t,chip,d)=>`<label class="tropt"><input type="radio" name="agauth" value="${k}" ${(k==="key")===key?"checked":""} onchange="agSet('${k}')"><span class="t">${t}${chip?`<span class="trchip">${chip}</span>`:""}</span><span class="d">${d}</span></label>`;
  const under=key?(a.key?`<span class="small muted" style="flex:1;min-width:220px">З місячним лімітом ключа чат і термінал Claude Code недоступні. Використовуйте акаунт для чату або прямий Anthropic API для перекладу з лімітом.</span>${pcBtn("agKey()","Ключ і ліміт…")}`
    :`<input id="ag-key" type="password" autocomplete="off" spellcheck="false" style="flex:1;min-width:220px" aria-label="Ключ Anthropic API" placeholder="Ключ API: sk-ant-…" onkeydown="if(event.key==='Enter')agSet('key',$('ag-save'))"><button class="primary" id="ag-save" onclick="agSet('key',this)">Зберегти й увімкнути</button><span class="small muted" style="flex-basis:100%">Ключ створюють на platform.claude.com → API keys. Studio зберігає його зашифрованим лише на цьому комп'ютері.</span>`)
   :`<span class="small muted" style="flex:1;min-width:220px">${c.signed?"Увійшли в Claude Code на цьому комп'ютері.":c.signed===false?"Лишилося увійти: відкриється вікно входу й браузер.":"Чи виконано вхід, ця версія не каже: перший запуск ШІ сам запропонує увійти."}</span>${c.signed===false?pcBtn("pcDo('login',this)","Увійти","primary"):pcBtn("pcDo('login',this)",c.signed?"Увійти іншим акаунтом…":"Увійти…")}`;
  h+=pcRow(true,"Claude Code",`Встановлено${c.version?`, версія ${esc(c.version)}`:""}. Веде проєкти: аналіз гри, глосарій, редактура, збірка.`)
   +`<fieldset class="tropts" style="margin:4px 0 0"><legend class="vh">Через що працює агент</legend>
    ${opt("account","Акаунт Claude",c.signed?esc(c.how||"вхід виконано"):c.signed===false?"потрібен вхід":"","Робота входить у вашу підписку й витрачає її ліміти.")}
    ${opt("key","Ключ Anthropic API",a.key?"…"+esc(a.tail):"","Кожен запит списується з балансу в Anthropic. Ключ спільний із провайдером «Anthropic API» нижче.")}</fieldset>
    <div class="rowflex" style="padding:10px 0 12px;flex-wrap:wrap">${under}</div>`;}
 const k=s.skill;
 h+=k.state==="ok"?pcRow(true,"Скіл ukrainizer","Підключено до Claude Code.")
  :pcRow(false,"Скіл ukrainizer",k.state==="other"?`Claude Code користується скілом іншої копії Studio: ${esc(k.at)}. Поки що інструкції й скрипти беруться звідти.`:k.state==="copy"?"У Claude Code лежить окрема копія скіла. Якщо підключити цю, стару буде перенесено в резервну теку.":"Claude Code ще не бачить інструкцій з українізації.",pcBtn("pcDo('skill',this)",k.state==="other"||k.state==="copy"?"Перемкнути на цю копію":"Підключити","primary"));
 }
 h+=pcRow(s.git?true:null,"Git для Windows",s.git?"Знайдено.":"Не обов'язково, але радимо: з ним агент має більше інструментів. Без нього працює через PowerShell.",s.git?"":`<a class="small" href="https://git-scm.com/downloads/win" target="_blank" rel="noopener">Завантажити</a>`);
 if(force||box._h!==h){const v=$("ag-key")&&$("ag-key").value;box._h=h;box.innerHTML=h;if(v&&$("ag-key"))$("ag-key").value=v;}}
function pcDraw(){agDraw();const box=$("pc-body");if(!box||!PCS)return;const s=PCS,btn=pcBtn,row=pcRow;let h="";
 const l=LOC,g=l&&l.gpu,gb=l?String(l.gb).replace(".",","):"";
 if(!l||l.wait)h+=row(null,"Локальна модель (Ollama)",`<span class="spin"></span> Шукаю…`);
 else if(l.job&&l.job.on)h+=row(null,"Локальна модель (Ollama)",`<span class="spin"></span> ${esc(l.job.text)}${l.job.share!=null?` · ${Math.floor(l.job.share*100)}%`:""}. Можна працювати далі, лише не закривайте Studio.`);
 else{const card=g?`Відеокарта: ${esc(g[0])}, ${g[1]} ГБ${g[1]<10?" — замало для моделі, перекладатиме повільно":""}.`:"Відеокарти NVIDIA не знайдено: переклад може бути дуже повільним.";
  const err=l.job&&l.job.error?`<div class="warn">${esc(l.job.error)}</div>`:"";
  if(l.models&&l.models.length)h+=row(true,"Локальна модель (Ollama)",`Моделі: ${l.models.map(m=>esc(m.replace(/^hf\.co\/[^/]+\//,""))).join(", ")}. ${card}`);
  else h+=row(null,"Локальна модель (Ollama)",`Не обов'язково: перекладає на вашому комп'ютері без токенів Claude. ${l.ok?"Ollama працює, бракує моделі.":l.program?"Ollama встановлено, але не запущено.":"Потрібні безкоштовна програма Ollama й модель."} ${card}${l.ok?"":` Тека моделей: ${esc(s.models_dir)}.`}${err}`,
   btn("locInstall(this)",!l.ok&&l.program?"Запустити й перевірити":l.ok?`Завантажити модель (${gb} ГБ)`:`Встановити (≈ ${gb} ГБ)`)+(l.ok?"":btn("pcDo('models',this)","Інша тека моделей…")));}
 h+=row(s.home_ok,"Тека проєктів",`${esc(s.home)}${s.home_ok?` · проєктів ${s.projects} · вільно ${s.free} ГБ`:" — такої теки зараз немає"}${s.installed?". Якщо обрати іншу, наявні проєкти самі не перенесуться: скопіюйте туди теку games.":""}`,s.installed?btn("pcDo('home',this)","Змінити…"):"");
 h+=row(s.steam||s.games?true:null,"Ігри",s.steam?`Steam: ${esc(s.steam)}. Знайдено ігор: ${s.games} (Steam, Epic і GOG).`:s.games?`Знайдено ігор: ${s.games}.`:"Ігор зі Steam, Epic чи GOG не знайдено. Теку гри можна вказати вручну в «Новому проєкті».");
 if(!s.dict)h+=row(false,"Українські словники",`Недоступні: ${FIX()}.`);
 if(box._h!==h){box._h=h;box.innerHTML=h;}}
const FIX=()=>APPI&&APPI.installed?"встановіть Studio ще раз (проєкти лишаться)":"запустіть setup.bat";
async function firstRun(){for(let i=0;i<50&&!APPI;i++)await new Promise(r=>setTimeout(r,100));
 if(!APPI||!APPI.first)return;WELCOME=true;await openGlobal(false,"ai");WELCOME=false;api("/api/setup",{do:"seen"}).catch(()=>{});}
function provOpen(btn,name){PSEL=name||null;PVKEY=false;openGlobal(true);}
/* Sections of Studio's settings; only the open one is in the page. PF: settings of the look and notifications (studio.py PREFS). */
const SECS=[["general","Загальні"],["look","Вигляд"],["notify","Сповіщення"],["ai","ШІ й моделі"],["projects","Проєкти й копії"],["keys","Клавіші"],["about","Про програму"]];
let SEC="general",SI=null;
const SETIDX=[["general","Запускати разом із Windows","автозапуск старт"],["general","Не давати комп'ютеру заснути","сон живлення"],["general","Ваше ім'я","підпис автор"],
 ["look","Масштаб","розмір збільшити zoom"],["look","Прозорість бічного меню","скло акрил фон"],["look","Затемнення бічного меню","прозорість фон windows 11"],["look","Анімації","рух"],["look","Шрифт термінала","розмір тексту ШІ"],["look","Панель проєктів","бічна меню сховати список ігор"],["look","Фокус на весь екран","режим фокусу"],["look","Пам'ятати розмір і місце вікна","вікно монітор"],
 ["notify","ШІ чекає на вас","сповіщення відповів"],["notify","Модель закінчила переклад","сповіщення локальна"],["notify","Блимати на панелі завдань","сповіщення"],
 ["ai","Агент: Claude Code або Codex","codex chatgpt openai акаунт ключ api claude code встановлення вхід login підписка оплата платить баланс"],["ai","Локальна модель (Ollama)","відеокарта"],["ai","Скіл ukrainizer",""],["ai","Розмова замість термінала","сесії ші чат консоль"],["ai","Провайдери ШІ: ключі, ціни й ліміти","api openai gemini groq"],
 ["projects","Тека проєктів","ігри диск"],["projects","Резервні копії в хмару","google drive onedrive dropbox backup"],
 ["keys","Скорочення клавіш","гарячі клавіші"],["about","Підтримати розвиток","донат monobank банка twitch автор подякувати"],["about","Оновлення","версія"],["about","Теки й журнал помилок","лог"],["about","Ліцензії",""],["about","Типові налаштування","скинути"]];
const swRow=(k,name,text,off)=>`<label class="setrow"><span><b>${name}</b><span class="small muted">${text}</span></span><input type="checkbox" role="switch" class="sw" id="pf-${k}" ${PF[k]&&!off?"checked":""} ${off?"disabled":""} onchange="setPref('${k}',this.checked)"></label>`;
const numRow=(k,name,text,vals,unit,off)=>`<div class="setrow"><span><b><label for="pf-${k}">${name}</label></b><span class="small muted">${text}</span></span><select id="pf-${k}" ${off?"disabled":""} onchange="setPref('${k}',+this.value)">${[...new Set([...vals,PF[k]])].sort((a,b)=>a-b).map(v=>`<option value="${v}" ${v===PF[k]?"selected":""}>${v}${unit}</option>`).join("")}</select></div>`;
const KEYS=()=>[["Усюди",[["Ctrl+`","ШІ ↔ попередня вкладка"],["F11","Режим фокусу: лише відкрита вкладка"],["Ctrl+B","Згорнути або розгорнути панель проєктів (не в терміналі ШІ)"],["Ctrl+,","Налаштування Studio й назад до гри"],...(SHELLV?[["Ctrl+1 … Ctrl+8","Вкладки гри за порядком"]]:[]),["Ctrl + / Ctrl −","Збільшити або зменшити масштаб"],["Ctrl+0","Звичайний масштаб"],["Esc","Закрити вікно"]]],
 ["Редактор",[["Ctrl+Enter","Зберегти й перейти до наступного рядка"],["Ctrl+S","Зберегти й лишитися"],["Alt+↓ / Alt+↑","Наступний / попередній рядок"],["Ctrl+H","Знайти й замінити"],["Esc","Скасувати зміни в рядку"]]],
 ["Розмова з ШІ",[["Enter","Надіслати"],["Shift+Enter","Новий рядок"],["Ctrl+V","Вставити текст або знімок екрана"]]],
 ["Термінал ШІ",[["Ctrl+C","Скопіювати виділене, а без виділення — перервати ШІ"],["Ctrl+V","Вставити"]]]];
const SECHTML={
 general:()=>`<div class="card"><h2>Робота програми</h2><label class="setrow"><span><b>Запускати разом із Windows</b><span class="small muted">Studio відкриватиметься після входу в Windows.</span></span><input type="checkbox" role="switch" class="sw" id="pf-autostart" ${SI&&SI.autostart?"checked":""} ${SI?"":"disabled"} onchange="setAuto(this)"></label>
  ${swRow("awake","Не давати комп'ютеру заснути","Поки працює ШІ чи перекладає модель. Екран вимикається, як звичайно.")}</div>
  <div class="card"><h2><label for="me-name">Ваше ім'я</label></h2><div class="small muted" style="margin:-4px 0 10px">Ним підписані ваші правки й витрати в проєктах — щоб у грі, яку перекладають кілька людей, було видно, чия правка чия.</div>
   <div class="rowflex"><input id="me-name" maxlength="60" spellcheck="false" style="flex:0 1 320px" placeholder="Ім'я"><button class="ghost" id="me-save" onclick="meSave(this)">${I.check}Зберегти</button><span class="small muted" id="me-note"></span></div></div>`,
 look:()=>`<div class="card"><h2>Вигляд</h2>${numRow("zoom","Масштаб",SHELLV?"Розмір усього в Studio. Те саме роблять Ctrl + і Ctrl −.":"У вікні Edge масштаб змінюють Ctrl + і Ctrl −.",[80,90,100,110,125,150],"%",!SHELLV)}
  ${swRow("glass","Прозорість бічного меню",ACRYLIC?"Акрил Windows 11 лише під списком проєктів.":"Доступна лише у власному вікні Studio.",!ACRYLIC)}
  ${swRow("motion","Анімації","Плавні переходи. Якщо анімації вимкнено у Windows, їх не буде й тут.")}
  ${numRow("glass_tint","Затемнення бічного меню","Початкове затемнення акрилу — 68%. На робочу область не впливає.",[0,10,20,30,40,50,60,68,70,80],"%",!ACRYLIC)}
  ${numRow("term_font","Шрифт термінала","Коли сесію ШІ відкрито в терміналі.",[11,12,13,14,15,16,18,20]," px")}
  ${swRow("side","Панель проєктів","Список ігор ліворуч. Її згортає й розгортає Ctrl+B.")}
  ${swRow("focus_full","Фокус на весь екран","Режим фокусу (F11) лишає тільки відкриту вкладку. Якщо вимкнути, вікно не змінить розміру.")}
  ${swRow("window","Пам'ятати розмір і місце вікна",SHELLV?"Інакше Studio щоразу відкривається посередині екрана. Діє з наступного запуску.":"Доступно лише у власному вікні Studio.",!SHELLV)}</div>`,
 notify:()=>`<div class="card">${cardHead("Сповіщення",`<button class="ghost" onclick="noticeTest()">Показати приклад</button>`)}<div class="small muted" style="margin:-2px 0 6px">З'являються, коли вікно Studio згорнуте або не попереду. Якщо їх не видно, перевірте режим «Не турбувати» у Windows.</div>
  ${swRow("n_ai","ШІ чекає на вас","Відповів, поставив запитання або просить дозволу.")}${swRow("n_local","Модель закінчила переклад або зібрано мод","Локальна або через API; також якщо переклад зупинився через помилку.")}
  ${swRow("flash","Блимати на панелі завдань",SHELLV?"Кнопка Studio підсвічується, доки ви не відкриєте вікно.":"Доступно лише у власному вікні Studio.",!SHELLV)}</div>`,
 ai:()=>`<div class="card" id="agset"><h2>Агент</h2><div id="ag-body"><span class="spin"></span></div></div>
  <div class="card" id="pcset">${cardHead("Цей комп'ютер",`<button class="ghost" onclick="pcLoad(this);locModels()">${I.refresh}Перевірити ще раз</button>`)}<div id="pc-body"><span class="spin"></span></div></div>
  <div class="card"><h2>Сесії ШІ</h2>${swRow("chat","Розмова замість термінала","Вкладка «ШІ» показує відповіді, запитання й дозволи агента. Якщо вимкнути, там відкриватиметься термінал вибраного агента. Наявні сесії лишаються.")}</div>
  <div class="card" id="provset"><h2>Провайдери ШІ</h2>
   <div class="small muted" style="margin:-4px 0 0">Моделі, які можуть перекладати замість агента або разом із ним, у всіх іграх. Зміни зберігаються одразу, ключі — зашифрованими й лише на цьому комп'ютері.</div><div id="prov-body"><span class="spin"></span></div></div>`,
 projects:()=>`<div class="card"><h2>Тека проєктів</h2><div class="rowflex"><span style="flex:1;min-width:200px"><span id="home-path" style="overflow-wrap:anywhere">${esc(SI?SI.paths.home:"…")}</span><span class="small muted" style="display:block;margin-top:2px">${SI&&SI.installed?"Якщо обрати іншу, наявні проєкти самі не перенесуться: скопіюйте туди теку games.":"У копії з git проєкти лежать поруч із програмою, тож теку змінити не можна."}</span></span>
   <button class="ghost" onclick="setOpen('home',this)">${I.folder}Відкрити</button>${SI&&SI.installed?`<button class="ghost" onclick="homePick(this)">Змінити…</button>`:""}</div></div>
  <div class="card" id="bkcard"><h2>Резервні копії в хмару</h2><span class="spin"></span></div>`,
 keys:()=>KEYS().map(([h,r])=>`<div class="card"><h2>${h}</h2><table class="keys">${r.map(([k,x])=>`<tr><td><kbd>${esc(k)}</kbd></td><td>${esc(x)}</td></tr>`).join("")}</table></div>`).join(""),
 about:()=>`<div class="card"><h2>Підтримати розвиток</h2><p style="margin:0 0 10px;max-width:68ch">${APP} безкоштовна, її робить одна людина. Внески йдуть на розвиток програми й на платформу, де перекладати ігри зможуть усі охочі разом.</p><div class="rowflex"><a class="btn primary" href="https://send.monobank.ua/jar/3zChsCGDGg" target="_blank" rel="noopener">${I.heart}Підтримати через monobank</a><a class="btn" href="https://www.twitch.tv/tarasavg/" target="_blank" rel="noopener">${I.ext}Автор на Twitch</a></div></div>
  <div class="card"><h2>${APP} ${esc(APPI?APPI.version:"")}</h2><div class="rowflex"><span class="small muted" style="flex:1;min-width:200px">${APPI&&APPI.update?`Є нова версія: ${esc(APPI.update.version)}.`:SI&&SI.installed?"Встановлена програма.":"Копія з git: оновлюється через git pull."}</span>
   <button class="ghost" onclick="showMd('Що нового в ${APP}',APPI.changelog)">Що нового</button>${APPI&&APPI.update?`<button class="primary" onclick="showUpdate()">Оновити…</button>`:`<button class="ghost" onclick="checkUpdate(this)">${I.refresh}Перевірити оновлення</button>`}</div>
   ${swRow("updates","Шукати оновлення автоматично","Під час запуску й раз на 6 годин. Встановлює лише ваша кнопка.")}</div>
  <div class="card"><h2>Теки й файли</h2>${[["app","Програма"],["data","Налаштування й ключі"],["log","Журнал помилок"]].map(([k,n])=>{const v=SI&&SI.paths[k];return `<div class="setrow"><span><b>${n}</b><span class="small muted">${v?esc(v):"Помилок ще не було, файлу немає."}</span></span>${v?`<button class="ghost" onclick="setOpen('${k}',this)" aria-label="Відкрити: ${n}">Відкрити</button>`:""}</div>`;}).join("")}</div>
  <div class="card"><h2>Інше</h2>${SI&&SI.licenses?`<div class="setrow"><span><b>Ліцензії</b><span class="small muted">Програми, пакети й словники, які входять у Studio.</span></span><button class="ghost" onclick="licShow(this)">Показати</button></div>`:""}
   <div class="setrow"><span><b>Типові налаштування</b><span class="small muted">Повертає «Вигляд», «Сповіщення» та решту перемикачів. Проєкти, ключі, ім'я, теки й запуск разом із Windows не змінюються.</span></span><button class="ghost" onclick="prefReset(this)">Повернути</button></div></div>`};
async function openGlobal(focus,sec){if(tabHeld())return;
 focusMode(false);termDetach();chDetach();CUR=null;DET=null;document.querySelectorAll(".pcard").forEach(c=>{c.classList.remove("on");c.removeAttribute("aria-current");});
 const m=$("main");m.classList.remove("fill");m.scrollTop=0;
 m.innerHTML=`<div class="page" id="setpage"><h1 style="margin:6px 0 16px;font-size:22px">${WELCOME?`Вітаємо в ${APP}`:`Налаштування ${APP}`}</h1>
  ${WELCOME?`<div class="banner blue" style="margin-bottom:14px"><span>Studio перевірила комп'ютер. Додайте те, чого бракує, а потім створіть перший проєкт. Сюди завжди можна повернутися: шестерня внизу бічної панелі.</span><button class="primary" onclick="openNew()">${I.plus}Новий проєкт</button></div>`:""}
  <div class="setgrid"><div class="setside"><input id="set-q" type="search" placeholder="Знайти налаштування" aria-label="Знайти налаштування" spellcheck="false" oninput="setFind()"><nav id="set-nav" aria-label="Розділи налаштувань"></nav></div><div id="set-body"></div></div></div>`;
 await setSec(sec||(focus?"ai":SEC),focus);}
function setNav(){const q=$("set-q").value.trim().toLowerCase(),n=$("set-nav");
 if(!q){n.innerHTML=SECS.map(([k,t])=>`<button class="ghost ${k===SEC?"on":""}" ${k===SEC?'aria-current="page"':""} data-sec="${k}" onclick="setSec('${k}')">${t}</button>`).join("");return;}
 const f=SETIDX.map((x,i)=>[x,i]).filter(([x])=>q.split(/\s+/).every(w=>(x[1]+" "+x[2]+" "+SECS.find(s=>s[0]===x[0])[1]).toLowerCase().includes(w)));
 n.innerHTML=f.length?f.map(([x,i])=>`<button class="ghost" onclick="setGo(${i})">${esc(x[1])}<span class="small muted">${SECS.find(s=>s[0]===x[0])[1]}</span></button>`).join(""):`<div class="small muted" role="status" style="padding:6px 10px">Нічого не знайдено</div>`;}
const setFind=setNav;
async function setGo(i){const[s,name]=SETIDX[i];$("set-q").value="";await setSec(s);
 const e=[...$("set-body").querySelectorAll("b,h2")].find(x=>x.textContent.trim()===name);if(!e)return;const r=e.closest(".setrow,.card");r.scrollIntoView({block:"center"});r.classList.add("upd");setTimeout(()=>r.classList.remove("upd"),1800);
 const c=r.querySelector("input,select,button");if(c)c.focus({preventScroll:true});}
async function setSec(k,focus){const had=document.activeElement&&document.activeElement.dataset.sec;SEC=k;setNav();if(had)$("set-nav").querySelector(".on").focus();
 const draw=()=>{$("set-body").innerHTML=SECHTML[k]();},here=()=>$("set-body")&&SEC===k&&!CUR;draw();
 if(k==="ai"){pcLoad();locModels();await provLoad();if(!here()||!$("prov-body"))return;
  if(!PROV){$("prov-body").innerHTML=`<span class="muted">Не вдалося прочитати налаштування провайдерів.</span>`;return;}
  provDraw();if(focus){$("provset").scrollIntoView({block:"start"});provFocus();}return;}
 if(k==="general"||k==="projects"||k==="about"){const first=!SI;try{SI=await api("/api/settings");}catch(e){}if(!here())return;if(first)draw();
  if(k==="general"){if(SI)$("pf-autostart").checked=SI.autostart;try{const m=await api("/api/me");if(!here())return;const i=$("me-name");i.value=m.set?m.name:"";i.placeholder=m.default||"Ім'я";$("me-note").textContent=m.set?"":"Поки що — ім'я користувача Windows";}catch(e){}}
  if(k==="projects")backupCard();}}
let SAVING=Promise.resolve();  // one change after another: the last answer is the last state
async function setPref(k,v){const was=PF[k];PF[k]=v;applyPrefs(k);
 try{const job=SAVING.then(()=>api("/api/settings",{prefs:{[k]:v}}));SAVING=job.catch(()=>{});SI=await job;}catch(e){PF[k]=was;applyPrefs(k);const i=$("pf-"+k);if(i){if(i.type==="checkbox")i.checked=was;else i.value=was;}toast(e.message);}}
async function setAuto(i){try{SI=await api("/api/settings",{autostart:i.checked});i.checked=SI.autostart;}catch(e){i.checked=!i.checked;toast(e.message);}}
async function setOpen(k,b){try{await busy(b,()=>api("/api/settings",{open:k}));}catch(e){toast(e.message);}}
async function homePick(b){try{await busy(b,()=>api("/api/setup",{do:"home"}));SI=await api("/api/settings");await loadProjects(false,true);if($("home-path"))$("home-path").textContent=SI.paths.home;}catch(e){toast(e.message);}}
async function prefReset(b){try{SI=await busy(b,()=>api("/api/settings",{reset:true}));PF=SI.prefs;applyPrefs();if(SEC==="about")setSec("about");toast("Типові налаштування повернуто");}catch(e){toast(e.message);}}
async function licShow(b){try{const r=await busy(b,()=>api("/api/licenses"));showText("Ліцензії",r.text);}catch(e){toast(e.message);}}
