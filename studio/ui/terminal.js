/* ---- the terminal: when it is chosen in the settings, or for one session by the button «У терміналі» */
let CL=null,CL_AUTO=null,XT=null,TB="";const TERMS={};  // TERMS: project id -> {term, fit, el, pos, ctrl, running}
function loadXterm(){return XT||(XT=new Promise((ok,bad)=>{const l=document.createElement("link");l.rel="stylesheet";l.href=`/vendor/xterm.css?t=${TOKEN}`;document.head.appendChild(l);
 const s=document.createElement("script");s.src=`/vendor/xterm.js?t=${TOKEN}`;s.onerror=bad;
 s.onload=()=>{const f=document.createElement("script");f.src=`/vendor/addon-fit.js?t=${TOKEN}`;f.onload=ok;f.onerror=bad;document.head.appendChild(f);};document.head.appendChild(s);}));}
function termEnsure(pid){if(TERMS[pid])return TERMS[pid];const el=document.createElement("div");el.className="term";const inner=document.createElement("div");inner.className="termin";el.appendChild(inner);
 const term=new Terminal({fontFamily:'"Cascadia Mono",Consolas,monospace',fontSize:PF.term_font,cursorBlink:true,scrollback:8000,allowTransparency:ACRYLIC,theme:termTheme()});
 const fit=new FitAddon.FitAddon();term.loadAddon(fit);
 let q="",sending=false;const flush=async()=>{if(sending||!q)return;sending=true;const d=q;q="";  // one request at a time: keys never overtake each other
  try{await api("/api/term/input",{id:pid,data:d});}catch(e){}sending=false;flush();};
 term.onData(d=>{q+=d;flush();});
 term.attachCustomKeyEventHandler(e=>{if(e.ctrlKey&&e.code==="Backquote"||appKey(e))return false;  // Studio: back to the previous tab (document keydown)
  if(e.type!=="keydown"||!e.ctrlKey)return true;
  if(e.code==="KeyC"&&term.hasSelection()){navigator.clipboard.writeText(term.getSelection());term.clearSelection();return false;}  // copy, like Windows Terminal
  return e.code!=="KeyV";});  // Ctrl+V: the browser pastes
 term.onResize(({cols,rows})=>{if(TERMS[pid].running)api("/api/term/resize",{id:pid,cols,rows}).catch(()=>{});});
 let raf=0;new ResizeObserver(()=>{cancelAnimationFrame(raf);raf=requestAnimationFrame(()=>{if(el.isConnected&&inner.clientHeight)try{fit.fit();}catch(e){}});}).observe(inner);  // window, banners, sidebar
 return TERMS[pid]={term,fit,el,inner,pos:0,ctrl:null,running:false,opened:false};}
function sizeTerm(){const t=TERMS[CUR];if(!t||!t.el.isConnected)return;try{t.fit.fit();}catch(e){}}
function termAttach(pid){const t=termEnsure(pid),b=$("clbody");if(!b)return;b.innerHTML="";b.appendChild(t.el);
 if(!t.opened){t.term.open(t.inner);t.opened=true;}sizeTerm();if(t.running)termStream(pid);t.term.focus();}
function termDetach(){Object.values(TERMS).forEach(t=>{if(t.ctrl){t.ctrl.abort();t.ctrl=null;}});}
async function termStream(pid){const t=TERMS[pid];if(t.ctrl)return;const ctrl=t.ctrl=new AbortController();
 try{const r=await fetch(`/api/term/stream?id=${encodeURIComponent(pid)}&from=${t.pos}&t=${TOKEN}`,{headers:{"X-Token":TOKEN},signal:ctrl.signal});
  if(!r.ok)throw new Error("stream");const rd=r.body.getReader();
  for(;;){const {value,done}=await rd.read();if(done)break;t.pos+=value.length;t.term.write(value);}
  t.running=false;t.term.write("\r\n\x1b[90m[Сесію ШІ завершено]\x1b[0m\r\n");
  if(TAB==="claude"&&CUR===pid){CL=await api("/api/claude?id="+encodeURIComponent(pid));clBar();}}
 catch(e){}  // tab or project switched (abort) or Studio closed
 finally{if(t.ctrl===ctrl)t.ctrl=null;}}
async function renderClaude(){const pid=CUR,a=CL_AUTO&&CL_AUTO.pid===pid?CL_AUTO.auto:null;CL_AUTO=null;$("page").innerHTML=`<div class="cl-bar" id="clbar"></div><div id="clloc"></div><div id="clbody"><div class="sk" style="height:120px"></div></div>`;locDraw();
 try{CL=await api("/api/claude?id="+encodeURIComponent(pid));if(CL.kind==="term")await loadXterm();}catch(e){$("clbody").innerHTML=`<div class="banner warn">${esc(e.message)}</div>`;return;}
 if(TAB!=="claude"||CUR!==pid)return;
 if(CL.kind==="chat"||PF.chat&&CL.kind!=="term"){chOpen(pid);clBar();if(!a)return;const c=chGet(pid);
  if(a==="last"){if(!c.on&&CL.sessions[0])chRead(CL.sessions[0].id);else if(!c.on)chStart({});return;}
  if(!CL.claude){if(a.prompt)navigator.clipboard.writeText(a.prompt).then(()=>toast("Агент не встановлено. Запит скопійовано"));return;}
  if(!c.on||!CL.busy)return chStart(a.prompt?{prompt:a.prompt}:{});
  if(a.prompt){c.txt=$("ch-in").value=a.prompt;chSize();$("ch-in").focus();toast("ШІ ще працює. Запит стоїть у полі: надішліть його, коли ШІ закінчить");}return;}
 if(CL.running){const t=termEnsure(pid);t.running=true;}
 clBar();if(TERMS[pid]&&(CL.running||!PF.chat))termAttach(pid);else clSessions();
 if(!a)return;
 if(CL.claude&&!CL.running){const s=a==="last"&&CL.sessions[0];clStart(s?s.id:"",a.prompt);}
 else if(a.prompt)navigator.clipboard.writeText(a.prompt).then(()=>toast(CL.claude?"ШІ уже працює в цьому проєкті. Запит скопійовано: вставте його, коли ШІ звільниться":"Агент не встановлено. Запит скопійовано"));}
function clBar(){const b=$("clbar");if(!b||!CL)return;const t=TERMS[CUR],ch=$("ch-list")?chGet(CUR):null,talk=ch&&chTalk(ch),run=ch?chWorks(ch):!!(t&&t.running),h=DET&&DET.activity&&DET.activity.claude,last=ch?CL.sessions.find(s=>s.id===ch.sid)||null:CL.sessions[0];
 const ctx=ch&&!talk?0:ch&&ch.on&&ch.info&&ch.info.ctx||last&&last.ctx||0,heavy=ctx>2e5,kt=Math.round(ctx/1e3);
 const st=ch&&ch.on&&ch.info?`<span class="dotst ${ch.info.state}"></span>${esc(ch.info.text)}`:ch&&talk&&!ch.on?`<span class="dotst"></span>${ch.wait?"Запускаю ШІ":"Сесію закрито. Напишіть, щоб продовжити її"}`:h&&!(ch&&h.state==="ended")?`<span class="dotst ${h.state}"></span>${esc(h.text)} · ${ago(h.age)} тому`:run?`<span class="dotst working"></span>ШІ запущено тут`
  :CL.sessions.length?`Сесій ШІ для цього проєкту: ${CL.sessions.length}`:"Сесій ШІ для цього проєкту ще немає";
 const cx=ctx?` · <span class="${heavy?"warn":"muted"}" title="Стільки ШІ перечитує з кожним запитом — це найбільша частина витрат. Нова сесія починає майже з нуля й отримує від Studio стан проєкту.">контекст ${fmt(kt)} тис.${heavy?" — після завершення етапу дешевше почати нову сесію":""}</span>`:"";
 const nx=DET&&DET.next,busyCl=h&&h.state==="working"||DET&&DET.activity&&DET.activity.agents_active;  // the next stage has its own session; never offered while Claude works
 const nb=!ch&&nx&&CL.claude&&!(run&&busyCl)?`<button class="primary" onclick="clNext(this)" title="Нова сесія дешевша: вона не перечитує всієї попередньої розмови">${I.play}Почати сесію «${esc(nx.name)}»</button>`:"";
 const pb=`<button class="ghost" id="cl-agent" onclick="agOpen()" title="Через що працює агент. Змінити можна в налаштуваннях Studio">${agentLabel()}</button>`;
 if(ch){keep(b,`<div class="st">${st}${cx}</div>${nb}${pb}`+(!CL.claude?`<span class="bad small">Агент не встановлено</span><button class="primary" onclick="openGlobal(false,'ai')">Встановити…</button>`
  :`${talk&&(CL.sessions.length||ch.on)?`<button class="ghost" onclick="chAll()" title="Попередні сесії цієї гри й нова">${I.plus}Сесії</button>`:""}<button class="ghost" onclick="chTerm()" title="${talk?"Продовжити цю сесію":"Нова сесія"} у терміналі вибраного агента">${I.term}У терміналі</button>`));return;}
 b.innerHTML=`<div class="st">${st}${cx}</div>${nb}${pb}`+(!CL.claude?`<span class="bad small">Агент не встановлено</span><button class="primary" onclick="openGlobal(false,'ai')">Встановити…</button>`:run
  ?`<span class="small muted">Ctrl+C перериває ШІ, із виділеним текстом копіює</span><button class="ghost" onclick="clStop(this)">${I.stop}Зупинити</button>`
  :(last?`<button class="${heavy||nb?"ghost":"primary"}" onclick="clStart('${last.id}')">${I.play}Продовжити останню сесію</button>`:"")
   +`<button class="${last&&!heavy||nb?"ghost":"primary"}" onclick="clStart('')">${I.plus}Нова сесія</button>`
   +(CL.wt?`<button class="ghost" onclick="clWT('${last?last.id:""}',this)" title="${last?"Остання сесія":"Нова сесія"} у вкладці Windows Terminal">${I.ext}У Windows Terminal</button>`:""));}
function clSessions(){const b=$("clbody");if(!b)return;
 if(!CL.sessions.length){b.innerHTML=`<div class="card"><div style="margin-bottom:6px">Нова сесія почнеться із запиту:</div><div class="muted">${esc(DET.claude)}</div>
  <div class="small muted" style="margin-top:8px">Разом із запитом ШІ отримає стан проєкту зі Studio: етапи, прогрес, ваші правки, останній реліз.</div></div>`;return;}
 const dt=t=>new Date(t*1000).toLocaleString("uk-UA",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"});
 b.innerHTML=`<div class="sess">${CL.sessions.map(s=>`<div class="srow"><div class="pr"><div class="small muted">${dt(s.t)} · сесія ${esc(s.id.slice(0,8))}</div><div class="ptx" title="${esc(s.prompt)}">${esc(s.prompt||"Без запиту")}</div></div>
  ${CL.claude?`<button class="ghost" onclick="clStart('${s.id}')">${I.play}Продовжити тут</button>${CL.wt?`<button class="ghost" onclick="clWT('${s.id}',this)">${I.ext}У Windows Terminal</button>`:""}`:""}</div>`).join("")}</div>`;}
async function clStart(sid,prompt){const pid=CUR;try{await loadXterm();}catch(e){toast("Не вдалося завантажити термінал");return;}
 const t=termEnsure(pid);if(t.ctrl){t.ctrl.abort();t.ctrl=null;}t.term.reset();t.pos=0;termAttach(pid);
 try{await api("/api/term/start",{id:pid,session:sid||null,prompt:prompt||null,cols:t.term.cols,rows:t.term.rows});}catch(e){toast(e.message);return;}
 t.running=true;clBar();termStream(pid);t.term.focus();}
async function clStop(btn){try{await busy(btn,()=>api("/api/term/stop",{id:CUR}));}catch(e){toast(e.message);}}
async function clWT(sid,btn){try{await busy(btn,()=>api("/api/claude/wt",{id:CUR,session:sid||null}));toast("Відкрито у Windows Terminal");}catch(e){toast(e.message);}}
async function clNext(btn){const n=DET&&DET.next,pid=CUR;if(!n)return;  // the finished session is closed first: one terminal per project
 const x=DET.activity||{};if((TERMS[pid]&&TERMS[pid].running||x.chat)&&(x.claude&&x.claude.state==="working"||x.agents_active)){toast("ШІ ще працює. Почніть нову сесію, коли він закінчить");return;}
 const run=async()=>(await api("/api/claude?id="+encodeURIComponent(pid))).running;
 const go=async()=>{if(!await run()||x.chat)return;await api("/api/term/stop",{id:pid});
  for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,150));if(!await run())return;}
  throw new Error("Попередня сесія ШІ не закрилася. Натисніть «Зупинити» й спробуйте ще раз");};
 try{await (btn?busy(btn,go):go());}catch(e){toast(e.message);return;}if(CUR===pid)claudeTask(n.prompt);}
function clOpen(auto){if(TAB==="claude"){CL_AUTO={pid:CUR,auto};renderClaude();}else if(!tabHeld()){CL_AUTO={pid:CUR,auto};setTab("claude");}}
const claudeGo=resume=>clOpen(resume?"last":"new");
function claudeTask(prompt,pid=CUR){if(pid!==CUR)return toast("Ви вже в іншій грі, тож завдання для ШІ не почато");clOpen({prompt});}  // release, hotfix, rebuild: a new Claude session with that request; pid: the game it was asked for
