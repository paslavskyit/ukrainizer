// ---------------------------------------------------------------- the «ШІ» tab: a talk, or the built-in terminal; sessions
/* ---- the talk with the AI. studio/agents/ keeps it; the page shows it and asks for what has changed (/api/chat/events).
   A closed session opens for reading from its own transcript and costs nothing: the next message starts it again. */
const CHATS={},ASKS={};  // project id -> its talk on this page; card id -> what is chosen in it, but not sent yet
const chGet=pid=>CHATS[pid]||(CHATS[pid]={v:0,items:new Map(),info:null,sid:"",on:false,list:false,wait:false,started:null,txt:"",imgs:[],ctrl:null});
const chTalk=c=>!c.list&&(c.on||c.wait||c.items.size>0),chWorks=c=>!!(c.on&&c.info&&(c.info.state==="working"||c.info.state==="waiting"));
function keep(el,h){if(!el||el._h===h)return;const fs=()=>[...el.querySelectorAll("button,input,select,summary")],at=fs().indexOf(document.activeElement),open=[...el.querySelectorAll("details")].map(x=>x.open);
 el.innerHTML=h;el._h=h;el.querySelectorAll("details").forEach((x,i)=>{if(i<open.length)x.open=open[i];});if(at>=0&&fs()[at])fs()[at].focus({preventScroll:true});}
/* cards: the AI asks a question or for permission. The same card stands in the talk and, on every other tab, under the header of the game */
function askHTML(x,pid){const s=ASKS[x.rid]||(ASKS[x.rid]={sel:{},own:{},no:false,why:""}),on=x.state==="open",wrap=(h,b)=>`<div class="askc" data-rid="${esc(x.rid)}" data-pid="${esc(pid)}" role="group" aria-label="${h}"><div class="qh">${x.kind==="ask"?I.info:x.plan?I.file:I.warn}<span>${h}</span></div>${b}</div>`;
 if(!on){const gone=x.state==="gone";if(x.kind==="ask")return `<div class="askc done">${gone?"Запитання знято: ШІ пішов далі":x.state==="no"?"Ви не відповіли на запитання":x.questions.map(q=>`<div><span class="muted">${esc(q.question)}</span> <b>${esc((x.answers||{})[q.question]||"")}</b></div>`).join("")}</div>`;
  return `<div class="askc done"><details><summary>${gone?"Дозвіл уже не потрібен":x.plan?(x.state==="no"?"План відхилено":"План погоджено"):x.state==="no"?"Не дозволено":x.state==="always"?"Дозволено назавжди":"Дозволено"}: ${esc(x.title)}${x.text?` — «${esc(x.text)}»`:""}</summary>${x.plan?`<div class="md">${mdBlock(x.detail)}</div>`:`<pre>${esc(x.detail)}</pre>`}</details></div>`;}
 if(x.kind==="ask")return wrap("ШІ питає",x.questions.map((q,i)=>{const t=q.multi?"checkbox":"radio",n=esc(x.rid)+"-"+i,sel=s.sel[i]||[];
   return `<fieldset><legend>${esc(q.question)}${q.multi?` <span class="small muted" style="font-weight:400">можна кілька</span>`:""}</legend><div class="opts">${q.options.map((o,j)=>`<label class="opt"><input type="${t}" name="${n}" ${sel.includes(j)?"checked":""} onchange="askSel(this,${i},${j})"><span><b>${esc(o.label)}</b>${o.text?`<span class="small muted">${esc(o.text)}</span>`:""}</span></label>`).join("")}
    <label class="opt own"><input type="${t}" name="${n}" aria-label="Своя відповідь" ${sel.includes(-1)?"checked":""} onchange="askSel(this,${i},-1)"><input type="text" placeholder="Своя відповідь" aria-label="Своя відповідь: ${esc(q.question)}" maxlength="2000" value="${esc(s.own[i]||"")}" oninput="askOwn(this,${i})" onkeydown="if(event.key==='Enter'){event.preventDefault();askSend(this)}"></label></div></fieldset>`;}).join("")
  +`<div class="rowflex"><button class="primary" onclick="askSend(this)">Відповісти</button><button class="ghost" onclick="askDo(this,'no')" title="ШІ піде далі без вашої відповіді">Пропустити</button></div>`);
 return wrap(x.plan?"ШІ пропонує план":"ШІ просить дозволу",(x.plan?`<div class="md" style="margin-bottom:10px">${mdBlock(x.detail)}</div>`:`<div>${esc(x.title)}</div>${x.detail&&x.detail!==x.title?`<pre>${esc(x.detail)}</pre>`:""}`)
  +`<div class="rowflex" data-part="yes" ${s.no?"hidden":""} style="margin-top:8px"><button class="primary" onclick="askDo(this,'yes')">${x.plan?"Погодити план":"Дозволити"}</button>${x.always&&!x.plan?`<button class="wrapb" onclick="askDo(this,'always')">${esc(x.always)}</button>`:""}<button class="ghost" onclick="askNo(this,true)">${x.plan?"Змінити…":"Ні…"}</button></div>
  <div class="rowflex" data-part="no" ${s.no?"":"hidden"} style="margin-top:8px"><input type="text" aria-label="Що зробити натомість" placeholder="${x.plan?"Що змінити в плані":"Що зробити натомість (можна не писати)"}" maxlength="2000" value="${esc(s.why)}" oninput="ASKS[askEl(this).dataset.rid].why=this.value" onkeydown="if(event.key==='Enter'){event.preventDefault();askDo(this,'no')}"><button onclick="askDo(this,'no')">${x.plan?"Надіслати":"Не дозволяти"}</button><button class="ghost" onclick="askNo(this,false)">Назад</button></div>`);}
const askEl=e=>e.closest(".askc");
function askSel(e,i,j){const s=ASKS[askEl(e).dataset.rid],a=new Set(e.type==="radio"?[]:s.sel[i]||[]);if(e.checked)a.add(j);else a.delete(j);s.sel[i]=[...a];if(j===-1&&e.checked)e.parentElement.querySelector("input[type=text]").focus();}
function askOwn(e,i){const s=ASKS[askEl(e).dataset.rid],r=e.parentElement.querySelector("input:not([type=text])");s.own[i]=e.value;if(e.value.trim()&&!r.checked){r.checked=true;askSel(r,i,-1);}}
function askNo(e,on){const c=askEl(e);ASKS[c.dataset.rid].no=on;c.querySelector('[data-part="yes"]').hidden=on;const n=c.querySelector('[data-part="no"]');n.hidden=!on;(on?n:c.querySelector('[data-part="yes"]')).querySelector(on?"input":"button").focus();}
const askItem=(pid,rid)=>[...chGet(pid).items.values(),...((DET&&DET.activity&&DET.activity.asks)||[])].find(x=>x.rid===rid);
async function askPost(e,body){const c=askEl(e),pid=c.dataset.pid,rid=c.dataset.rid;c.querySelectorAll("button").forEach(b=>b.disabled=true);
 try{await api("/api/chat/answer",{id:pid,rid,...body});if(CUR===pid&&DET){DET.activity.asks=(DET.activity.asks||[]).filter(x=>x.rid!==rid);askBox();}if($("ch-in"))$("ch-in").focus();poll();}
 catch(x){toast(x.message);c.querySelectorAll("button").forEach(b=>b.disabled=false);poll();}}
function askSend(e){const c=askEl(e),x=askItem(c.dataset.pid,c.dataset.rid),s=ASKS[c.dataset.rid];if(!x)return;const ans={};
 x.questions.forEach((q,i)=>{ans[q.question]=(s.sel[i]||[]).slice().sort((a,b)=>a===-1?1:b===-1?-1:a-b).map(j=>j===-1?(s.own[i]||"").trim():q.options[j].label).filter(Boolean).join(", ");});
 const miss=x.questions.findIndex(q=>!ans[q.question]);if(miss>=0){toast(x.questions.length>1?"Дайте відповідь на кожне запитання":"Оберіть відповідь або напишіть свою");c.querySelectorAll("fieldset")[miss].querySelector("input").focus();return;}
 return askPost(e,{answers:ans});}
function askDo(e,what){return askPost(e,{do:what,text:what==="no"?ASKS[askEl(e).dataset.rid].why:""});}
function askBox(){const b=$("askbox");if(!b||!DET)return;const a=TAB==="claude"?[]:DET.activity.asks||[],k=a.map(x=>x.rid).join();if(b._k===k)return;b._k=k;b.innerHTML=a.map(x=>askHTML(x,CUR)).join("");}  // drawn once: polling must not take away what is being typed
/* items */
function chHTML(x,pid){if(x.kind==="user")return `<div class="me"><div>${x.images?`<span class="small muted">${I.file}Знімків екрана: ${x.images}</span>\n`:""}${esc(x.text)}</div></div>`;
 if(x.kind==="text")return `<div class="ai md">${mdBlock(x.text)}</div>`;
 if(x.kind==="work"){const l=x.steps.at(-1),n=x.steps.length,run=x.steps.some(s=>s.state==="run");
  return `<details class="wk"><summary>${run?`<span class="spin"></span>`:l.state==="bad"?ST("x"):ST("check")}<span class="tx">${esc(l.text)}</span>${n>1?`<span class="n">· ${n} ${plural(n,"дія","дії","дій")}</span>`:""}</summary><div>${x.steps.map(s=>{const t=`${s.state==="bad"?`<span class="warn">не вдалося:</span> `:""}${esc(s.text)}`;return s.full?`<details><summary>${t}</summary><pre>${esc(s.full)}</pre></details>`:`<p>${t}</p>`;}).join("")}</div></details>`;}
 if(x.kind==="note"){const w=x.why||"",login=/auth|oauth|login/.test(w)||/\/login|API key/i.test(x.text||"");
  return `<div class="nt ${x.bad?"bad":""}">${x.bad?I.warn:""}<span>${esc(x.text)}</span>${!x.bad?"":login?`<button onclick="agOpen()">Увійти…</button>`:/rate_limit|billing/.test(w)?`<button onclick="agOpen()">Агент…</button>`:/silent|crash|control/.test(w)?`<button onclick="chTerm()">${I.term}У терміналі</button>`:""}</div>`;}
 return x.kind==="ask"||x.kind==="allow"?askHTML(x,pid):"";}
function chPut(x,pid){const l=$("ch-list");let e=$("ci-"+x.n);if(x.kind==="void"){if(e)e.remove();return;}
 if(!e){e=document.createElement("div");e.id="ci-"+x.n;l.appendChild(e);}
 const open=[...e.querySelectorAll("details")].map(d=>d.open);e.innerHTML=chHTML(x,pid);e.querySelectorAll("details").forEach((d,i)=>{if(open[i])d.open=true;});}
function chApply(pid,r){const c=chGet(pid),fresh=c.started!==r.started,again=fresh&&c.v>0;if(fresh){c.started=r.started;c.items.clear();}
 if(again){c.v=0;c.started=null;return false;}  // another session by now: ask for all of it
 if(c.info&&c.info.state!==r.state)poll();  // the header and the list of games follow at once
 c.v=r.v;c.info=r;c.sid=r.session||c.sid;c.on=r.state!=="ended";c.wait=false;
 for(const x of r.items)c.items.set(x.n,x);for(const n of c.items.keys())if(n<r.first)c.items.delete(n);
 const l=$("ch-list");if(TAB!=="claude"||CUR!==pid||!l||l.dataset.pid!==pid||!chTalk(c))return true;
 if(fresh||l.dataset.list)chDraw(pid);
 else{const low=l.scrollHeight-l.scrollTop-l.clientHeight<80;for(const x of r.items)chPut(x,pid);[...l.children].forEach(e=>{if(+e.id.slice(3)<r.first)e.remove();});chFoot();if(low||r.items.some(x=>x.kind==="user"))l.scrollTop=l.scrollHeight;return true;}  // the line of the state takes its place first
 chFoot();l.scrollTop=l.scrollHeight;return true;}
async function chLoop(pid){const c=chGet(pid);if(c.ctrl)return;const ctrl=c.ctrl=new AbortController();
 try{for(;;){let r;try{const a=await fetch(`/api/chat/events?id=${encodeURIComponent(pid)}&from=${c.v}&t=${TOKEN}`,{headers:{"X-Token":TOKEN},signal:ctrl.signal});r=await a.json();if(!a.ok){c.on=false;break;}}
   catch(e){if(ctrl.signal.aborted)return;await new Promise(r=>setTimeout(r,1500));if(ctrl.signal.aborted)return;continue;}
   if(ctrl.signal.aborted)return;if(chApply(pid,r)&&r.state==="ended")break;}
  if(TAB==="claude"&&CUR===pid){CL=await api("/api/claude?id="+encodeURIComponent(pid));chFoot();clBar();}}
 catch(e){}finally{if(c.ctrl===ctrl)c.ctrl=null;}}
function chDetach(){Object.values(CHATS).forEach(c=>{if(c.ctrl){c.ctrl.abort();c.ctrl=null;}});}
/* the tab: the talk or the list of sessions, and the box to write in under both */
function chOpen(pid){const c=chGet(pid),b=$("clbody");c.on=CL.kind==="chat";if(c.on)c.list=c.list&&!!c.v;
 b.innerHTML=`<div class="chgrid"><div class="chcol"><div class="chat" id="ch-list" data-pid="${esc(pid)}" tabindex="0" role="log" aria-live="off" aria-label="Розмова з ШІ"></div><div class="chlive" id="ch-live" role="status"></div>
  <div class="chbox"><div class="chimgs" id="ch-imgs"></div><textarea id="ch-in" rows="1" aria-label="Повідомлення для ШІ"></textarea><div class="chrow"><span id="ch-sets"></span><span class="small muted" id="ch-lim"></span><span class="sp"></span><span id="ch-btns" class="rowflex"></span></div><input type="file" id="ch-file" accept="image/*" multiple hidden tabindex="-1" aria-label="Знімок екрана"></div></div><section class="stg${STG_OPEN?" open":""}" id="ch-stage" aria-label="Хід етапу"></section></div>`;
 const l=$("ch-list");let low=true;l.onscroll=()=>{low=l.scrollHeight-l.scrollTop-l.clientHeight<80;};new ResizeObserver(()=>{if(low&&!l.dataset.list)l.scrollTop=l.scrollHeight;}).observe(l);  // a strip above or a longer message must not hide the last answer
 const i=$("ch-in");i.value=c.txt;i.oninput=()=>{c.txt=i.value;chSize();};i.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.ctrlKey&&!e.altKey&&!e.isComposing){e.preventDefault();chSend();}};
 i.onpaste=e=>{const f=[...(e.clipboardData?e.clipboardData.files:[])].filter(x=>x.type.startsWith("image/"));if(f.length){e.preventDefault();chAdd(f);}};$("ch-file").onchange=e=>{chAdd([...e.target.files]);e.target.value="";};
 b.ondragover=e=>{if([...e.dataTransfer.items].some(x=>x.kind==="file"))e.preventDefault();};b.ondrop=e=>{const f=[...e.dataTransfer.files].filter(x=>x.type.startsWith("image/"));if(f.length){e.preventDefault();chAdd(f);}};
 chDraw(pid);chFoot();chImgs();chSize();if(c.on)chLoop(pid);if(!document.querySelector(".modal.on")&&(!document.activeElement||document.activeElement===document.body))i.focus({preventScroll:true});}
function chSize(){const i=$("ch-in");if(!i)return;i.style.height="auto";i.style.height=i.scrollHeight+2+"px";}
function chDraw(pid){const c=chGet(pid),l=$("ch-list");if(!l)return;const talk=chTalk(c);l.innerHTML="";if(talk)delete l.dataset.list;else l.dataset.list=1;
 if(talk){for(const x of [...c.items.values()].sort((a,b)=>a.n-b.n))chPut(x,pid);if(c.wait&&!c.items.size)l.innerHTML=`<div class="nt"><span class="spin"></span>Запускаю ШІ…</div>`;l.scrollTop=l.scrollHeight;return;}
 const dt=t=>new Date(t*1000).toLocaleString("uk-UA",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});
 l.innerHTML=CL.sessions.length?`<div class="sess">${CL.sessions.map(s=>`<div class="srow open"><button class="row" onclick="chRead('${s.id}',this)"><span class="small muted">${dt(s.t)}${s.ctx?` · контекст ${fmt(Math.round(s.ctx/1e3))} тис.`:""}${c.on&&s.id===c.sid?" · відкрита зараз":""}</span><span class="ptx" style="display:block" title="${esc(s.prompt)}">${esc(s.prompt||"Без запиту")}</span></button></div>`).join("")}</div>`
  :CL.claude?`<div class="card"><div style="margin-bottom:6px">Сесій ШІ для цієї гри ще не було. Перша почнеться із запиту:</div><div class="muted">${esc(DET.claude)}</div><div class="small muted" style="margin:8px 0 10px">ШІ отримає стан проєкту зі Studio: етапи, прогрес, ваші правки, останній реліз.</div><button class="primary" onclick="chStart({})">${I.play}Почати</button></div>`:"";}
async function chRead(sid,btn){const pid=CUR,c=chGet(pid);if(c.on&&sid===c.sid){c.list=false;chDraw(pid);chFoot();clBar();chLoop(pid);return;}
 if(chWorks(c)){toast("ШІ ще працює в іншій сесії цієї гри");return;}
 try{const r=await busy(btn,()=>api(`/api/chat/history?id=${encodeURIComponent(pid)}&session=${sid}`));if(CUR!==pid)return;chLeave(c);Object.assign(c,{items:new Map(r.items.map(x=>[x.n,x])),sid,info:null,list:false});
  if(!r.items.length)c.items.set(0,{n:0,kind:"note",text:"Розмови цієї сесії вже немає на диску, але її можна продовжити"});chDraw(pid);chFoot();clBar();$("ch-in").focus();}catch(e){toast(e.message);}}
function chLeave(c){if(c.ctrl){c.ctrl.abort();c.ctrl=null;}Object.assign(c,{on:false,v:0,started:null});}
async function chAll(){const pid=CUR,c=chGet(pid);try{CL=await api("/api/claude?id="+encodeURIComponent(pid));}catch(e){toast(e.message);return;}if(CUR!==pid||!$("ch-list"))return;c.list=true;if(!c.on){c.items.clear();c.sid="";}chDraw(pid);chFoot();clBar();}
const chMode=()=>isCodex()?[["on-request","Дозволи за запитом"],["untrusted","Питати для недовірених команд"]]:[["","Дозволи: як у Claude Code"],["default","Питати про все нове"],["acceptEdits","Не питати про зміни файлів"],["auto","Авто: питати про ризиковане"]];
function chFoot(){const pid=CUR,c=chGet(pid),i=c.on&&c.info||null,b=$("ch-btns");if(!b||!CL)return;const works=chWorks(c),ms=i&&i.models.length?i.models:CL.models,m=i&&i.model||CL.model||"default",md=CL.mode;
 $("ch-in").placeholder=!CL.claude?"Агент не встановлено":!chTalk(c)?"Що зробити? Почнеться нова сесія":c.on?"Напишіть ШІ. Enter — надіслати, Shift+Enter — новий рядок":"Напишіть, щоб продовжити цю сесію";$("ch-in").disabled=!CL.claude;
 keep($("ch-sets"),(ms.length?`<select aria-label="Модель" title="Модель агента. Діє й для наступних сесій" onchange="chSet('model',this)">${ms.map(x=>`<option value="${esc(x.value)}" ${x.value===m||x.id===m?"selected":""}>${esc(x.value==="default"?"Типова модель: "+x.text.split(" · ")[0]:x.name)}</option>`).join("")}</select>`:"")
  +`<select aria-label="Коли питати дозволу" title="Про що ШІ питає дозволу. Діє й для наступних сесій" onchange="chSet('mode',this)">${chMode().filter(([k])=>k!=="auto"||!ms.length||ms.some(x=>x.auto)).map(([k,t])=>`<option value="${k}" ${k===md?"selected":""}>${t}</option>`).join("")}</select>`);
 const lm=i&&i.limits.hours?i.limits:CL.limits||{},one=(k,t)=>lm[k]&&lm[k].used!=null?`<span class="${lm[k].used>=.9?"warn":""}" title="Відновиться ${whenAt(lm[k].resets)}">${t} ${Math.round(lm[k].used*100)}%</span>`:"";
 keep($("ch-lim"),AG&&AG.auth==="key"?"":[one("hours","ліміт 5 год:"),one("week","тиждень:")].filter(Boolean).join(" · "));
 keep(b,`<button class="ghost iconly" onclick="$('ch-file').click()" title="Додати знімок екрана. Можна й вставити з буфера (Ctrl+V)" aria-label="Додати знімок екрана" ${CL.claude?"":"disabled"}>${I.plus}</button>${works?`<button onclick="chCut(this)">${I.stop}Зупинити</button>`:""}<button class="primary" onclick="chSend()" ${CL.claude&&!c.wait?"":"disabled"}>${I.up}Надіслати</button>`);
 const hs=works?i.tasks:[];keep($("ch-live"),works&&chTalk(c)?`<div>${i.state==="waiting"?ST("clock"):`<span class="spin"></span>`}<span>${esc(i.text)}</span></div>${hs.map(h=>`<div class="hl"><span>${esc(h.text)}${h.last?` <span class="muted">— ${esc(h.last)}</span>`:""}</span></div>`).join("")}`:"");stgDraw();}
/* the course of the stage: its steps (the skill's session.py says which one is going on), parts, helpers, «Пауза» / «Продовжити»; after the stage — the next one */
let STG_OPEN=false;
function stgFold(b){STG_OPEN=!STG_OPEN;$("ch-stage").classList.toggle("open",STG_OPEN);stgDraw();}
const stgIdle=()=>{const a=DET&&DET.activity||{};return !a.live&&!(a.claude&&/working|waiting/.test(a.claude.state));};
const stgStep=()=>{const s=DET&&DET.stage;return s&&s.step?`крок ${s.step} з ${s.steps.length}`:"";};
async function stgPause(b){try{await busy(b,()=>api("/api/chat/pause",{id:CUR}));toast("ШІ закінчить почате й зупиниться");}catch(e){toast(e.message);}}
async function stgGo(b){const pid=CUR,c=chGet(pid);if(!PF.chat)return claudeGo(true);try{await busy(b,()=>api("/api/chat/go",{id:pid}));}catch(e){toast(e.message);return;}
 if(c.ctrl){c.ctrl.abort();c.ctrl=null;}Object.assign(c,{on:true,v:0,started:null,info:null,list:false,wait:false,items:new Map()});if(CUR!==pid)return;if(TAB==="claude")renderClaude();else setTab("claude");poll();}
function stgDraw(){const b=$("ch-stage");if(!b||!DET||!CL)return;const s=DET.stage,nx=DET.next,a=DET.activity||{},c=chGet(CUR),i=c.on&&c.info||null,works=chWorks(c),fold=`<button class="ghost mini fold" onclick="stgFold(this)" aria-expanded="${STG_OPEN}">${STG_OPEN?"Згорнути":"Усі кроки"}</button>`;
 if(!s||!s.step){keep(b,!nx||!CL.claude?"":`<h2>${s?esc(s.name):"Етап готовий"}</h2>${nx.done?`<p class="stx" style="margin:8px 0 0">${esc(nx.done)}</p>`:""}${nx.open?`<h3>Лишилося вирішити</h3><div>${esc(nx.open)}</div>`:""}${works?"":`<div class="rowflex"><button class="primary" onclick="clNext(this)" title="Нова сесія дешевша: вона не перечитує всієї попередньої розмови">${I.play}Почати сесію «${esc(nx.name)}»</button></div>`}`);return;}
 const g=(DET.tasks||[]).find(x=>x.key===(a.stage==="edit"?"review":a.stage)),parts=g&&g.parts.length&&g.parts.some(p=>p.state!=="done")?g.parts:null,hs=(i?i.tasks:a.helpers||[]).filter(x=>x.agent),wait=a.claude&&a.claude.state==="waiting",st=`${s.t?`почато ${whenAt(s.t)}`:""}${i&&i.usd?` · <span title="${AG&&AG.auth==="key"?"Витрачено в цій сесії з рахунку API":"Стільки ця сесія коштувала б за цінами API. З підпискою окремо не платите"}">≈ ${usd(i.usd)}</span>`:""}`;
 const li=s.steps.map((t,k)=>{const n=k+1,now=n===s.step,done=n<s.step;return `<li class="${now?"now":done?"done":""} ${now?"":"stx"}" ${now?'aria-current="step"':""}><i>${done?I.check:n}</i><span>${esc(t)}${done?'<span class="sr">, готово</span>':""}${now&&(s.note||a.note)?`<span class="small muted">${esc(s.note||a.note)}</span>`:""}</span></li>`;}).join("");
 const n=parts&&parts.filter(p=>p.state==="done").length;
 keep(b,`<div class="rowflex stgh" style="margin:0"><h2 style="flex:1">${esc(s.name)}</h2>${fold}</div><div class="small muted stx">${st}</div><ol class="stl">${li}</ol>`
  +(parts?`<h3>Частини: готово ${n} з ${parts.length}</h3><div class="tkparts stx">${parts.map(p=>tkCell(p,"tkGo")).join("")}</div>`:a.total&&a.live?`<h3>Готово ${a.done||0} з ${a.total}</h3><div class="lbar"><i style="width:${Math.max(3,(a.done||0)/a.total*100)}%"></i></div>`:"")
  +(hs.length&&works?`<div class="stx"><h3>Помічники: ${hs.length}</h3>${hs.map(h=>`<div class="hlp">${esc(h.text)}<div class="small muted">${[h.last?esc(h.last):"",h.uses?`${h.uses} ${plural(h.uses,"дія","дії","дій")}`:"",ago(h.age)].filter(Boolean).join(" · ")}</div></div>`).join("")}</div>`:"")
  +(works?i.pausing?`<div class="rowflex small muted"><span class="spin"></span>Закінчує почате й зупиниться</div>`:wait?"":`<div class="rowflex"><button onclick="stgPause(this)" title="ШІ закінчить почате, збереже все й зупиниться. Помічники допрацюють свої частини">${I.pause}Пауза</button></div>`
   :stgIdle()&&CL.claude?`<div class="rowflex"><button class="primary" onclick="stgGo(this)" title="ШІ піде далі з того самого місця">${I.play}Продовжити етап</button></div>`:""));}
async function chSet(what,sel){const v=sel.value,pid=CUR;try{await api("/api/chat/model",{id:pid,what,value:v});CL[what]=v;if(what==="mode"&&!v&&chGet(pid).on)toast("Діятиме з наступної сесії");}catch(e){toast(e.message);}chFoot();}
async function chCut(b){try{await busy(b,()=>api("/api/chat/interrupt",{id:CUR}));}catch(e){toast(e.message);}}
async function chAdd(files){const c=chGet(CUR);for(const f of files.slice(0,6-c.imgs.length))try{const im=await createImageBitmap(f),k=Math.min(1,1600/Math.max(im.width,im.height)),v=document.createElement("canvas");v.width=Math.round(im.width*k);v.height=Math.round(im.height*k);v.getContext("2d").drawImage(im,0,0,v.width,v.height);
  c.imgs.push({type:"image/jpeg",data:v.toDataURL("image/jpeg",.88).split(",")[1]});}catch(e){toast("Не вдалося прочитати зображення");}chImgs();if($("ch-in"))$("ch-in").focus();}  // smaller picture, fewer tokens; text in it stays readable
function chImgs(){const b=$("ch-imgs");if(b)b.innerHTML=chGet(CUR).imgs.map((x,i)=>`<span><img alt="Знімок екрана ${i+1}" src="data:${x.type};base64,${x.data}"><button onclick="chGet(CUR).imgs.splice(${i},1);chImgs()" title="Прибрати" aria-label="Прибрати знімок ${i+1}">${I.x}</button></span>`).join("");}
async function chSend(){const pid=CUR,c=chGet(pid),i=$("ch-in"),text=i.value.trim(),images=c.imgs;if(!text&&!images.length||c.wait)return;
 const back=e=>{c.txt=text;c.imgs=images;if($("ch-in")&&CUR===pid){$("ch-in").value=text;chSize();chImgs();}toast(e.message);},fresh=!chTalk(c);
 i.value="";c.txt="";c.imgs=[];chSize();chImgs();
 if(c.on&&!fresh)try{await api("/api/chat/say",{id:pid,text,images});return;}catch(e){if(!/завершено|не розпочато/.test(e.message))return back(e);}
 await chStart({session:fresh?"":c.sid,text,images},back);}
async function chStart(o,back){const pid=CUR,c=chGet(pid);if(c.wait)return;if(!CL||!CL.claude){toast("Агент не встановлено");return;}
 const was={items:c.items,sid:c.sid,on:c.on,list:c.list};if(c.ctrl){c.ctrl.abort();c.ctrl=null;}c.wait=true;c.list=false;if(!o.session)c.items=new Map();chDraw(pid);chFoot();
 try{await api("/api/chat/start",{id:pid,...o});Object.assign(c,{on:true,v:0,started:null,info:null,sid:o.session||""});}
 catch(e){Object.assign(c,was);c.wait=false;if(back)back(e);else toast(e.message);if(CUR===pid&&$("ch-list")){chDraw(pid);chFoot();clBar();if(c.on)chLoop(pid);}return;}
 c.wait=false;if(TAB==="claude"&&CUR===pid)chLoop(pid);poll();}
async function chTerm(btn){const pid=CUR,c=chGet(pid),sid=chTalk(c)?c.sid:"";if(chWorks(c)){toast("ШІ ще працює. Дочекайтеся відповіді або натисніть «Зупинити»");return;}chLeave(c);c.items.clear();c.list=false;await clStart(sid);}
