/* ---------------------------------------------------------------- string editor (Crowdin-like) */
const FL=[["all","Усі"],["todo","Неперекладені"],["done","Перекладені"],["warn","З попередженнями"],["reviewed","Змінені на перевірках"],["overrides","Ручні виправлення"],["mine","Мої правки"],["imp","Змінені після імпорту"],["clash","Різні правки людей"],["sugg","Чекають рішення"]];
const edNew=()=>({q:"",f:"all",g:"",p:"",rows:[],total:0,off:0,loading:false,sel:null,row:null,base:"",info:null,chkT:null,conflict:null,seq:0});
let ED=edNew();
/* A textarea turns every \r\n into \n, so its .value never equals a line stored with \r\n. edVal() is the text
 with the line's own line breaks back (the original's, if the translation has none): compare and save only this. */
const NL=/\r\n|\r|\n/g;
function edVal(){const t=$("eduk").value,nl=ED.base.match(NL)||(ED.row.en||"").match(NL)||[];let i=0;
 return t.replace(/\n/g,()=>nl[i++]||nl[0]||"\n");}
const edDirty=()=>!!($("eduk")&&ED.row&&ED.row.editable&&edVal()!==ED.base);
function plural(n,one,few,many){const a=n%10,b=n%100;return a===1&&b!==11?one:a>=2&&a<=4&&(b<12||b>14)?few:many;}
function edGo(g){if(TAB==="editor"&&edDirty())return toast("Спершу збережіть або скасуйте зміни");ED=edNew();ED.g=g;TAB="editor";renderMain(true);}
function edPart(p,f){if(tabHeld())return;ED=edNew();ED.p=p;ED.f=f;TAB="editor";renderMain(true);}  // p: a part (b07) or a whole check (review)
const edPartName=()=>{const p=tkFind(ED.p),s=(DET.tasks||[]).find(x=>x.key===(p?p.stage:ED.p));return p?`${s.title}, частина ${tkNum(p)}`:s?s.title:ED.p;};
const edFolds=new Set();
function edSection(key,title,body){
 return `<details data-panel="${key}" ${edFolds.has(key)?"":"open"} ontoggle="if(this.isConnected)edFolds[this.open?'delete':'add'](this.dataset.panel)"><summary>${title}</summary>${body}</details>`;
}
const edAxes={
 list:["Список рядків",285,850],num:["Номер рядка",52,130],src:["Оригінал",20,80],dock:["Довідка",200,850],
 pane:["Панель редагування",150,1600],text:["Поле перекладу",72,720],original:["Поле оригіналу",40,720]
};
const edSizes={};
try{
 const old=JSON.parse(localStorage.getItem("editorSizes")||"{}");
 for(const [key,[,lo,hi]] of Object.entries(edAxes))
  if(Number.isFinite(old[key])&&old[key]>=lo&&old[key]<=hi)edSizes[key]=old[key];
}catch{}
function edGrip(key){
 const [label,lo,hi]=edAxes[key],dir=["num","src","dock","list"].includes(key)?"vertical":"horizontal";
 return `<span class="ed-grip" onfocus="this.setAttribute('aria-valuenow',Math.round(edMeasure('${key}')))" id="grip-${key}" role="separator" tabindex="0" aria-label="${label}" aria-orientation="${dir}" aria-valuemin="${lo}" aria-valuemax="${hi}" title="${label} · Перетягніть або скористайтеся стрілками. Подвійний клік — скинути розмір" onpointerdown="edDrag(event,'${key}')" onkeydown="edSizeKey(event,'${key}')" ondblclick="edResize('${key}',null)"></span>`;
}
function edMeasure(key){
 const head=$("edbody").querySelector(".er-head").children;
 switch(key){
  case "src":return 100*head[1].offsetWidth/Math.max(1,head[1].offsetWidth+head[2].offsetWidth);
  case "num":return head[0].offsetWidth;
  case "list":return head[0].closest(".edrows").offsetWidth;
  case "dock":return $("edrefs").offsetWidth;
  case "pane":return $("edpane").offsetHeight;
  case "text":return $("eduk")?.offsetHeight||72;
  case "original":return $("ed-original")?.offsetHeight||40;
 }
}
function edSizeApply(){
 const body=$("edbody"),s=edSizes;
 function prop(key,value){body.style.setProperty("--"+key+"-size",value||"");}
 prop("list",s.list&&s.list+"px");
 prop("num",s.num&&"min("+s.num+"px,25%)");
 prop("src",s.src&&s.src+"fr");prop("uk",s.src&&(100-s.src)+"fr");
 prop("dock",s.dock&&"clamp(185px,"+s.dock+"px,100% - 360px)");
 prop("pane",s.pane&&s.pane+"px");
 body.classList.toggle("manual-height",!!s.pane);
 prop("original",s.original&&s.original+"px");
 body.classList.toggle("manual-original",!!s.original);
 edAutosize();
 for(const key in edAxes){
  const g=$("grip-"+key);if(g?.offsetWidth)g.setAttribute("aria-valuenow",Math.round(edMeasure(key)));
 }
}
function edSizeStore(){try{localStorage.editorSizes=JSON.stringify(edSizes);}catch{}}
function edResize(key,value,save=true){
 const [,lo,hi]=edAxes[key];
 if(value===null)delete edSizes[key];
 else edSizes[key]=Math.round(Math.max(lo,Math.min(hi,value)));
 edSizeApply();if(save)edSizeStore();
}
function edDelta(key,delta){
 if(key==="src"){
  const h=$("edbody").querySelector(".er-head").children;
  return delta*100/Math.max(1,h[1].offsetWidth+h[2].offsetWidth);
 }
 return ["list","num","text","original"].includes(key)?delta:-delta;
}
function edDrag(e,key){
 if(e.button!==0||!e.isPrimary)return;
 const g=e.currentTarget,axis=g.getAttribute("aria-orientation")==="vertical"?"clientX":"clientY",start=e[axis],base=edMeasure(key);
 g.setPointerCapture(e.pointerId);g.classList.add("moving");
 g.onpointermove=ev=>{if(ev.pointerId===e.pointerId)edResize(key,base+edDelta(key,ev[axis]-start),false);};
 g.onpointerup=g.onpointermove;
 g.onlostpointercapture=()=>{g.onpointermove=g.onpointerup=g.onlostpointercapture=null;g.classList.remove("moving");edSizeStore();};
}
function edSizeKey(e,key){
 const keys=e.currentTarget.getAttribute("aria-orientation")==="vertical"?["ArrowLeft","ArrowRight"]:["ArrowUp","ArrowDown"];
 if(!keys.includes(e.key)&&e.key!=="Home")return;
 e.preventDefault();e.stopPropagation();
 edResize(key,e.key==="Home"?null:edMeasure(key)+edDelta(key,(e.key===keys[0]?-1:1)*(e.shiftKey?32:10)));
}
function edDock(){
 ED.fold=!ED.fold;
 $("edbody").classList.toggle("fold",ED.fold);
 $("dockToggle").setAttribute("aria-expanded",String(!ED.fold));
}
const edLayoutLabel=()=>ED.stacked?"Список ліворуч":"Список зверху";
function edLayout(){
 ED.stacked=!ED.stacked;
 $("edbody").classList.toggle("columns",!ED.stacked);
 $("edLayout").textContent=edLayoutLabel();
 try{localStorage.editorStacked=String(ED.stacked);}catch{}
 edSizeApply();
}
function renderEditor(){
 try{ED.stacked=localStorage.editorStacked==="true";}catch{}
 if(ED.fold==null)ED.fold=$("main").clientWidth<=1000;
 $("page").innerHTML=`<div class="ed">
  <div class="ed-status">
   <span id="edprogress"></span><span id="edsaved" role="status"></span>
   <details id="ednotices" hidden><summary id="edsummary"></summary><div id="edinfo"></div></details>
   <button class="ghost" id="edLayout" onclick="edLayout()" title="Змінити розташування списку й перекладу">${edLayoutLabel()}</button>
   <button id="dockToggle" aria-expanded="${!ED.fold}" aria-controls="edrefs" onclick="edDock()" title="Довідкові мови, контекст, глосарій та історія">Довідка</button></div>
  <div class="edbody ${ED.stacked?"":"columns"} ${ED.fold?"fold":""}" id="edbody">${edGrip("list")}<div class="edrows">  <div class="edbar"><div class="srch"><input id="edq" aria-label="Пошук рядків" placeholder="Текст або ключ…" autocomplete="off" spellcheck="false" value="${esc(ED.q)}" oninput="edQ()" onkeydown="edQKey(event)">
   <button class="ghost iconly srbtn" title="Шукати" onmousedown="event.preventDefault()" onclick="$('edq').focus();edSearch()">${I.search}</button></div>
   <select id="edf" aria-label="Які рядки показати" onchange="ED.f=this.value;ED.q=$('edq').value;edLoad(true,ED.sel)"></select><select id="edg" aria-label="Розділ гри" onchange="ED.g=this.value;ED.q=$('edq').value;edLoad(true,ED.sel)" style="max-width:240px"></select>
   ${ED.p?`<button class="ghost" id="edp" style="border-color:var(--blue-line);background:var(--blue-bg);color:var(--blue-text)" title="Показати рядки всієї гри" onclick="ED.p='';ED.f='all';this.remove();edLoad(true,ED.sel)">${esc(edPartName())}<span style="margin-left:6px;display:inline-flex">${I.x.replace('class="ic"','class="ic" style="margin:0"')}</span></button>`:""}<span class="muted small" id="edcount"></span><button class="ghost" style="margin-left:auto" onclick="rpOpen()" title="Знайти й замінити в усьому перекладі (Ctrl+H)">${I.edit}Замінити…</button>
</div><div class="er-head"><span>№${edGrip("num")}</span><span>Оригінал${edGrip("src")}</span><span>Переклад</span></div><div class="edlist" id="edlist" role="listbox" aria-label="Рядки: стрілки — вибір, Enter — до перекладу" tabindex="0" onkeydown="edListKey(event)" onscroll="edScroll(this)"></div></div><div class="edpane" id="edpane"><div class="empty muted">Оберіть рядок</div></div><section id="edrefs" aria-label="Довідка до рядка"></section>${edGrip("dock")}${edGrip("pane")}</div></div>`;
 edSizeApply();
 DRAFT=edDraft();if(DRAFT){ED.sel=DRAFT.k;ED.q="";$("edq").value="";}
 edLoad(true,ED.sel);}
// A key alone is not unique across projects or even across two openings of the same row.
function edScope(row=true){
 const ed=ED,id=CUR,list=$("edlist"),field=$("eduk");
 return ()=>ED===ed&&CUR===id&&TAB==="editor"&&list?.isConnected&&(!row||field?.isConnected);
}
async function edLoad(reset,keep,quiet,stats=false){const live=edScope(false),ed=ED;if(!reset&&(ED.loading||ED.rows.length>=ED.total))return;const seq=++ED.seq;ED.loading=true;
 if(reset&&!stats){ED.off=0;if(!quiet)$("edlist").innerHTML=`<div class="muted small" style="padding:12px"><span class="spin"></span> Завантажую рядки…</div>`;}
 try{const r=await api(`/api/rows?id=${encodeURIComponent(CUR)}&q=${encodeURIComponent(ED.q)}&f=${ED.f}&g=${encodeURIComponent(ED.g)}&p=${encodeURIComponent(ED.p)}&o=${reset?0:ED.rows.length}&n=${stats?0:100}`);
  if(!live()||seq!==ed.seq)return;
  ED.total=r.total;ED.info=r;if(!stats)ED.rows=reset?r.rows:ED.rows.concat(r.rows);
  $("edf").innerHTML=FL.filter(([k])=>(k!=="imp"||r.imported)&&(k!=="clash"||r.counts.clash||ED.f==="clash")&&(k!=="sugg"||r.counts.sugg||ED.f==="sugg")).map(([k,t])=>`<option value="${k}" ${ED.f===k?"selected":""}>${t} (${fmt(r.counts[k])})</option>`).join("");
  const gs=r.groups.some(([g])=>g===ED.g)||!ED.g?r.groups:[[ED.g,null]].concat(r.groups);
  $("edg").innerHTML=`<option value="">Усі розділи</option>`+gs.map(([g,n])=>`<option value="${esc(g)}" ${ED.g===g?"selected":""}>${esc(g)}${n!=null?` (${fmt(n)})`:""}</option>`).join("");
  $("edcount").textContent=`${fmt(r.total)} ${plural(r.total,"рядок","рядки","рядків")}`;
  edInfo();if(stats)return;
  const L=$("edlist");if(reset&&!stats){L.innerHTML=ED.rows.map(edRowHTML).join("")||`<div class="muted small" style="padding:14px">Нічого не знайдено</div>`;L.scrollTop=0;}
  else L.insertAdjacentHTML("beforeend",r.rows.map((row,i)=>edRowHTML(row,ED.rows.length-r.rows.length+i)).join(""));
  if(reset){const k=keep&&(ED.rows.some(x=>x.id===keep)||DRAFT&&DRAFT.k===keep)?keep:(ED.rows[0]||{}).id;
   if(k&&!edDirty())edOpen(k,true);else if(!k&&!edDirty()){ED.sel=null;ED.row=null;$("edrefs").replaceChildren();$("edpane").innerHTML=`<div class="empty muted">Нічого не знайдено</div>`;}
   const on=document.querySelector(".er.on");if(on)on.scrollIntoView({block:"nearest"});}
 }catch(e){if(!live()||seq!==ed.seq)return;if(stats)return toast("Не вдалося оновити лічильники");$("edlist").innerHTML=`<div class="bad" style="padding:12px">${esc(e.message)}</div>`;}finally{if(seq===ed.seq)ed.loading=false;}}
async function edListKey(e){if(e.altKey||e.ctrlKey)return;const d=e.key==="ArrowDown"?1:e.key==="ArrowUp"?-1:0;
 if(d){e.preventDefault();ED.kb=true;try{await edStep(d);}finally{ED.kb=false;}}  // kb: the cursor stays in the list
 else if(e.key==="Enter"&&$("eduk")){e.preventDefault();e.stopPropagation();$("eduk").focus();}}
function edScroll(el){if(el.scrollTop+el.clientHeight>el.scrollHeight-400)edLoad(false);}
/* search: the list filters as you type (250 ms after the last key), Enter / the icon at once.
 The cursor stays in the field: edRenderPane does not take focus from #edq, polling never redraws the editor. */
function edQ(){const inp=$("edq");clearTimeout(sTimer);sTimer=setTimeout(()=>{if(inp?.isConnected&&inp.value!==ED.q)edSearch();},250);}
function edSearch(){clearTimeout(sTimer);const inp=$("edq");if(!inp)return;ED.q=inp.value;edLoad(true,ED.sel,true);}
function edQKey(e){if(e.key==="Enter"){e.preventDefault();e.stopPropagation();edSearch();}
 else if(e.key==="Escape")e.stopPropagation();}  // never let Esc here cancel the translation being edited
function hlq(s,q=ED.q){q=q.trim();s=esc(s);if(q.length<2)return s;const rx=x=>esc(x).replace(/[.*+?^${}()|[\]\\]/g,"\\$&").replace(/['’ʼ]/g,"['’ʼ]"),re=new RegExp([q,...q.split(/\s+/).filter(w=>w.length>2)].map(rx).join("|"),"gi");return s.replace(re,m=>`<mark>${m}</mark>`);}
function edRowHTML(r,index){const n=ED.rows[index]===r?index:ED.rows.indexOf(r),st=r.todo?"todo":r.warn?"warn":r.mine?"mine":"done";
 return `<div class="er ${st} ${ED.sel===r.id?"on":""}" role="option" id="er-${n}" aria-selected="${ED.sel===r.id}" data-k="${esc(r.id)}" onclick="edOpen(this.dataset.k)">
  <span class="er-num">${n+1} <span aria-hidden="true">${r.warn?"!":r.todo?"○":r.mine?"✎":"✓"}</span></span><div class="er-en">${r.en?hlq(r.en):'<span class="muted">—</span>'}</div>
  <div class="er-uk">${r.uk?hlq(r.uk):'<span class="muted">не перекладено</span>'}</div>
  <div class="er-tags">${r.mine?'<span class="tag mine">моя правка</span>':""}${r.ov&&!r.mine?'<span class="tag">виправлено вручну</span>':""}${r.rev?'<span class="tag">змінено на перевірці</span>':""}${r.warn?'<span class="tag warn">увага</span>':""}</div></div>`;}
/* the whole translation from the editor: start, go on, stop — whoever translates this game */
function aiRunHTML(todo){const l=DET&&DET.local;if(!l)return"";const a=DET.activity||{};
 const b=(t,js,label,cls="primary")=>`<div class="banner blue">${I.info}<span>${t}</span><button class="${cls}" onclick="${js}">${label}</button></div>`;
 if(l.running)return b(`${esc(who(l))} перекладає: ${fmt(l.done)} з ${fmt(l.total)} рядків.`,"locDo('stop',{},this)",I.pause+"Зупинити","ghost");
 if(l.done&&!l.merged)return b(`${esc(who(l))}: перекладено ${fmt(l.done)} з ${fmt(l.total)} рядків, але в переклад їх ще не додано.`,"locDo('merge',{},this)","Додати в переклад")+(l.done<l.total?b(`Лишилося рядків для ${l.provider==="ollama"?"локальної моделі":esc(l.ptitle)}: ${fmt(l.total-l.done)}.`,"locDo('start',{},this)","Продовжити","ghost"):"");
 if(!todo||a.live)return"";
 const t=`Неперекладених рядків: ${fmt(todo)}.`,ag=`<button class="%" onclick="claudeTask(todoPrompt(${todo}))" title="Нова сесія агента з готовим запитом: перекласти всі рядки без українського тексту, не чіпаючи готових і ваших правок">${I.term}Перекласти все з ШІ</button>`;
 const two=(txt,first,second)=>`<div class="banner blue">${I.info}<span>${txt}</span><div class="rowflex" style="gap:8px;flex-wrap:nowrap;margin-left:auto;flex:none">${first}${second}</div></div>`;
 const lb=lbl=>`<button class="primary" onclick="locDo('start',{},this)">${lbl}</button>`;
 if(l.mode==="local")return two(t+` Перекладає ${esc(pshort(l.ptitle))}.`,lb(l.done?`Продовжити: ${esc(pshort(l.ptitle))}`:`Перекласти: ${esc(pshort(l.ptitle))}`),ag.replace("%","ghost"));
 if(l.mode==="mixed"&&l.done<l.total)return two(t+` Інтерфейс, предмети й описи — ${esc(pshort(l.ptitle))}, діалоги й записки — агент.`,lb(`${l.done?"Продовжити":"Почати"}: ${esc(pshort(l.ptitle))}`),ag.replace("%","ghost"));
 return two(t,ag.replace("%","primary"),"");}
function edInfo(){const r=ED.info,a=DET&&DET.activity,box=$("edinfo");if(!r||!box)return;const out=[];
 if(!r.editable)out.push(`<div class="banner">${I.info}<span>${r.draft?"Переклад ще не зібрано — показую чернетки перекладачів (теки out), лише для перегляду.":"Перекладу ще немає — поки тут оригінал і довідкові мови."} Редагування з'явиться, коли ШІ збере translation_uk.json.</span></div>`);
 if(r.editable&&a&&a.live)out.push(`<div class="banner warn">${I.warn}<span>Якщо ШІ теж змінить цей рядок, ви зможете вибрати, яку версію зберегти.</span></div>`);
 if(r.unbuilt)out.push(`<div class="banner blue">${I.info}<span>${r.unbuilt} ${plural(r.unbuilt,"ваша правка ще не в грі: її","ваші правки ще не в грі: їх","ваших правок ще не в грі: їх")} записано в ${esc(r.file)} і ваш журнал правок, лишилося перезібрати мод.</span>${modBtn()}</div>`);
 const ai=aiRunHTML(r.counts&&r.counts.todo);if(ai)out.push(ai);
 const html=out.join("");if(box.innerHTML!==html)box.innerHTML=html;
 $("ednotices").hidden=!out.length;
 $("edsummary").textContent=r.unbuilt?"До збірки · "+fmt(r.unbuilt):!r.editable?"Про рядки":ai?"Дії з ШІ":"Спільні правки";
 $("edprogress").textContent=fmt(r.counts.done)+" / "+fmt(r.counts.all)+" перекладено";}
function edMark(k){ED.sel=k;document.querySelectorAll(".er.on").forEach(e=>{e.classList.remove("on");e.setAttribute("aria-selected","false");});const el=document.querySelector(`.er[data-k="${CSS.escape(k)}"]`);if(el){el.classList.add("on");el.setAttribute("aria-selected","true");$("edlist").setAttribute("aria-activedescendant",el.id);}}
async function edOpen(k,auto){const ed=ED,live=edScope(false);if(!auto&&ED.sel===k&&ED.row?.id===k)return;
 if(edDirty()){if(!auto)toast("Спершу збережіть (Ctrl+Enter) або скасуйте (Esc) зміни");return;}
 const request=ed.openRequest=Symbol();edMark(k);
 if(!ED.row)$("edpane").innerHTML=`<div class="muted small" style="padding:16px"><span class="spin"></span></div>`;
 try{const r=await api(`/api/row?id=${encodeURIComponent(CUR)}&k=${encodeURIComponent(k)}`);if(!live()||request!==ed.openRequest||ED.sel!==k)return;if(edDirty())return edMark(ED.row.id);ED.row=r;ED.base=r.uk;ED.conflict=null;edRenderPane();edRestore();}
 catch(e){if(!live()||request!==ed.openRequest||ED.sel!==k)return;if(edDirty())return edMark(ED.row.id);$("edrefs")?.replaceChildren();if($("edpane"))$("edpane").innerHTML=`<div class="bad" style="padding:16px">${esc(e.message)}</div>`;}}
const vis=s=>esc(s).replace(/(\{[^}]*\}|&lt;[^&]*?&gt;|%(?:\d+\$)?[sdifuvx](?![A-Za-zА-Яа-яІіЇїЄєҐґ])|\[\[[^\]]*\]\]|\\n)/g,'<span class="ph">$1</span>').replace(/\n/g,'<span class="nl">↵</span>\n');
function edRenderPane(){const r=ED.row;
 const refs=r.refs.map((x,i)=>`<div class="ep-lbl"><span class="lang">${esc(x.lang.toUpperCase())}</span>${esc(x.label)}<button class="ghost iconly" aria-label="Копіювати · ${esc(x.label)}" onclick="copy(ED.row.refs[${i}].text)">${I.copy}</button></div><div class="ep-src ref">${vis(x.text)}</div>`).join("");
 $("edrefs").innerHTML=edSection("refs","Довідкові мови",refs||'<span class="muted small">Для цього рядка інших перекладів немає</span>')

  +(r.en?edSection("memory","Пам’ять перекладів",`<button class="ghost mini" onclick="edMemory(this)">Знайти в інших проєктах</button><div id="tmResults" class="small"></div>`):"")
  +(r.hints.length?edSection("terms","Глосарій, персонажі, словник",`${r.hints.map(h=>`<div class="hint ${h.kind}"><span class="tag">${h.kind==="char"?"персонаж":h.kind==="dict"?"словник":"термін"}</span><span>${esc(h.text)}</span></div>`).join("")}`):"")
  +(r.history.length?edSection("history","Історія рядка",`${r.history.map((h,i)=>`<div class="hist"><div class="small rowflex"><b>${esc(h.stage)}</b>${h.t?` · <span class="muted">${esc(h.t)}</span>`:""}${r.editable&&h.uk&&h.uk!==r.uk?`<button class="ghost mini" style="margin-left:auto" onclick="edPut(ED.row.history[${i}].uk)" title="Поставити цей варіант у поле перекладу (ще не зберігає)">Узяти цей</button>`:""}${r.editable&&h.old&&h.old!==r.uk?`<button class="ghost mini" ${h.uk!==r.uk?"":`style="margin-left:auto"`} onclick="edPut(ED.row.history[${i}].old)" title="Поставити в поле текст, який був до цієї правки (ще не зберігає)">Повернути попередній</button>`:""}</div><div>${esc(h.uk)}</div>${h.why?`<div class="small muted">${esc(h.why)}</div>`:""}</div>`).join("")}`):"");
 $("edrefs").insertAdjacentHTML("afterbegin",'<button class="ghost mini ed-close" onclick="edDock()">Закрити довідку</button>');
 $("edrefs").insertAdjacentHTML("beforeend",edSection("checks","Перевірки",'<div id="edchecks" class="ep-checks"></div>')+edSection("ideas","Пропозиції ШІ",'<div id="edideas" class="small muted">Виберіть модель під перекладом, щоб отримати варіант.</div>'));
 $("edrefs").scrollTop=0;
 $("edpane").scrollTop=0;
 $("edpane").innerHTML=`<div class="ep">
  <div class="ep-head"><span class="ep-key" title="Ключ рядка">${esc(r.id)}</span><button class="ghost iconly mini" title="Скопіювати ключ" onclick="copy(ED.row.id)">${I.copy}</button>
   <span class="tag">${esc(r.group)}</span><span style="margin-left:auto"></span>
   <button class="ghost iconly" title="Попередній рядок (Alt+↑)" onclick="edStep(-1)">${I.up}</button><button class="ghost iconly" title="Наступний рядок (Alt+↓)" onclick="edStep(1)">${I.down}</button></div>
  <div><div class="ep-lbl">Англійська · оригінал<button class="ghost mini" onclick="copy(ED.row.en)">${I.copy}Скопіювати</button></div><div class="ep-src" id="ed-original">${r.en?vis(r.en):'<span class="muted">оригіналу немає в проєкті</span>'}</div>${edGrip("original")}</div>
  ${r.ctx.length?edSection("ctx","Контекст",`<div class="ep-ctx">${r.ctx.map(([k,v])=>`<span class="chip2"><span class="muted">${esc(k)}:</span> ${esc(v)}</span>`).join("")}</div>`):""}
  ${r.suggestions&&r.suggestions.length?`<div class="banner blue" style="display:block"><b>${r.role==="translator"?"Пропозиції чекають рішення редактора":"Пропозиції перекладачів"}</b>
   ${r.suggestions.map(v=>`<div class="rowflex small" style="margin-top:6px"><span style="flex:1"><b>${esc(v.mine?"Ви":v.by)}</b>${v.t?` <span class="muted">· ${esc(v.t)}</span>`:""}: ${esc(v.uk)}</span>${r.role!=="translator"&&r.editable?`<button class="ghost mini" onclick="edSugg(${esc(JSON.stringify(v.ref))},false,this)">Відхилити</button><button class="primary mini" onclick="edSugg(${esc(JSON.stringify(v.ref))},true,this)">Прийняти</button>`:""}</div>`).join("")}</div>`:""}
  ${r.clash&&r.editable?`<div class="banner warn" style="display:block"><b>Двоє змінили цей рядок водночас</b> — жоден не бачив правки іншого. Залишилася новіша; оберіть, яку лишити:
   ${r.clash.map((v,i)=>`<div class="rowflex small" style="margin-top:6px"><span style="flex:1"><b>${esc(v.by)}</b>${v.t?` <span class="muted">· ${esc(v.t)}</span>`:""}: ${esc(v.uk)}</span>${v.uk===r.uk?`<button class="ghost mini" onclick="edSettle(this)">Лишити цю</button>`:`<button class="ghost mini" onclick="edPut(ED.row.clash[${i}].uk)" title="Поставити в поле перекладу — тоді збережіть">Узяти цю</button>`}</div>`).join("")}</div>`:""}
  <div><div class="ep-lbl">Українська ${r.editable?"":`<span class="tag">${r.draft?"чернетка перекладача":"лише перегляд"}</span>`}<span id="edlen" style="margin-left:auto;text-transform:none;letter-spacing:0;font-weight:400"></span></div>
   <textarea id="eduk" aria-label="Переклад українською" aria-describedby="edchecks" lang="uk" spellcheck="false" ${r.editable?"":"readonly"} oninput="edInput()" placeholder="${r.editable?"Переклад…":""}">${esc(r.uk)}</textarea>
   ${edGrip("text")}<div id="edmsg" role="alert"></div>
   ${r.editable&&r.en?`<div class="ep-act"><span class="muted small">Перекласти:</span><button onclick="edAI('claude',this)" title="ШІ перекладе цей рядок за глосарієм гри. Витрачає трохи токенів. Нічого не зберігає.">ШІ</button>${DET.local&&DET.local.provider!=="ollama"?`<button onclick="edAI('local',this)" title="${esc(DET.local.ptitle)}${DET.local.model?" ("+esc(DET.local.model)+")":""} з вашим ключем: платите провайдеру за токени. Нічого не зберігає.">${esc(DET.local.ptitle.replace(/ \(.*\)$/,""))}</button>`:`<button onclick="edAI('local',this)" title="Модель на вашому комп'ютері, без токенів. Перший раз — до хвилини, поки модель завантажиться у відеокарту. Нічого не зберігає.">Локальна модель</button>`}</div>`:""}
   </div>
 </div>
   ${r.editable?`<div class="ep-act ep-save"><button class="primary" id="edsave" onclick="edSave(false,false)" disabled title="${r.role==="translator"?"Ви перекладач у спільній грі: правка стане пропозицією для редактора":""}">${I.check}${r.role==="translator"?"Запропонувати":"Зберегти"}</button><button id="ednext" onclick="edSave(false,true)" title="Ctrl+Enter">${r.role==="translator"?"Запропонувати й далі":"Зберегти й далі"}</button><button class="ghost" id="edcancel" onclick="edCancel()" disabled>Скасувати<span class="kbd">Esc</span></button><span class="muted small" style="margin-left:auto">Alt+↑/↓ — сусідні рядки</span></div>`:""}`;
 edInput(true);
 for(const key of ["text","original"])$("grip-"+key).setAttribute("aria-valuenow",edMeasure(key));
 if(r.editable&&!ED.kb&&document.activeElement!==$("edq")){const t=$("eduk");t.focus({preventScroll:true});t.setSelectionRange(t.value.length,t.value.length);}}
/* The text being typed survives a crash or an accidental close: one unsaved line per project in localStorage. */
let DRAFT=null;  // the draft found when the editor opened
function edDraft(){try{return JSON.parse(localStorage["draft:"+CUR]||"null");}catch(e){return null;}}
function edKeep(){if(DRAFT&&DRAFT.k===ED.row?.id)return;try{if(edDirty())localStorage["draft:"+CUR]=JSON.stringify({k:ED.row.id,base:ED.base,text:$("eduk").value});
 else{const d=edDraft();if(d&&ED.row&&d.k===ED.row.id)localStorage.removeItem("draft:"+CUR);}}catch(e){}}
function edRestore(){const d=DRAFT;if(!d||!ED.row||d.k!==ED.row.id)return;DRAFT=null;
 if(!ED.row.editable)return;
 const conflict=d.base!==ED.base;
 $("eduk").value=d.text;edInput();
 if(conflict&&edDirty()){
  ED.conflict=ED.base;
  $("edmsg").innerHTML=`<div class="conf"><b>Після створення чернетки файл змінився</b>
   <div>У полі перекладу залишено вашу чернетку. У файлі зараз</div><div class="ep-src">${vis(ED.base)||"Порожньо"}</div>
   <div class="ep-act"><button onclick="edTake()">Взяти версію з файлу</button><button onclick="copy($('eduk').value)">Скопіювати чернетку</button></div></div>`;
 }else if(edDirty())toast("Відновлено незбережений текст цього рядка (Esc — скасувати)");}
function edAutosize(){const t=$("eduk");if(!t)return;if(edSizes.text){t.style.height=edSizes.text+"px";return;}t.style.height="auto";t.style.height=Math.min(420,Math.max(72,t.scrollHeight+2))+"px";}
function edInput(first){const t=$("eduk");if(!t||!ED.row)return;edAutosize();const d=edDirty();edKeep();$("edsaved").textContent=d?"Чернетка":ED.row.editable?"Збережено":"Лише перегляд";
 if($("edsave")){$("ednext").disabled=!d;$("edsave").disabled=!d;$("edcancel").disabled=!d;}
 const en=ED.row.en||"",n=t.value.length,ratio=en.length?n/en.length:0,long=en.length&&en.length<60&&ratio>1.5;
 $("edlen").innerHTML=`<span class="${long?"warn":"muted"}">${n} / ${en.length} симв.${long?` · довший за оригінал на ${Math.round((ratio-1)*100)}% — чи влізе в кнопку?`:""}</span>`;
 clearTimeout(ED.chkT);ED.chkT=setTimeout(edCheck,first?0:450);}
async function edCheck(){const live=edScope(),t=$("eduk");if(!t||!ED.row)return;const text=edVal(),k=ED.row.id;let r;
 try{r=await api("/api/check",{id:CUR,k,text});}catch(e){return;}
 if(!live()||!ED.row||ED.row.id!==k||!$("eduk")||edVal()!==text)return;const out=[];
 r.problems.forEach(p=>out.push(`<div class="ck bad">${I.warn}${esc(p)}</div>`));
 if(r.spell){const low=r.spell.unknown.filter(w=>w[0]===w[0].toLowerCase()),cap=r.spell.unknown.filter(w=>w[0]!==w[0].toLowerCase());
  if(low.length)out.push(`<div class="ck warn">${I.book}Немає у словнику ВЕСУМ: ${low.map(w=>`<span class="w bad">${esc(w)}</span>`).join(" ")}<span class="muted">— описка, русизм чи неправильна форма?</span></div>`);
  if(cap.length)out.push(`<div class="ck">${I.book}Імена, яких немає у словнику: ${cap.map(w=>`<span class="w">${esc(w)}</span>`).join(" ")}<span class="muted">— звірте з глосарієм</span></div>`);
  if(r.spell.marked.length)out.push(`<div class="ck">${I.book}Розмовне чи застаріле: ${r.spell.marked.map(([w,tg])=>`<span class="w" title="${esc(tg)}">${esc(w)}</span>`).join(" ")}<span class="muted">— нормально в діалогах, підозріло в меню</span></div>`);}
 else if(!r.dict&&text.trim())out.push(`<div class="ck muted">${I.book}Словник недоступний — ${FIX()}</div>`);
 const gr=(r.mech||[]).concat(r.spell&&r.spell.gram||[]);if(gr.length)out.push(`<div class="ck warn">${I.warn}Граматика: ${gr.map(([w,x])=>`<span class="w bad" title="${esc(w)}">${esc(x)}</span>`).join(" ")}<span class="muted">— ${esc(gr[0][0])}</span></div>`);
 if(r.rusisms.length)out.push(`<div class="ck warn">${I.warn}Можливі русизми: ${r.rusisms.map(x=>`<span class="w" title="${esc(x.name)}">${esc(x.match)}</span>`).join(" ")}<span class="muted">— перевірте очима, бувають хибні збіги</span></div>`);
 if(!out.length&&text.trim())out.push(`<div class="ck ok">${I.check}Змінні й переноси на місці, у словнику все є, русизмів не видно</div>`);
 $("edchecks").innerHTML=out.join("");
 $("dockToggle").textContent=$("edchecks").querySelector(".bad,.warn")?"Довідка ⚠":"Довідка";}
async function edSugg(ref,ok,b){const live=edScope(),k=ED.row.id;
 try{const r=await busy(b,()=>api("/api/suggestion",{id:CUR,k,ref,accept:ok}));if(!live())return;toast(ok?"Прийнято":"Відхилено");if(ED.info&&r.unbuilt!=null){ED.info.unbuilt=r.unbuilt;edInfo();}edLoad(true,k,true);}catch(e){if(live())toast(e.message);}}
async function edSettle(b){const live=edScope(),k=ED.row.id;
 try{await busy(b,()=>api("/api/save",{id:CUR,k,uk:ED.row.uk,base:ED.row.uk,settle:true}));if(!live())return;toast("Лишилася ця версія");edLoad(true,k,true);}catch(e){if(live())toast(e.message);}}
async function edSave(force,next){
 const ed=ED;if(ed.saving)return;ed.saving=true;$("edsaved").textContent="Зберігаю…";
 const more=$("ednext");if(more)more.disabled=true;
 try{await edWrite(force,next);}finally{ed.saving=false;if(ed===ED&&more?.isConnected){$("edsave").disabled=more.disabled=!edDirty();$("edsaved").textContent=edDirty()?"Чернетка":"Збережено";}}
}
async function edWrite(force,next){const live=edScope(),t=$("eduk");if(!t||!ED.row||!ED.row.editable)return;const k=ED.row.id,uk=edVal();
 if(uk===ED.base){if(next)edStep(1);return;}
 const b=$("edsave");if(b)b.disabled=true;let res,j;
 try{res=await fetch(`/api/save?t=${TOKEN}`,{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},body:JSON.stringify({id:CUR,k,uk,base:ED.base,force:!!force})});j=await res.json();}
 catch(e){if(!live())return;toast("Не вдалося зберегти: "+e.message);if(b)b.disabled=false;return;}
 if(!live()||!ED.row||ED.row.id!==k)return;
 if(!res.ok&&edVal()!==uk){toast("Попередню правку не збережено. Перевірте поточний текст.");return;}
 if(res.status===409){ED.conflict=j.conflict;$("edmsg").innerHTML=`<div class="conf"><b>Поки ви редагували, цей рядок змінився у файлі</b> (мабуть, його поправив ШІ). Зараз у файлі:<div class="ep-src">${esc(j.conflict)||'<span class="muted">порожньо</span>'}</div>
   <div class="ep-act"><button onclick="edTake()">Взяти версію з файлу</button><button class="primary" onclick="ED.base=ED.conflict;edSave(${!!force},${!!next})">Записати мою</button></div></div>`;if(b)b.disabled=false;return;}
 if(res.status===422){$("edmsg").innerHTML=`<div class="conf"><b>Перевірка знайшла проблему</b> — гра може показати рядок неправильно:<ul>${j.problems.map(p=>`<li>${esc(p)}</li>`).join("")}</ul>
   <div class="ep-act"><button onclick="$('edmsg').innerHTML='';$('eduk').focus()">Виправити</button><button class="primary" onclick="edSave(true,${!!next})">Зберегти попри це</button></div></div>`;if(b)b.disabled=false;return;}
 if(!res.ok){toast(j.error||"Не вдалося зберегти");if(b)b.disabled=false;return;}
 if(j.suggested&&edVal()!==uk){toast("Пропозицію надіслано. Новіші зміни залишилися в полі.");return edLoad(true,k,true,true);}
 if(j.suggested){toast("Запропоновано: рядок зміниться, коли редактор чи координатор прийме пропозицію");const lr=ED.rows.find(x=>x.id===k);if(lr)lr.sugg=true;edCancel();await edLoad(true,k,true,true);if(live()){if(next)edStep(1);else edOpen(k,true);}return;}
 ED.base=uk;ED.row.uk=uk;$("edmsg").innerHTML="";
 const lr=ED.rows.find(x=>x.id===k);if(lr){Object.assign(lr,{uk,todo:!uk.trim(),mine:true,ov:true,warn:!!force});const el=document.querySelector(`.er[data-k="${CSS.escape(k)}"]`);if(el)el.outerHTML=edRowHTML(lr);}
 if(ED.info&&j.unbuilt!=null){ED.info.unbuilt=j.unbuilt;edInfo();}
 toast(j.unchanged?"Без змін":"Збережено");edInput(true);
 const target=ED.rows[ED.rows.findIndex(r=>r.id===k)+1]?.id;
 if(ED.f!=="all"||ED.q){
  if(!edDirty())return edLoad(true,next?target:k,true);
 }
 await edLoad(true,k,true,true);
 if(next&&live()&&!edDirty()&&ED.sel===k)edStep(1);}
function edCancel(){const t=$("eduk");if(!t)return;t.value=ED.base;$("edmsg").innerHTML="";edInput(true);}
async function edMemory(btn){
 const live=edScope(),box=$("tmResults"),row=ED.row;
 try{
  const hits=await busy(btn,()=>api("/api/memory/suggest?id="+encodeURIComponent(CUR)+"&k="+encodeURIComponent(row.id)));
  if(!live()||ED.row!==row||!box.isConnected)return;
  box.textContent=hits.length?"":"Сумісних перекладів не знайдено.";
  for(const hit of hits){
   const item=document.createElement("div");
   item.innerHTML=`<div class="muted">${esc(hit.project)} · ${hit.score?"збіг контексту":"збіг оригіналу"}</div><div class="ep-src">${vis(hit.uk)}</div>`;
   if(row.editable){
    const take=document.createElement("button");take.className="mini";take.textContent="Вставити";
    take.onclick=()=>{if(live()&&ED.row===row)edPut(hit.uk)};item.append(take);
   }
   box.append(item);
  }
 }catch(e){if(live())toast(e.message)}
}
async function edAI(engine,btn,fresh=false){const live=edScope(),k=ED.row.id,id=CUR,was=edVal();let r;
 try{r=await busy(btn,()=>api("/api/ai_row",{id,k,engine,fresh}));}catch(e){if(live())toast(e.message);return;}
 if(!live()||CUR!==id||TAB!=="editor"||!ED.row||ED.row.id!==k||!$("eduk"))return;  // the user has gone to another line
 if(edVal()!==was){toast("Ви змінили текст, поки ШІ перекладав, тож його варіант не вставлено");return;}
 $("edideas").innerHTML=`<div class="ep-src">${vis(r.uk)}</div><button class="mini" onclick="edPut(ED.idea)">Вставити варіант</button>${r.cached?`<button class="mini" onclick="edAI('claude',this,true)">Запитати заново</button>`:""}`;
 ED.idea=r.uk;edPut(r.uk);ED.aiWas=was;
 $("edmsg").innerHTML=`<div class="small muted rowflex" style="margin-top:4px"><span>Варіант: ${esc(r.by)}${r.usd?` (${usd(r.usd)})`:""}. ${edDirty()?"Ще не збережено.":"Такий самий, як зараз."}</span>${edDirty()?`<button class="ghost mini" onclick="edPut(ED.aiWas);$('edmsg').innerHTML=''">Повернути, що було</button>`:""}</div>`;}
function edPut(s){const t=$("eduk");if(!t)return;t.value=s;edInput();t.focus();}
function edTake(){const t=$("eduk");ED.base=ED.conflict;ED.row.uk=ED.conflict;t.value=ED.conflict;$("edmsg").innerHTML="";
 const lr=ED.rows.find(x=>x.id===ED.row.id);if(lr){lr.uk=ED.conflict;const el=document.querySelector(`.er[data-k="${CSS.escape(lr.id)}"]`);if(el)el.outerHTML=edRowHTML(lr);}edInput(true);}
async function edStep(dir){const live=edScope(false),sel=ED.sel;if(edDirty())return toast("Спершу збережіть (Ctrl+Enter) або скасуйте (Esc) зміни");
 let i=ED.rows.findIndex(x=>x.id===ED.sel)+dir;
 if(i>=ED.rows.length&&ED.rows.length<ED.total){await edLoad(false);}
 if(!live()||ED.sel!==sel)return;const r=ED.rows[i];if(!r)return;await edOpen(r.id);if(!live()||ED.sel!==r.id)return;const el=document.querySelector(`.er[data-k="${CSS.escape(r.id)}"]`);if(el)el.scrollIntoView({block:"nearest"});}
