/* ---- the mod is built by the game's own script, without the AI (studio.py build_*). DET.mod: can, why, on, step, line, error, note, marked */
const PROJ_AT=()=>`Використай скіл ukrainizer для гри «${DET.project.title}» (робоча тека ${DET.project.dir}):`;
function modHTML(){const m=DET&&DET.mod;if(!m)return"";const log=`<button class="ghost" onclick="modLog(this)">${I.file}Журнал</button>`,hide=`<button class="ghost iconly" onclick="modStop(this,1)" title="Прибрати" aria-label="Прибрати повідомлення">${I.x}</button>`,box=(cls,ic,t,b)=>`<div class="live ${cls}">${ic}<div style="flex:1;min-width:0;overflow-wrap:anywhere">${t}</div>${b}</div>`;
 if(m.on)return box("",'<span class="spin"></span>',`<b>${m.step==="pack"?"Пакую архів і тексти":m.kind==="test"?"Збираю тестовий мод":"Збираю мод"}</b>${m.line&&m.step!=="pack"?` <span class="small muted">${esc(m.line)}</span>`:""}`,log+(m.step==="build"?`<button onclick="modStop(this)">${I.stop}Зупинити</button>`:""));
 if(m.error)return box("bad",ST("warn"),`<b>${m.step==="pack"?"Мод у грі, але архіву не зроблено":"Мод не зібрано"}.</b> ${esc(m.error)}`,log+(/Закрийте гру/.test(m.error)?"":`<button onclick="claudeTask(modFix())">${I.term}Виправити з ШІ</button>`)+hide);
 if(m.note)return box("paused",ST("warn"),esc(m.note),log+hide);
 if(m.need==="code")return box("paused",ST("warn"),`${esc(m.why[0].toUpperCase()+m.why.slice(1))}. ${APP} не запускатиме їх, доки ви не переглянете.`,`<button onclick="claudeTask(codePrompt())">${I.term}Перевірити з ШІ</button><button class="ghost" onclick="codeTrust(this)" title="Ви знаєте, хто й навіщо їх змінив">Довіряю</button>`);
 if(m.marked&&TAB==="overview")return box("paused",ST("info"),`<b>У грі зараз тестовий мод.</b> Запустіть гру й подивіться, чи видно позначку [ЇҐЄ] і чи всі літери на місці.`,DET.overview&&DET.overview.editable?`<button onclick="modGo('build',this)">Повернути переклад</button>`:"");
 return"";}
const modFix=()=>`${PROJ_AT()} ${APP} не змогла зібрати мод командою з project.json (поле build). Помилка: «${DET.mod.error}»; журнал — build_log.txt. Знайди причину, виправ скрипт збірки, збери й установи мод.`;
const codePrompt=()=>`${PROJ_AT()} зі спільної теки прийшли змінені скрипти (${DET.mod.why.split(": ").pop()}). Нічого не запускаючи, прочитай їх і скажи простими словами, що вони роблять і чи немає там небезпечного. Якщо все гаразд і я погоджуся — видали code_new.json у робочій теці.`;
async function codeTrust(b){try{await busy(b,()=>api("/api/code_trust",{id:CUR}));}catch(e){toast(e.message);}refreshDetails(true);}
async function modLog(b){try{showText("Журнал збірки",(await busy(b,()=>api("/api/build/log?id="+encodeURIComponent(CUR)))).text||"Журнал порожній");}catch(e){toast("Журналу ще немає");}}
async function modStop(b,hide){try{DET.mod=await busy(b,()=>api("/api/build/stop",{id:CUR,hide:!!hide}));renderLive();}catch(e){toast(e.message);}}
async function modGo(kind,b,more){try{DET.mod=await busy(b,()=>api("/api/build",{id:CUR,kind,...more}));}catch(e){toast(e.message);return;}renderLive();$("main").scrollTop=0;modWatch();}
let MODW="";
async function modWatch(){const id=CUR;if(MODW===id)return;MODW=id;
 try{for(;;){await new Promise(r=>setTimeout(r,600));if(CUR!==id||!DET||MODW!==id)return;const m=await api("/api/build?id="+encodeURIComponent(id));if(CUR!==id||!DET)return;DET.mod=m;renderLive();if(m.on)continue;
   if(!m.error&&!m.stopped)toast(m.kind==="hotfix"?"Нова версія готова: архів у теці релізу":m.kind==="test"?"Тестовий мод у грі":"Мод зібрано й установлено в гру");
   await refreshDetails(true);if(TAB==="editor")edLoad(true,ED.sel);return;}}
 catch(e){}finally{if(MODW===id)MODW="";}}
const modBtn=(cls="primary")=>DET.mod&&DET.mod.can?`<button class="${cls}" onclick="modGo('build',this)" title="Збирає скрипт гри, без ШІ">${I.refresh}Перезібрати мод</button>`:`<button class="${cls}" onclick="claudeTask(buildPrompt())">${I.term}Перезібрати мод з ШІ</button>`;
function workHTML(a,details=false){if(!a)return"";const pv=a.total?a.done/a.total:null,h=a.claude;
 if(details&&h&&h.state==="waiting")return"";
 if(h&&h.state==="waiting"&&a.chat&&TAB!=="claude"&&(a.asks||[]).length)return"";  // the card itself stands right below
 if(h&&h.state==="waiting")return `<div class="live paused"><span class="icn">${ST("clock")}</span><div style="flex:1"><div><b>${esc(h.text)}</b>${a.total?` · ${esc(a.label)}, готово ${a.done} з ${a.total} частин`:""}</div>
  <div class="small muted">${ago(h.age)} тому${a.term?" · сесія у вкладці ШІ":" · сесія у вікні терміналу"}</div></div>${a.term&&TAB!=="claude"?`<button onclick="setTab('claude')">${I.term}До ШІ</button>`:""}</div>`;
 if(!details)return"";
 if(a.live&&a.chat&&TAB==="claude"&&!a.total)return"";  // the talk says the same itself
 if(a.live)return `<div class="live"><span class="spin"></span><div style="flex:1"><div><b>ШІ працює</b> · ${esc(DET.stage&&DET.stage.step?DET.stage.name:a.label||"робота над проєктом")}${a.total?` — готово ${a.done} з ${a.total} частин`:""}${stgStep()?` · ${stgStep()}: ${esc(DET.stage.steps[DET.stage.step-1])}`:""}${a.note?` · ${esc(a.note)}`:""}</div>
  <div class="lbar ${pv==null?"ind":""}" role="progressbar" aria-label="Етап" ${pv==null?"":`aria-valuenow="${Math.round(pv*100)}"`}><i style="width:${pv==null?35:Math.max(3,pv*100)}%"></i></div>
  <div class="small muted">${a.agents_active?`активних помічників: <b style="color:var(--text)">${a.agents_active}</b>${a.agents_total?" із "+a.agents_total:""} · `:""}остання дія ${ago(a.age)} тому · оновлюється автоматично</div></div></div>`;
 if(a.stage&&a.total&&a.done<a.total)return `<div class="stageTime">Призупинено · остання активність ${ago(a.age)} тому</div>`;
 return"";}
/* who works now, at the bottom of the sidebar: the graphics card (a local model) and/or Claude; nothing when all is quiet */
let GPU=null;
function aiStat(){const box=$("aistat");if(!box)return;const name=id=>(PROJECTS.find(p=>p.id===id)||{}).title||id,out=[];
 if(GPU){const g=GPU,on=g.temp!=null,hot=on&&g.temp>=83;
  out.push(`<button class="ghost" ${g.project?`onclick="select('${g.project}')"`:""} title="${esc(g.name||"Відеокарта")}: на ній працює локальна модель${g.project?" — «"+esc(name(g.project))+"»":""}">${I.gpu}<span><span class="wide">${esc(g.name.replace(/^NVIDIA (GeForce )?/,"")||"Локальна модель працює")}<br></span>${on?`<span class="nums"><span class="${hot?"warn":""}">${g.temp} °C</span><span class="wide"> · ${g.use}% · ${String(g.mem).replace(".",",")} з ${g.total} ГБ</span></span>`:""}</span></button>`);}
 Object.keys(ACT).filter(id=>ACT[id]&&(ACT[id].live||ACT[id].claude&&ACT[id].claude.state==="waiting")).slice(0,3).forEach(id=>{const wait=ACT[id].claude&&ACT[id].claude.state==="waiting";
  out.push(`<button class="ghost cl" onclick="select('${id}')" title="ШІ ${wait?"чекає на вас":"працює"} — «${esc(name(id))}»">${I.spark}<span class="wide">ШІ ${wait?"чекає на вас":"працює"}<br><span class="nums">${esc(name(id))}</span></span></button>`);});
 const h=out.join("");if(box._h!==h){const f=[...box.children].indexOf(document.activeElement);box.innerHTML=h;box._h=h;if(f>=0&&box.children[f])box.children[f].focus();}}
function clState(a){const h=a&&a.claude;
 if(h&&h.state==="waiting")return["waiting","чекає на вас"];if(a&&a.live||h&&h.state==="working")return["working","працює"];
 if(h&&h.state==="idle"&&(a.term||h.age<1800))return["idle","відповів"];return["",""];}
function clTabHTML(){let[c,t]=clState(DET&&DET.activity);const l=DET&&DET.local,on=TAB==="claude";if(l&&l.running&&(!c||c==="idle"))[c,t]=["working",`перекладає модель${l.total?": "+pct(l.done/l.total):""}`];const sig=[on,c,t].join("|");
 return `<button class="cltab ${on?"on":""} ${c}" id="cltab" aria-label="ШІ${t?", "+esc(t):""}" data-sig="${sig}" ${on?'aria-current="page"':""} onclick="setTab('claude')" title="ШІ у Studio. Ctrl+\` — перемкнутися між ШІ і вкладкою, з якої прийшли">${I.term}ШІ${t?`<span class="cst"><i></i><span> ${esc(t)}</span></span>`:""}</button>`;}
function sideToggle(){if(FOCUS)return focusMode(false);const on=!PF.side,had=document.activeElement&&document.activeElement.matches(".sideshow,.sidehide");setPref("side",on);
 if($("pf-side"))$("pf-side").checked=on;if(had){const b=document.querySelector(on?".sidehide":".sideshow");if(b)b.focus();}}
/* Focus mode: only the open tab, on the whole screen (PF.focus_full). It lasts till it is left, never till the next start. */
let FOCUS=false;
function focusMode(on){if(on===FOCUS||on&&(!CUR||!DET))return;FOCUS=on;document.documentElement.classList.toggle("focus",on);
 if(SHELLV)chrome.webview.postMessage(on&&PF.focus_full?"full 1":"full 0");
 else if(on&&PF.focus_full)document.documentElement.requestFullscreen().catch(()=>{});else if(!on&&document.fullscreenElement)document.exitFullscreen().catch(()=>{});
 focusAi();const t=TERMS[CUR],a=document.activeElement;
 if(TAB==="claude"&&t&&t.opened)t.term.focus();else if(!a||a===document.body||!a.getClientRects().length){const e=on?(TAB==="editor"&&($("eduk")||$("edlist"))||$("focus-out")):$("focus-in");if(e)e.focus({preventScroll:true});}}
document.addEventListener("fullscreenchange",()=>{if(!document.fullscreenElement)focusMode(false);});  // Esc in Edge
function focusAi(){const b=$("focusai");if(!b)return;const a=DET&&DET.activity||{},w=a.claude&&a.claude.state==="waiting",h=TAB==="claude"?"":w?`<button onclick="setTab('claude')">${esc(a.claude.text)}</button>`:a.live?`<span class="spin"></span> ШІ працює${a.total?`: ${a.done} з ${a.total}`:""}`:"";
 if(b._h!==h){b._h=h;b.innerHTML=h;}}
function renderLive(){if(!DET)return;focusAi();askBox();stgDraw();locDraw();const l=$("livebox"),c=$("cltab");keep(l,liveHTML(DET.activity));stpDraw();
 if(c){const n=clTabHTML();if(c.dataset.sig!==/data-sig="([^"]*)"/.exec(n)[1]){const f=document.activeElement===c;c.outerHTML=n;if(f)$("cltab").focus();}}  // only when the state changed: keeps hover and the glow animation
 winTitle();}
/* window title (StudioShell shows it in its title bar and on the taskbar): game first, then its stage and progress.
   Same project as the taskbar bar: the open one if Claude is busy there, else the one where Claude waits or works. */
function winTitle(){const wait=x=>!!(x&&x.claude&&x.claude.state==="waiting"),busy=x=>!!(x&&(x.live||wait(x)));
 let id=CUR,a=ACT[CUR]||(DET&&DET.activity);
 if(!busy(a)){const o=Object.entries(ACT).find(([,x])=>wait(x))||Object.entries(ACT).find(([,x])=>x&&x.live);if(o)[id,a]=o;}
 const name=(PROJECTS.find(p=>p.id===id)||{}).title||(DET&&DET.project.id===id?DET.project.title:"");
 if(!name){document.title=APP;return;}
 const prog=a&&a.label?a.label+(a.total?` ${a.done}/${a.total} (${Math.round(100*a.done/a.total)}%)`:""):"";
 const S="\u2002";  // en space after the mark: title text collapses ordinary spaces and the ⏸/⏳ glyphs swallow one
 const t=wait(a)?`⏳${S}${name} · ШІ чекає на вас${prog?" · "+prog:""}`:a&&a.live?`●${S}${name} · ${prog||"ШІ працює"}`
  :a&&a.stage&&a.total&&a.done<a.total?`⏸${S}${name} · ${prog}`:name;
 if(document.title!==t+" — "+APP)document.title=t+" — "+APP;}
function skeleton(){return `<div class="hero loading"></div><div class="stepsbox"><div class="sk" style="height:46px"></div></div>
 <div class="toolbar"><div class="tabs">${'<div class="sk" style="width:64px;height:20px;margin:8px 6px 9px"></div>'.repeat(4)}</div></div>
 <div class="page"><div class="grid">${'<div class="sk" style="height:110px"></div>'.repeat(6)}</div></div>`;}
/* Every 4 s: what Claude does in every project (sidebar, steps, banner) and a version of the open project's files.
   When the files changed (translation merged, reviews applied, release packed…), «Огляд», «Прогрес» and «Реліз» re-read
   the project at once — not only when Claude's stage changes. */
const LIVE_TABS=new Set(["overview","strings","release"]);
let POLLING=false,REFRESHING=false,PLIST_AT=0;
async function poll(){if(POLLING)return;POLLING=true;try{await poll1();}finally{POLLING=false;}}
async function poll1(){if(document.hidden){if(ACRYLIC)try{ACT=await api("/api/activity_all");taskbar();winTitle();}catch(e){}return;}  // the taskbar bar keeps going while minimized
 try{[ACT,{gpu:GPU}]=await Promise.all([api("/api/activity_all"),api("/api/gpu")]);taskbar();aiStat();online(true);
  if(Object.keys(ACT).some(id=>!PROJECTS.some(p=>p.id===id))&&Date.now()-PLIST_AT>30e3){PLIST_AT=Date.now();PROJECTS=await api("/api/projects");renderSide();}  // a new project folder
  PROJECTS.forEach(p=>{const x=ACT[p.id];if(x&&x.status)p.status=x.status;const e=$("pill-"+p.id);if(e)e.outerHTML=pillHTML(p).replace('<span class="pill','<span id="pill-'+p.id+'" class="pill');});
  if(CUR&&DET){const id=CUR,r=await api("/api/activity?id="+encodeURIComponent(id));if(id!==CUR||!DET)return;
   DET.activity=r.activity;DET.pipeline=r.pipeline;DET.next=r.next;DET.stage=r.stage;DET.mod=r.mod;if(r.mod.on)modWatch();if(!(DET.local&&DET.local.ask&&!r.local.running))DET.local=r.local;renderLive();
   const sig=JSON.stringify([r.activity.live,r.activity.stage,r.activity.done,r.activity.total,r.pipeline.map(x=>x.state)]);
   const typing=document.activeElement&&["INPUT","SELECT","TEXTAREA"].includes(document.activeElement.tagName);
   if(TAB==="editor")edInfo();  // the editor is never re-rendered by polling — it would lose what is being typed
   else if(TAB==="cost"){if(r.local&&r.local.running)useLoad();}
   else if(TAB==="claude")clBar();  // nor the terminal
   else if(LIVE_TABS.has(TAB)&&!REFRESHING&&(r.ver&&r.ver!==DET.ver||LAST_SIG&&sig!==LAST_SIG)){if(typing)return;refreshDetails(true);}  // typing: next round
   LAST_SIG=sig;}}catch(e){if(e instanceof TypeError)online(false);}}
let OFF=0;  // polls in a row the server did not answer
function online(ok){OFF=ok?0:OFF+1;let b=$("offline");if(OFF<3){if(b)b.remove();return;}if(b)return;
 b=document.createElement("div");b.id="offline";b.className="banner warn";b.style.cssText="position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:99;max-width:90vw";
 b.innerHTML=`${I.warn}<span>${APP} не відповідає. Закрийте вікно й запустіть її знову: незбережений текст рядка відновиться.</span>`;document.body.appendChild(b);}
document.addEventListener("visibilitychange",()=>{if(!document.hidden)poll();});  // back from another window: fresh at once
const RENDER={overview:()=>renderOverview(),strings:()=>renderStrings(),editor:()=>renderEditor(),gloss:()=>renderGloss(),check:()=>renderCheck(),claude:()=>renderClaude(),cost:()=>renderCost(),release:()=>renderRelease(),settings:()=>renderSettings()};
async function refreshDetails(soft){if(!CUR)return;const id=CUR;REFRESHING=true;
 try{const m=$("main"),y=m.scrollTop,w=WROTE,read=()=>api("/api/project?id="+encodeURIComponent(id));let d=await read();if(w!==WROTE)d=await read();if(id!==CUR)return;DET=d;  // read before a change: it would undo it on the screen
  if(TAB==="claude"){renderLive();clBar();return;}
  if(TAB==="gloss"&&(GL.edit||GL.dictEdit)){renderLive();return;}  // a row is being typed
  if(TAB==="editor"){renderLive();if(edDirty())toast("Незбережені зміни — список оновлю після збереження");else edLoad(true,ED.sel);return;}
  if(soft&&LIVE_TABS.has(TAB)&&$("page")){const before=pageVals();renderLive();RENDER[TAB]();flashChanged(before);return;}  // only the page: no flicker of the header
  renderMain(true);m.scrollTop=y;}catch(e){}finally{REFRESHING=false;}}
function setPage(h){const p=$("page");if(!p||p._h===h)return;  // same picture -> leave the DOM (hover, armed buttons) alone
 const open=[...p.querySelectorAll("details")].map(x=>x.open),fs=()=>[...p.querySelectorAll("button,input,select,summary")],at=fs().indexOf(document.activeElement);p.innerHTML=h;p._h=h;
 if(at>=0&&fs()[at])fs()[at].focus({preventScroll:true});
 p.querySelectorAll("img.fade").forEach(i=>{if(i.complete)i.classList.add("in");});  // already loaded: no fade-in blink on every refresh
 if(open.length)p.querySelectorAll("details").forEach((x,i)=>{if(i<open.length)x.open=open[i];});}
function pageVals(){const m=new Map();document.querySelectorAll("#page .card").forEach(c=>{const h=(c.querySelector("h2")||{}).textContent||"";
 c.querySelectorAll(".big,.kv,.check,table tr").forEach((e,i)=>m.set(h+"|"+(e.matches(".big")?"#"+i:(e.firstElementChild||e).textContent),[e.textContent,e]));});return m;}
function flashChanged(before){pageVals().forEach(([v,e],k)=>{const b=before.get(k);if(b&&b[0]!==v){e.classList.remove("upd");void e.offsetWidth;e.classList.add("upd");}});}

async function loadProjects(keep,only){PROJECTS=await apiSure("/api/projects");renderSide();if(only)return;
 if(keep&&CUR)return select(CUR);
 if(!CUR&&PROJECTS.length){let last=null;try{last=localStorage.lastProject;}catch(e){}  // the game that was open when Studio was closed
  select(PROJECTS.some(p=>p.id===last)?last:PROJECTS[0].id);}else if(!PROJECTS.length)$("main").innerHTML=`<div class="empty"><div>Проєктів ще немає</div><button class="primary" onclick="openNew()">${I.plus}Створити перший</button></div>`;}
function filterProjects(){
 const q=$("projectSearch").value.trim().toLocaleLowerCase("uk");
 for(const c of $("side").children)c.classList.toggle("filtered",!c.title.toLocaleLowerCase("uk").includes(q));
}
function renderSide(){$("side").innerHTML=PROJECTS.map(p=>`<div class="pcard ${p.id===CUR?"on":""}" role="button" tabindex="0" title="${esc(p.title)}" ${p.id===CUR?'aria-current="true"':""} onclick="select('${p.id}')">
 ${gameThumb(p.img,p.title)}<div><div class="pname">${esc(p.title)}</div>
 <div class="pmeta">${esc(shortEng(p.engine))}${p.twins&&p.twins.length?` · <span title="Той самий переклад, що й ${esc(p.twins.join(", "))}: копія з тим самим ідентифікатором">копія</span>`:""}</div>${pillHTML(p).replace('<span class="pill','<span id="pill-'+p.id+'" class="pill')}</div></div>`).join("");filterProjects();}
const gameNew=()=>{ED=edNew();STP=TKP=null;TKO={};GL.data={};GL.edit=GL.dictEdit=null;};  // another game: nothing of the last one stays in the editor and the glossary
async function select(id){if(CUR!==id&&tabHeld())return;
 if(CUR!==id)termDetach();
 const same=CUR===id;if(!same)gameNew();CUR=id;LAST_SIG="";try{localStorage.lastProject=id;}catch(e){}document.querySelectorAll(".pcard").forEach(c=>{const on=c.getAttribute("onclick")===`select('${id}')`;c.classList.toggle("on",on);if(on)c.setAttribute("aria-current","true");else c.removeAttribute("aria-current");});
 if(!same||!DET)$("main").innerHTML=skeleton();
 try{const d=await apiSure("/api/project?id="+encodeURIComponent(id));if(CUR!==id)return;DET=d;renderMain();}catch(e){if(CUR===id)$("main").innerHTML=`<div class="empty bad">${esc(e.message)}</div>`;}}

function renderMain(keepHero){STP=null;const d=DET,p=d.project,st=d.stats,im=d.images;
 const w=d.source_words?fmt(d.source_words)+" слів":"обсяг — після аналізу";
 const art=TAB==="overview"&&im.hero,oldBg=art&&keepHero&&document.querySelector(".hero .bg.in");
 const tb=()=>[...document.querySelectorAll(".toolbar button")],at=tb().indexOf(document.activeElement);  // the keyboard stays on the same tab or tool after the redraw
 const fill=TAB==="editor"||TAB==="claude";$("main").classList.toggle("fill",fill);
 $("main").innerHTML=`<div class="hero ${!art?"compact ":""}${oldBg?"":"loading"}"><div class="bg ${oldBg?"in":""}" id="herobg" ${oldBg?`style="background-image:url('${img(im.hero)}')"`:""}></div><div class="in">
  <h1>${art&&im.logo?fadeImg(im.logo,"logo",p.title):esc(p.title)}</h1>
  <div class="chips"><span class="chip">Рушій: <b>${esc(shortEng(p.engine)||"?")}</b></span><span class="chip">${esc((p.store||"").toUpperCase()||"тека")}${d.build?` · збірка <b>${esc(d.build)}</b>`:""}</span><span class="chip"><b>${w}</b></span></div>
  <div class="tools"><button class="ghost" onclick="openDir('game',this)" title="Відкрити теку гри в Провіднику">${I.folder}<span class="tl">Гра</span></button><button class="ghost" onclick="openDir('project',this)" title="Відкрити робочу теку проєкту">${I.folder}<span class="tl">Проєкт</span></button>
  <button class="ghost" onclick="busy(this,refreshDetails)" title="Перечитати дані проєкту">${I.refresh}<span class="tl">Оновити</span></button>
  <button class="ghost iconly" id="focus-in" onclick="focusMode(true)" title="Режим фокусу: лише ця вкладка (F11)" aria-label="Режим фокусу">${I.focus}</button></div></div></div>
 <div id="livebox"></div><div id="askbox"></div>
 <div class="focusbar"><b>${esc(p.title)}</b><span>${TAB==="claude"?"ШІ":({overview:"Огляд",strings:"Прогрес",gloss:"Глосарій",editor:"Редактор",check:"Перевірка",cost:"Витрати",release:"Реліз",settings:"Налаштування"})[TAB]}</span><span id="focusai"></span><button class="ghost out" id="focus-out" onclick="focusMode(false)">${I.x}Вийти з фокусу (F11)</button></div>
 <div class="toolbar"><nav class="tabs" aria-label="Розділи проєкту">${[["overview","Огляд"],["strings","Прогрес"],["gloss","Глосарій"],["editor","Редактор"],["check","Перевірка"],["cost","Витрати"],["release","Реліз"],["settings","Налаштування"]].map(([k,t])=>`<button class="tab ${TAB===k?"on":""}" ${TAB===k?'aria-current="page"':""} onclick="setTab('${k}')" ${k==="settings"?`title="${t}: хто перекладає, ключі API й ліміти" aria-label="${t}"`:""}>${k==="settings"?`${I.gear}<span class="tl">${t}</span>`:t}</button>`).join("")}</nav>
  ${clTabHTML()}
  <div id="stagebar"></div>
  <section class="stepsbox" id="stepsbox" aria-label="Етапи проєкту" hidden></section>
  </div>
 <div class="page" id="page"></div>`;
 if(!oldBg&&art){const pre=new Image();pre.onload=()=>{const b=$("herobg");if(!b)return;b.style.backgroundImage=`url('${img(im.hero)}')`;b.classList.add("in");b.parentElement.classList.remove("loading");};pre.src=img(im.hero);}
 else if(!art)document.querySelector(".hero").classList.remove("loading");
 if(at>=0&&tb()[at])tb()[at].focus({preventScroll:true});
 renderLive();
 (RENDER[TAB]||RENDER.overview)();}
function tabHeld(){  // something typed on this tab is not saved: stay, and say so
 if(TAB==="editor"&&edDirty()){toast("Спершу збережіть (Ctrl+Enter) або скасуйте (Esc) зміни в рядку");return true;}
 return TAB==="gloss"&&!!(GL.edit||GL.dictEdit)&&!confirmLeave();}
function setTab(k){if(TAB===k||tabHeld())return;if(TAB==="claude"){termDetach();chDetach();}
 if(k==="claude")PREV=TAB;TAB=k;renderMain(true);
 if(LIVE_TABS.has(k))refreshDetails(true);}  // shown from memory at once, then re-read: what changed meanwhile glows
