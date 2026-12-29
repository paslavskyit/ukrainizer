/* «Глосарій»: glossary.md, characters.md and the video-game terms dictionary as tables, edited in place. The files stay the
   one source the skill and the pipeline read: a row here is a line there (gloss_set in studio.py) */
let GL={kind:"glossary",q:"",data:{},edit:null,dict:null,dictEdit:null};
function renderGloss(){const k=GL.kind,d=DET,sh=d.share,member=sh&&!sh.coord;
 $("page").innerHTML=`<div class="ed"><div class="edbar"><div class="srch" style="min-width:140px"><input id="glq" aria-label="Пошук термінів" placeholder="${k==="dict"?"Пошук у словнику ігрових термінів — англійською чи українською…":k==="memory"?"Пошук напису…":"Пошук: англійською чи українською…"}" autocomplete="off" spellcheck="false" value="${esc(GL.q)}" oninput="if((GL.edit||GL.dictEdit)&&!confirmLeave()){this.value=GL.q;return;}GL.q=this.value;clearTimeout(GL.t);GL.t=setTimeout(glDraw,180)"><button class="ghost iconly srbtn" title="Шукати" onclick="$('glq').focus()">${I.search}</button></div>
  <div class="seg" role="group" aria-label="Що показати">${[["glossary","Терміни гри"],["characters","Персонажі"],["dict","Словник"],["memory","Спільні написи"]].map(([x,t])=>`<button class="${k===x?"on":""}" aria-pressed="${k===x}" onclick="glKind('${x}')">${t}</button>`).join("")}</div>
  ${k==="memory"?"":k==="dict"?`<button class="ghost" onclick="dictNew()">${I.plus}Новий термін</button>`:member?`<button class="ghost" onclick="propOpen(this)">${I.plus}Запропонувати термін</button>`:`<button class="ghost" onclick="glNew()">${I.plus}${k==="characters"?"Персонаж":"Термін"}</button><button class="ghost" onclick="glText()">${I.edit}Як текст…</button>`}</div>
  ${member&&k!=="dict"&&k!=="memory"?`<div class="banner blue">${I.info}<span>Глосарій цієї гри змінює координатор — ${esc(sh.coordinator)}. Ви можете запропонувати термін: він побачить пропозицію в «Огляді».</span></div>`:""}
  <div id="glbody"><span class="spin"></span></div></div>`;
 glLoad();}
function glOpen(k){GL.kind=k;GL.q="";GL.edit=null;if(TAB==="gloss")renderGloss();else setTab("gloss");}
function glKind(k){if((GL.edit||GL.dictEdit)&&!confirmLeave())return;GL.kind=k;GL.edit=null;GL.dictEdit=null;renderGloss();}
const confirmLeave=()=>{toast("Спершу збережіть або скасуйте правку рядка");return false;};
async function glLoad(){const k=GL.kind,pid=CUR;
 try{if(k==="memory")GL.mem=await api("/api/memory");else if(k==="dict")GL.dict=await api(`/api/dict?q=${encodeURIComponent(GL.q)}`);else{const r=GL.data[k]=await api(`/api/glossary?id=${encodeURIComponent(pid)}&kind=${k}`);if(CUR===pid&&DET)DET.proposals=r.proposals;}}
 catch(e){if($("glbody"))$("glbody").innerHTML=`<span class="warn">${esc(e.message)}</span>`;return;}
 if(pid===CUR&&TAB==="gloss"&&GL.kind===k)glDraw();}
function glMatch(cells){const ws=GL.q.toLowerCase().split(/\s+/).filter(Boolean);if(!ws.length)return true;const t=cells.join(" ").toLowerCase();return ws.every(w=>t.includes(w));}
function glDraw(){const b=$("glbody");if(!b)return;if(GL.kind==="memory"){memDraw();return;}if(GL.kind==="dict"){if(!GL.dictEdit)dictLoad();else dictDraw();return;}
 const g=GL.data[GL.kind],member=DET.share&&!DET.share.coord;if(!g)return;
 if(!g.exists){b.innerHTML=glAsk()+`<div class="card"><div class="muted">${GL.kind==="characters"?"Персонажів ще немає: ШІ складе characters.md під час аналізу. Можна почати й самому.":"Глосарію ще немає: ШІ складе glossary.md перед перекладом. Можна почати й самому."}</div>${member?"":`<div class="rowflex" style="margin-top:10px"><button class="primary" onclick="glNew()">${I.plus}${GL.kind==="characters"?"Додати персонажа":"Додати термін"}</button></div>`}</div>`;return;}
 const q=GL.q.trim();let shown=0;
 const html=g.sections.map((sec,si)=>{const tabs=sec.tables.map((t,ti)=>{const rows=t.rows.filter(r=>glMatch(r.cells));shown+=rows.length;if(q&&!rows.length)return"";
   return `<table class="gl"><thead><tr>${t.head.map(h=>`<th>${mdInline(h)}</th>`).join("")}<th class="use" title="Скільки рядків гри мають цей термін; «інакше» — перекладені без цього українського слова">У грі</th><th class="act"><span class="vh">Дії</span></th></tr></thead><tbody>
    ${rows.map(r=>glRow(si,ti,t,r,member)).join("")}
    ${!member&&!q?(GL.edit&&GL.edit.add===`${si}:${ti}`?glEditRow(t,{cells:[]},`${si}:${ti}`):`<tr><td colspan="${t.head.length+2}"><button class="ghost mini" onclick="glAdd(${si},${ti})">${I.plus}Додати рядок</button></td></tr>`):""}</tbody></table>`;}).join("");
  if(q&&!tabs||!sec.text&&!sec.tables.length)return"";  // a heading with nothing under it (the file's title)
  const notes=!q&&sec.text?`<details class="glnotes" ${sec.tables.length?"":"open"}><summary>${sec.tables.length?"Нотатки й правила розділу":"Текст розділу"}</summary><div class="md">${mdBlock(sec.text)}</div></details>`:"";
  return `<div class="card glsec"><h2>${mdInline(sec.title||"Вступ")}${sec.tables.length?` <span class="muted">· ${sec.tables.reduce((a,t)=>a+t.rows.length,0)}</span>`:""}</h2>${tabs}${notes}</div>`;}).join("");
 b.innerHTML=glAsk()+(html||`<div class="card muted">Нічого не знайдено${q?` за «${esc(q)}»`:""}.</div>`)+`<div class="small muted" style="margin:4px 2px 12px">Файл: ${esc(g.file||"")}. Що тут змінюєте — одразу в ньому: ШІ, помічники й підказки в «Редакторі» беруть терміни звідти.</div>`;}
/* terms the AI asks about (ask.py terms): a button for every variant, the AI's own first; the answer goes into glossary.md at once */
const askedTerms=d=>(d.proposals||[]).filter(x=>x.ai&&x.state==="open");
function glAsk(){const xs=GL.kind==="glossary"?askedTerms(DET):[],coord=!DET.share||DET.share.coord;if(!coord)return"";
 if(!xs.length)return GL.told===CUR?`<div class="card" id="glask"><div class="rowflex"><span style="flex:1">${ST("check")} Усі терміни вирішено, глосарій оновлено.${stgIdle()?" ШІ чекає, щоб іти далі.":""}</span>${stgIdle()?`<button class="primary" onclick="GL.told='';stgGo(this)">${I.play}Продовжити</button>`:""}</div></div>`:"";
 return `<div class="card" id="glask"><div class="rowflex" style="margin-bottom:4px"><h2 style="margin:0;flex:1">ШІ питає про терміни · ${xs.length}</h2><button onclick="glAskAll(this)" title="Для кожного терміна — перший варіант, той, що радить ШІ">Прийняти всі, що радить ШІ</button></div>
  ${xs.slice().sort((a,b)=>a.t<b.t?-1:a.t>b.t?1:0).map(x=>`<div class="askt" data-pid="${esc(x.pid)}"><div class="t"><b>${esc(x.en)}</b>${x.why?`<div class="small muted">${esc(x.why)}</div>`:""}</div><div class="v">${[x.uk,...x.alt].map((v,i)=>`<button class="${i?"":"rec"}" onclick="glAskDo(this,${i})" ${i?"":'title="Радить ШІ"'}>${i?"":I.check}${esc(v)}</button>`).join("")}<input aria-label="Свій варіант: ${esc(x.en)}" lang="uk" maxlength="200" placeholder="Свій варіант" onkeydown="if(event.key==='Enter')glAskDo(this,-1)"></div></div>`).join("")}</div>`;}
async function glAskDo(e,i){const pid=e.closest(".askt").dataset.pid,x=DET.proposals.find(p=>p.pid===pid),uk=i<0?e.value.trim():[x.uk,...x.alt][i];if(!uk)return;return glAskPost(e,()=>api("/api/decide",{id:CUR,pid,accept:true,uk}),`${x.en} → ${uk}`);}
const glAskAll=b=>glAskPost(b,()=>api("/api/decide/all",{id:CUR}),"Прийнято");
async function glAskPost(b,go,done){if(GL.edit)return confirmLeave();const id=CUR,at=[...document.querySelectorAll("#glask .askt")].indexOf(b.closest(".askt"));try{const r=await (b.tagName==="BUTTON"?busy(b,go):go());if(CUR!==id)return;DET.proposals=r.proposals;GL.told=askedTerms(DET).length?"":id;toast(done);if(TAB!=="gloss")return;await glLoad();const n=document.querySelectorAll("#glask .askt"),t=n[Math.min(Math.max(at,0),n.length-1)]||$("glask"),f=t&&t.querySelector("button");if(f)f.focus();}catch(e){toast(e.message);}}
/* labels two or more games share: what is ticked, every new game gets without a translator (memory.py) */
function memDraw(){const b=$("glbody"),r=GL.mem;if(!b||!r)return;const q=GL.q.trim().toLowerCase(),xs=r.rows.map((x,i)=>[x,i]).filter(([x])=>!q||(x.en+" "+x.uk.join(" ")).toLowerCase().includes(q)),n=r.rows.filter(x=>x.on).length;
 b.innerHTML=`<div class="card"><p style="margin:0 0 10px;max-width:76ch">Ці написи інтерфейсу є щонайменше у двох ваших іграх. Позначте ті, що завжди перекладаються однаково: у нових іграх їх заповнить програма, без перекладача й витрат. Уже запам'ятано: ${fmt(r.known)}.</p>
  ${r.rows.length?`<div class="rowflex" style="margin-bottom:8px"><button class="primary" id="mem-go" onclick="memSave(this)" ${n?"":"disabled"}>Запам'ятати вибрані${n?`: ${n}`:""}</button><span class="small muted">${r.total>r.rows.length?`Показано ${fmt(r.rows.length)} з ${fmt(r.total)}, спершу найчастіші`:""}</span></div>
  <table class="gl"><thead><tr><th style="width:36px"><span class="vh">Вибрати</span></th><th>Англійською</th><th>Українською</th><th class="use">Ігор</th></tr></thead><tbody>${xs.map(([x,i])=>`<tr class="row"><td><input type="checkbox" aria-label="Запам'ятати: ${esc(x.en)}" ${x.on?"checked":""} onchange="memTick(${i},this.checked)"></td><td>${esc(x.en)}</td><td><input id="mem-${i}" aria-label="Переклад: ${esc(x.en)}" lang="uk" maxlength="200" value="${esc(x.val??x.uk[0])}" oninput="GL.mem.rows[${i}].val=this.value;memTick(${i},true)">${x.uk.length>1?`<div class="small warn">у різних іграх: ${esc(x.uk.join(", "))}</div>`:""}</td><td class="use">${x.n}</td></tr>`).join("")}</tbody></table>`:`<span class="muted">${r.games<2?"Список з'явиться, коли буде дві перекладені гри.":"Нових спільних написів немає."}</span>`}</div>`;}
function memTick(i,on){GL.mem.rows[i].on=on;const c=$("mem-"+i).closest("tr").querySelector("[type=checkbox]");c.checked=on;const n=GL.mem.rows.filter(x=>x.on).length,b=$("mem-go");b.disabled=!n;b.textContent="Запам'ятати вибрані"+(n?": "+n:"");}
async function memSave(b){const items=GL.mem.rows.filter(x=>x.on).map(x=>({en:x.en,uk:(x.val??x.uk[0]).trim()}));try{GL.mem=await busy(b,()=>api("/api/memory",{items}));toast(`Запам'ятовано: ${items.length}`);if(TAB==="gloss"&&GL.kind==="memory")memDraw();}catch(e){toast(e.message);}}
function glUse(r){const u=r.use;if(!u)return"";const t=(r.cells[0]||"").split(/\s*[\/(—]/)[0].replace(/[`*]/g,"").trim();
 return `<button class="ghost mini" onclick="glFind(${esc(JSON.stringify(t))})" title="Відкрити ці рядки в «Редакторі»">${fmt(u.n)}${u.miss?` · <span class="warn">інакше ${fmt(u.miss)}</span>`:""}</button>`;}
function glFind(t){if(tabHeld())return;ED=edNew();ED.q=t;TAB="editor";renderMain(true);}
function glRow(si,ti,t,r,member){const id=`${si}:${ti}:${r.line}`;if(GL.edit&&GL.edit.id===id)return glEditRow(t,r,id);
 return `<tr class="row">${t.head.map((h,i)=>`<td>${mdInline(r.cells[i]||"")}</td>`).join("")}<td class="use">${glUse(r)}</td>
  <td class="act">${member?`<button class="ghost mini" onclick="propFill(${esc(JSON.stringify(r.cells))})" title="Запропонувати зміну координатору">Запропонувати</button>`:`<button class="ghost mini iconly" onclick="glEdit('${id}')" title="Змінити" aria-label="Змінити: ${esc(r.cells[0]||"")}">${I.edit}</button>`}</td></tr>`;}
function glEditRow(t,r,id){const n=Math.max(t.head.length,r.cells.length);
 return `<tr class="editing" id="gl-ed">${Array.from({length:n},(_,i)=>`<td><input data-i="${i}" aria-label="${esc(t.head[i]||"Колонка "+(i+1))}" value="${esc(r.cells[i]||"")}" spellcheck="false" onkeydown="if(event.key==='Enter')glSave();if(event.key==='Escape')glCancel()"></td>`).join("")}
  <td class="use"></td><td class="act"><button class="primary mini" onclick="glSave(this)">${I.check}Зберегти</button><button class="ghost mini" onclick="glCancel()">Скасувати</button>${r.line!=null?`<button class="ghost mini" onclick="glSave(this,true)" title="Видалити рядок з таблиці">${I.trash}</button>`:""}</td></tr>`;}
function glFindRow(id){const[si,ti,ln]=id.split(":").map(Number),g=GL.data[GL.kind],t=g.sections[si].tables[ti];return{t,r:t.rows.find(x=>x.line===ln)};}
function glEdit(id){if(GL.edit)return confirmLeave();GL.edit={id};glDraw();const i=document.querySelector("#gl-ed input");if(i)i.focus();}
function glAdd(si,ti){if(GL.edit)return confirmLeave();GL.edit={add:`${si}:${ti}`};glDraw();document.querySelector("#gl-ed input").focus();}
function glCancel(){GL.edit=null;glDraw();}
async function glSave(btn,del){const e=GL.edit;if(!e)return;const cells=[...document.querySelectorAll("#gl-ed input")].map(i=>i.value.trim()),g=GL.data[GL.kind]||{},lines=(g.text||"").split("\n");let body;
 if(e.add){const[si,ti]=e.add.split(":").map(Number),t=g.sections[si].tables[ti];body={op:"add",line:t.line,base:lines[t.line],cells};}
 else if(e.new)body={op:"new",cells};
 else{const{r}=glFindRow(e.id);body=del?{op:"del",line:r.line,base:lines[r.line]}:{op:"row",line:r.line,base:lines[r.line],cells};}
 if(!del&&!cells[0])return toast("Перша колонка не може бути порожньою");
 try{GL.data[GL.kind]=await busy(btn,()=>api("/api/glossary/set",{id:CUR,kind:GL.kind,...body}));GL.edit=null;glDraw();toast(del?"Рядок видалено":"Збережено в "+GL.data[GL.kind].file);}
 catch(x){toast(x.message);if(/змінився/.test(x.message)){GL.edit=null;glLoad();}}}
function glNew(){const g=GL.data[GL.kind];if(GL.edit)return confirmLeave();
 const si=g&&g.exists?g.sections.findIndex(x=>x.tables.length):-1;
 if(si<0){GL.edit={new:true};$("glbody").innerHTML=`<div class="card"><h2>${GL.kind==="characters"?"Новий персонаж":"Новий термін"}</h2><table class="gl"><thead><tr>${(GL.kind==="characters"?["Персонаж","Українською","Рід","Примітка"]:["EN","UK","Примітка"]).map(h=>`<th>${h}</th>`).join("")}<th></th><th></th></tr></thead><tbody>${glEditRow({head:GL.kind==="characters"?["Персонаж","Українською","Рід","Примітка"]:["EN","UK","Примітка"]},{cells:[]},"new")}</tbody></table></div>`;document.querySelector("#gl-ed input").focus();return;}
 GL.q="";$("glq").value="";glAdd(si,0);document.getElementById("gl-ed").scrollIntoView({block:"center"});}
/* one dialog for a whole file as text: glossary.md / characters.md, and the texts of a release */
let TXT={};
function txtOpen(title,text,note,save){TXT={save};$("m-gltext-h").textContent=title;$("gl-text").value=text;$("gl-note").textContent=note;openM("m-gltext",$("gl-text"));}
async function relEdit(file,label,b){const id=CUR;try{const r=await busy(b,()=>api(`/api/text?id=${encodeURIComponent(id)}&file=${file}`));txtOpen(label,r.text,"Файл "+file+" у теці релізу. ШІ й кнопка «Випустити» працюють із цим самим текстом.",async()=>{await api("/api/text",{id,file,text:$("gl-text").value,mtime:r.mtime});refreshDetails(true);});}catch(e){toast(e.message);}}
function glText(){const g=GL.data[GL.kind];txtOpen((g&&g.file)||(GL.kind==="characters"?"characters.md":"glossary.md"),g&&g.text||"","Markdown: розділи «## …», таблиці «| EN | UK | Примітка |». ШІ читає цей файл як є.",async()=>{GL.data[GL.kind]=await api("/api/glossary/set",{id:CUR,kind:GL.kind,op:"text",text:$("gl-text").value,mtime:g&&g.mtime});glDraw();});}
async function txtSave(b){try{await busy(b,TXT.save);closeM("m-gltext");toast("Збережено");}catch(e){toast(e.message);}}
function propFill(cells){propOpen();$("pr-en").value=(cells[0]||"").replace(/[`*]/g,"");$("pr-uk").value=(cells[1]||"").replace(/[`*]/g,"");$("pr-uk").focus();}
/* the dictionary: search, add to the game's glossary, own additions and corrections (dicts/videogame_terms/extra.csv) */
const dictUrl=o=>`/api/dict?q=${encodeURIComponent(GL.q)}&l=${encodeURIComponent(GL.q.trim()?"":GL.letter||"A")}&s=${encodeURIComponent(GL.section||"")}&o=${o||0}`;
async function dictLoad(){try{GL.dict=await api(dictUrl(0));}catch(e){toast(e.message);return;}dictDraw();}
async function dictMore(b){try{const r=await busy(b,()=>api(dictUrl(GL.dict.rows.length)));GL.dict.rows=GL.dict.rows.concat(r.rows);dictDraw();}catch(e){toast(e.message);}}
function dictLetter(l){GL.letter=l;GL.q="";if($("glq"))$("glq").value="";dictLoad();}
function dictSection(v){GL.section=v;dictLoad();}
function dictDraw(){const b=$("glbody"),r=GL.dict;if(!b||!r)return;const member=DET.share&&!DET.share.coord,e=GL.dictEdit;
 if(e&&e===GL.shown&&$("dc-en"))Object.assign(e,{en:$("dc-en").value,uk:$("dc-uk").value.split(";").map(s=>s.trim()),section:$("dc-sec").value,about:$("dc-about").value});  // what is typed outlives a redraw
 GL.shown=e;
 b.innerHTML=`${e?dictForm(e):""}<div class="card dict"><div class="small muted" style="margin-bottom:8px">«Відеоігрова та коловідеоігрова термінологія» (CC BY-NC-SA): ${fmt(r.all)} термінів, з них ваших доповнень і виправлень — ${fmt(r.own)}.</div>
  <div class="rowflex" style="flex-wrap:wrap;gap:3px;margin-bottom:8px">${GL.q.trim()?`<span class="small">Пошук «${esc(GL.q.trim())}»: знайдено ${fmt(r.total)}</span>`:Object.keys(r.letters).sort((a,b)=>a==="#"?-1:b==="#"?1:a.localeCompare(b)).map(l=>`<button class="${(GL.letter||"A")===l?"primary":"ghost"} mini" onclick="dictLetter('${l}')" title="${l==="#"?"Цифри й знаки":l}: ${r.letters[l]}" aria-pressed="${(GL.letter||"A")===l}">${l}</button>`).join("")}
   <select aria-label="Розділ словника" style="margin-left:auto;max-width:260px" onchange="dictSection(this.value)"><option value="">Усі розділи</option>${r.sections.map(x=>`<option ${GL.section===x?"selected":""}>${esc(x)}</option>`).join("")}</select></div>
  <table class="gl"><thead><tr><th>Англійською</th><th>Українською</th><th>Розділ</th><th class="act"><span class="vh">Дії</span></th></tr></thead><tbody>
  ${r.rows.map((x,i)=>`<tr class="row"><td><b>${esc(x.en)}</b>${x.own?` <span class="tag">ваш</span>`:""}${x.about?`<div class="about">${esc(x.about.length>220?x.about.slice(0,220)+"…":x.about)}</div>`:""}</td><td class="uk">${esc(x.uk.join("; "))}</td><td class="small muted">${esc(x.section)}</td>
   <td class="act">${!member?`<button class="ghost mini" onclick="dictToGloss(${i},this)" title="Дописати в таблицю термінів glossary.md цієї гри">У глосарій</button>`:""}<button class="ghost mini iconly" onclick="dictEditOpen(${i})" title="Змінити" aria-label="Змінити: ${esc(x.en)}">${I.edit}</button></td></tr>`).join("")}</tbody></table>
  ${r.total>r.rows.length?`<div class="rowflex" style="margin-top:8px"><span class="small muted">Показано ${fmt(r.rows.length)} з ${fmt(r.total)}</span><button class="ghost" onclick="dictMore(this)">Показати ще</button></div>`:""}</div>`;
 if(e)$("dc-en").focus();}
function dictForm(e){return `<div class="card" id="dictform"><h2>${e.orig?"Змінити термін словника":"Новий термін словника"}</h2><div style="display:grid;grid-template-columns:auto 1fr;gap:8px 10px;align-items:center">
  <label for="dc-en">Англійською</label><input id="dc-en" spellcheck="false" value="${esc(e.en||"")}"><label for="dc-uk">Українською</label><input id="dc-uk" lang="uk" value="${esc((e.uk||[]).join("; "))}" placeholder="кілька варіантів — через «;»">
  <label for="dc-sec">Розділ</label><input id="dc-sec" value="${esc(e.section||"Мої доповнення")}"><label for="dc-about">Опис</label><textarea id="dc-about" lang="uk" rows="2">${esc(e.about||"")}</textarea></div>
  <div class="rowflex" style="margin-top:10px"><span class="small muted" style="flex:1">Зберігається у ваших доповненнях (dicts/videogame_terms/extra.csv): сам словник лишається, як його зробили автори. Підказки в «Редакторі» й ШІ одразу бачать зміну.</span>${e.own?`<button class="ghost" onclick="dictSave(this,true)">${e.replaces?"Повернути як у словнику":"Видалити"}</button>`:""}<button onclick="GL.dictEdit=null;dictDraw()">Скасувати</button><button class="primary" onclick="dictSave(this)">${I.check}Зберегти</button></div></div>`;}
function dictNew(){GL.dictEdit={en:GL.q.trim(),uk:[]};dictDraw();}
function dictEditOpen(i){const x=GL.dict.rows[i];GL.dictEdit={...x,orig:x.en};dictDraw();}
async function dictSave(b,remove){const e=GL.dictEdit;
 try{GL.dict=await busy(b,()=>api("/api/dict/set",{orig:e.orig||"",en:$("dc-en").value,uk:$("dc-uk").value.split(";"),section:$("dc-sec").value,about:$("dc-about").value,remove:!!remove}));
  GL.dictEdit=null;if(!remove){GL.q=$("dc-en")?$("dc-en").value:GL.q;}dictDraw();toast(remove?"Прибрано з ваших доповнень":"Збережено");}catch(x){toast(x.message);}}
async function dictToGloss(i,b){const x=GL.dict.rows[i],id=CUR;
 try{const g=await api(`/api/glossary?id=${encodeURIComponent(id)}&kind=glossary`);  // as it is now: the AI or a colleague may have changed it
  const sec=g.exists?g.sections.find(s=>s.tables.some(t=>/^(en|англ)/i.test(t.head[0]||""))):null,t=sec&&sec.tables.find(t=>/^(en|англ)/i.test(t.head[0]||""));
  const body=t?{op:"add",line:t.line,base:g.text.split("\n")[t.line],cells:[x.en,x.uk[0],"зі словника ігрових термінів"]}:{op:"new",cells:[x.en,x.uk[0],"зі словника ігрових термінів"]};
  const r=await busy(b,()=>api("/api/glossary/set",{id,kind:"glossary",...body}));if(CUR===id)GL.data.glossary=r;toast(`«${x.en}» додано в глосарій${sec?` (розділ «${sec.title}»)`:""}`);}catch(e){toast(e.message);}}
