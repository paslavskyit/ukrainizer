/* ---------------------------------------------------------------- «Перевірка»: what looks wrong in the whole translation */
let CK=null,CKK="";  // CK: last answer of /api/quality, CKK: the kind shown
async function renderCheck(kind){const id=CUR;if(!CK||CK.id!==id){CK=null;$("page").innerHTML=`<div class="card"><span class="spin"></span> Перевіряю весь переклад…</div>`;}else ckDraw();
 try{const r=await api(`/api/quality?id=${encodeURIComponent(id)}&part=${rvPart()}`);if(CUR!==id||TAB!=="check")return;CK={...r,id};if(kind)CKK=kind;ckDraw();revWatch();}
 catch(e){if(CUR===id&&TAB==="check")$("page").innerHTML=`<div class="banner warn">${I.warn}<span>${esc(e.message)}</span></div>`;}}
const revText=n=>`${fmt(n)} ${plural(n,"рядок","рядки","рядків")}`;
/* Claude as a proofreader: started by the user, who sees the price first; watches itself while it runs */
let REVT=null,RVS="all",RVN="200",RVP=null;  // RVP {id, part}: the part chosen in «Прогрес»
const rvPart=()=>RVP&&RVP.id===CUR?RVP.part:"";
function revHTML(){const a=CK.ai;if(!a)return"";const r=a.run,usd=x=>"$"+(x<1?x.toFixed(2):x.toFixed(1));
 if(r&&r.on)return `<div class="card" id="rev" style="margin-bottom:12px"><div class="rowflex"><span class="spin"></span><span>ШІ читає переклад: ${fmt(r.done)} з ${fmt(r.total)} · зауважень: ${fmt(r.found)} · ≈ ${usd(r.usd)}</span><button class="ghost" style="margin-left:auto" ${r.stop?"disabled":""} onclick="revDo('stop',this)">${I.pause}${r.stop?"Закінчую розпочате…":"Зупинити"}</button></div>${bar(r.total?r.done/r.total:0)}</div>`;
 const pt=a.part&&rvPart()&&tkFind(rvPart()),pn=pt?`${DET.tasks.find(s=>s.key===pt.stage).title}, частина ${tkNum(pt)}`:"",read=pt&&!a.part[0];if(RVS==="part"&&(!pt||read)){RVS="all";RVN="200";}if(RVS==="local"&&!a.local[0])RVS="all";const[n,w]=a[RVS],lim=+RVN||n,m=Math.min(lim,n),cost=n?a.usd*w*m/n:0;
 const last=(read?`<div class="small muted" style="margin-top:6px">«${esc(pn)}»: ШІ вже прочитав усі її рядки в теперішньому вигляді.</div>`:"")+(r?`<div class="small ${r.error||r.failed?"warn":"muted"}" style="margin-top:6px">${r.error?esc(r.error):`Прочитано ${revText(r.done)}, зауважень: ${fmt(r.found)}, ≈ ${usd(r.usd)}.${r.failed?` Не вдалося прочитати ${revText(r.failed)} — запустіть ще раз.`:""}`}</div>`:"");
 if(!n)return `<div class="card" id="rev" style="margin-bottom:12px"><span class="ok">${ST("check")} ШІ прочитав увесь переклад у його теперішньому вигляді.</span>${last}</div>`;
 const op=(v,c,t)=>`<option value="${v}" ${v===c?"selected":""}>${t}</option>`;
 return `<div class="card" id="rev" style="margin-bottom:12px"><div class="rowflex"><b style="font-weight:600">Прочитати з ШІ</b>
  <select aria-label="Які рядки" onchange="RVS=this.value;ckDraw()">${op("all",RVS,`Усе, чого ще не читав (${fmt(a.all[0])})`)}${pt&&!read?op("part",RVS,`${esc(pn)} (${fmt(a.part[0])})`):""}${a.local[0]?op("local",RVS,`Лише після локальної моделі (${fmt(a.local[0])})`):""}</select>
  <select aria-label="Скільки" onchange="RVN=this.value;ckDraw()">${op("200",RVN,"перші 200")}${op("1000",RVN,"перші 1000")}${op("0",RVN,"усі")}</select>
  <button class="primary" onclick="revDo('start',this)">${I.search}Почати · ≈ ${usd(cost)}</button></div>
  <div class="small muted" style="margin-top:6px">ШІ звіряє переклад з оригіналом і глосарієм: зміст, відмінки й рід, русизми, терміни. Сам нічого не змінює. Ціна: ${agentCost()}.</div>${last}</div>`;}
async function revDo(what,btn){const id=CUR;try{const a=await busy(btn,()=>api("/api/review/"+what,{id,scope:RVS==="part"?rvPart():RVS,limit:+RVN}));if(CK&&CK.id===id)CK.ai=a;}catch(e){toast(e.message);return;}if(TAB==="check"&&CUR===id){if(what==="start"&&!(CK.ai.run&&CK.ai.run.on))return renderCheck("ai");ckDraw();}revWatch();}
function revWatch(){clearTimeout(REVT);if(!CK||!CK.ai||!CK.ai.run||!CK.ai.run.on)return;const id=CK.id;
 REVT=setTimeout(async()=>{let a;try{a=await api(`/api/review?id=${encodeURIComponent(id)}&part=${rvPart()}`);}catch(e){return revWatch();}if(!CK||CK.id!==id)return;CK.ai=a;
  if(TAB==="check"&&CUR===id){if(a.run&&a.run.on){const b=$("rev");if(b)b.outerHTML=revHTML();}else renderCheck("ai");}revWatch();},2500);}
async function ckFix(i,btn){const x=CK.items[i];try{await busy(btn,()=>api("/api/save",{id:CK.id,k:x.key,uk:x.fix,base:x.base}));}catch(e){toast(e.message);return;}
 x.ok=true;CK.kinds.find(k=>k.key===x.kind).count--;toast("Виправлено");if(TAB!=="check")return;const m=$("main"),y=m.scrollTop;ckDraw();m.scrollTop=y;}
const CKH={ai:"Помилки, які знайшов ШІ, з готовим виправленням. Можна прийняти, поправити в редакторі або лишити як є.",gram:"Неузгоджені слова, хибний відмінок після прийменника, слово двічі, інше число, лишена англійська. Бувають поодинокі хибні збіги.",tags:"Гра може показати такий рядок неправильно. Варто виправити перед релізом.",spell:"Описка, русизм, неправильна форма — або вигадане слово гри. Імена з великої літери тут не показано.",
 rus:"Бувають хибні збіги: дивіться речення, а не лише слово.",same:"Однаковий англійський напис перекладено по-різному. Часом так і треба: порівняйте, де стоїть кожен варіант. Клік по місцю відкриває цей рядок.",long:"Короткі написи, помітно довші за оригінал: чи влізуть у кнопку?"};
function ckDraw(){const K=CK.kinds;if(!K.some(k=>k.key===CKK)||CKK==="ai"&&!K.find(k=>k.key==="ai").count&&!CK.items.some(x=>x.kind==="ai"))CKK=(K.find(k=>k.count)||K[0]).key;
 const all=CK.items.filter(x=>x.kind===CKK),L=all.filter(x=>!x.ok),hid=all.length-L.length,tot=K.reduce((a,k)=>a+k.count,0),n=K.find(k=>k.key===CKK).count;
 const mark=(s,w)=>CKK==="spell"||CKK==="rus"?hlq(s,w):esc(s);
 const LN={pl:"польською",cs:"чеською",ru:"російською"};
 const spot=(i,p)=>`<div class="spot"><button class="rowlink" onclick="ckOpen(${i},this.dataset.k)" data-k="${esc(p.id)}" title="Відкрити в редакторі"><b>${esc(p.group)}</b>${p.group===p.id?"":` <span class="spot-id">${esc(p.id)}</span>`}</button>
   ${p.ctx?`<div class="muted">${esc(p.ctx)}</div>`:""}${p.ref?`<div><span class="muted">${LN[p.lang]}:</span> ${esc(p.ref)}</div>`:""}${p.before?`<div><span class="muted">перед ним:</span> ${esc(p.before)}</div>`:""}${p.after?`<div><span class="muted">після нього:</span> ${esc(p.after)}</div>`:""}</div>`;
 const forms=(i,x)=>x.forms.map(f=>{const rest=f.places.slice(2),hidden=f.n-f.places.length;return `<div class="variant"><div class="variant-h">${esc(f.uk)} <span class="muted small">${fmt(f.n)} ${plural(f.n,"рядок","рядки","рядків")}</span></div>${f.places.slice(0,2).map(p=>spot(i,p)).join("")}
   ${rest.length?`<details><summary>Ще ${fmt(f.n-2)}</summary>${rest.map(p=>spot(i,p)).join("")}${hidden>0?`<div class="muted spot">і ще ${fmt(hidden)}: усі разом — кнопка «Виправити»</div>`:""}</details>`:""}</div>`;}).join("");
 const line=(i,r,x,mark)=>`<div class="spot"><button class="rowlink spot-at" onclick="ckOpen(${i},this.dataset.k)" data-k="${esc(r.id)}" title="${esc(r.id)} — відкрити в редакторі">${esc(r.group)}</button><div>${mark(r.uk,x.label)}</div><div class="muted">${esc(r.en)}</div></div>`;
 const lines=(i,x,mark)=>{const rest=x.rows.slice(2),hidden=x.n-x.rows.length;return x.rows.slice(0,2).map(r=>line(i,r,x,mark)).join("")+(rest.length?`<details><summary>Ще ${fmt(x.n-2)}</summary>${rest.map(r=>line(i,r,x,mark)).join("")}${hidden>0?`<div class="muted spot">і ще ${fmt(hidden)}: усі разом — кнопка «Виправити»</div>`:""}</details>`:"");};
 const fixed=(i,x)=>{const[o,n]=diffHL(x.base,x.fix),r=x.rows[0];return `<div class="spot"><button class="rowlink spot-at" onclick="ckOpen(${i},this.dataset.k)" data-k="${esc(r.id)}" title="${esc(r.id)} — відкрити в редакторі">${esc(r.group)}</button><div class="muted">${esc(r.en)}</div><div><span class="muted">зараз:</span> ${o}</div><div><span class="muted">пропонує:</span> ${n}</div></div>`;};
 const row=x=>{const i=CK.items.indexOf(x);return `<tr><td style="width:22%"><b style="font-weight:600;word-break:break-word">${esc(x.label)}</b>${x.note?`<div class="small muted">${esc(x.note)}</div>`:""}${x.n>1&&CKK!=="same"?`<div class="small muted">${fmt(x.n)} ${plural(x.n,"рядок","рядки","рядків")}</div>`:""}</td>
  <td class="small">${x.forms?forms(i,x):x.fix?fixed(i,x):lines(i,x,mark)}</td>
  <td class="check-actions">${x.fix?`<button onclick="ckFix(${i},this)" title="Записати запропонований текст у переклад">${I.check}Прийняти</button>`:""}<button class="ghost" onclick="ckOpen(${i})">${I.edit}Виправити</button><button class="ghost" onclick="ckOk(${i},this)" title="Більше не показувати${x.sum?", поки текст не зміниться":""}">${I.check}Залишити</button></td></tr>`;};
 $("page").innerHTML=`${revHTML()}<div class="rowflex" style="margin-bottom:12px;flex-wrap:wrap">${K.map(k=>`<button class="${k.key===CKK?"primary":"ghost"}" onclick="CKK='${k.key}';ckDraw()">${esc(k.name)} · ${k.key==="spell"&&!CK.dict?"—":fmt(k.count)}</button>`).join("")}</div>
 ${!tot&&CK.dict?`<div class="banner">${I.check}<span>Усе переглянуто, нових зауважень немає.</span></div>`:""}${CKK==="spell"&&!CK.dict?`<div class="banner warn">${I.warn}<span>Словник недоступний — ${FIX()}.</span></div>`:""}
 <div class="card"><div class="muted small" style="margin-bottom:8px">${L.length&&CKK!=="ai"?`<button class="ghost mini" style="float:right" onclick="ckClaude(this)" title="ШІ перечитає лише ці рядки й запропонує, що справді варто виправити">${I.term}Розібрати з ШІ</button>`:""}${CKH[CKK]}${hid?` Залишено як є: ${fmt(hid)} <button class="rowlink" style="text-decoration:underline" onclick="ckBack()">повернути</button>.`:""}${n>L.length?` Показано перші ${fmt(L.length)} з ${fmt(n)}.`:""}</div>
  ${L.length?`<table>${L.map(row).join("")}</table>`:n?"":`<span class="ok">${ST("check")} Тут усе гаразд</span>`}</div>`;}
function ckOpen(i,k){const x=CK.items[i],r=k&&x.forms?x.forms.flatMap(f=>f.places).find(p=>p.id===k):k?{id:k}:x.rows[0];ED.p="";ED.g="";ED.f="all";ED.q=k&&!x.forms?k:x.kind==="spell"||x.kind==="rus"?x.label:x.kind==="same"?r.en:r.id;ED.sel=r.id;TAB="editor";renderMain(true);}
async function ckOk(i,btn){const x=CK.items[i];try{await busy(btn,()=>api("/api/quality/ok",{id:CK.id,kind:x.kind,key:x.key,sum:x.sum}));}catch(e){toast(e.message);return;}
 x.ok=true;CK.kinds.find(k=>k.key===x.kind).count--;if(TAB!=="check")return;const m=$("main"),y=m.scrollTop;ckDraw();m.scrollTop=y;}
async function ckClaude(btn){const id=CK.id;try{const r=await busy(btn,()=>api("/api/quality/claude",{id,kind:CKK}));claudeTask(r.prompt,id);}catch(e){toast(e.message);}}
async function ckBack(){try{for(const x of CK.items.filter(x=>x.ok&&x.kind===CKK))await api("/api/quality/ok",{id:CK.id,kind:x.kind,key:x.key,on:false});}catch(e){toast(e.message);}renderCheck();}
function edGoFilter(f){ED.p="";ED.g="";ED.q="";ED.f=f;ED.sel=null;TAB="editor";renderMain(true);}
/* the task «translate all that is still untranslated» for the agent: a new session with this request (claudeTask) */
function todoPrompt(n){const p=DET.project,l=DET.local||{};
 return `Використай скіл ukrainizer для гри «${p.title}» (проєкт ${p.dir}): у перекладі лишилося ${n?fmt(n)+" ":""}рядків без українського тексту. Переклади їх усі: частини лише з відсутніх рядків (pipeline.py batches … --missing), помічники-перекладачі за глосарієм, потім merge і перевірки (QA, словник, русизми).`
  +(l.mode==="mixed"?` Користувач обрав «Агент + ${pshort(l.ptitle)}»: діалоги й записки — твої, решту віддай ${pshort(l.ptitle)} (частини bl*), як у сесії «Глосарій і переклад».`:"")
  +` Уже перекладених рядків і правок людей у ${APP} (журнали edits/) не чіпай. Наприкінці скажи, скільки перекладено і що лишилося.`;}
function buildPrompt(){const p=DET.project;return `Використай скіл ukrainizer для гри «${p.title}»: я виправив рядки в ${APP} (журнали правок edits/*.jsonl у робочій теці ${p.dir}; правки вже в translation_uk.json). Перевір їх (QA, словник, русизми), перезбери й встанови мод.`+(p&&DET.mod&&DET.mod.need==="teach"?` Наприкінці навчи ${APP} збирати цю гру без тебе: один скрипт у tools/, який з translation_uk.json збирає мод, з --install ставить його в гру, а з --test робить тестовий мод з позначкою [ЇҐЄ]; код виходу 0 — лише коли все вийшло. Перевір його запуском і запиши: project.py set <WORK> build "tools/build.py".`:"");}

let sTimer;function renderStrings(){const st=DET.stats,stg=st.stages,trp=st.words?st.tr_words/st.words:(st.tr_lines?1:0);
 const stp=k=>(DET.pipeline||[]).find(x=>x.key===k)||{};
 const sline=(name,n,k)=>{const s=stp(k),part=s.total?` ${s.done}/${s.total} частин`:"";
  if(s.state==="active")return `<div class="check"><span class="spin"></span><span class="lbl">${name}<span class="note" style="color:var(--yellow)">триває зараз${part}</span></span></div>`;
  if(s.state==="partial")return `<div class="check"><span class="warn">${ST("pause")}</span><span class="lbl">${name}<span class="note warn">призупинено${part}</span></span></div>`;
  return `<div class="check"><span class="${n===null?"muted":"ok"}">${ST(n===null?"ring":"check")}</span><span class="lbl">${name}<span class="note">${n===null?"ще не було":"змінено "+revText(n)+(st.lines?" ("+Math.round(100*n/st.lines)+"%)":"")}</span></span></div>`;};
 const todo=((DET.overview&&!DET.overview.error&&DET.overview.counts)||{}).todo;
 setPage(`${aiRunHTML(todo)}<div class="grid" style="margin-bottom:14px">
  <div class="card"><h2>Рядків</h2><div class="big">${fmt(st.lines)}</div><div class="muted small">з текстом для перекладу</div></div>
  <div class="card"><h2>Слів (англ.)</h2><div class="big">${st.has_source?fmt(st.words):"—"}</div><div class="muted small">українською: ${fmt(st.uk_words)}</div></div>
  <div class="card"><h2>Перекладено</h2><div class="big">${pct(trp)}</div>${bar(trp)}<div class="muted small" style="margin-top:4px">${fmt(st.tr_lines)} рядків · ${fmt(st.tr_words)} слів</div></div>
  <div class="card"><h2>Перевірки</h2>${sline("Літературна редактура",stg.edit,"edit")}${sline("Коректура",stg.proof,"proof")}${sline("Рід персонажів",stg.gender,"gender")}</div></div>
 ${tasksCard()}
 <div class="card"><div class="rowflex" style="margin-bottom:7px"><h2 style="margin:0;margin-right:auto">Розділи гри</h2><button class="primary" onclick="edGo('')">${I.edit}Відкрити редактор</button></div>
  <table><tr><th>Розділ <span class="muted" style="text-transform:none;letter-spacing:0;font-weight:400">— клік відкриває його в редакторі</span></th><th class="num">Рядків</th><th class="num">Слів</th><th style="width:34%">Перекладено</th></tr>
  ${st.groups.map(g=>{const x=g.words?g.tr_words/g.words:0,real=g.name!=="Інше";return `<tr class="${real?"grp":""}" ${real?`onclick="edGo(${esc(JSON.stringify(g.name))})"`:""}><td>${real?`<button class="rowlink" title="Відкрити в редакторі">${esc(g.name)}</button>`:esc(g.name)}</td><td class="num">${fmt(g.lines)}</td><td class="num">${fmt(g.words)}</td><td><div class="rowflex">${bar(x).replace('class="bar"','class="bar" style="flex:1"')}<span class="small muted">${pct(x)}</span></div></td></tr>`}).join("")}</table></div>`);}
