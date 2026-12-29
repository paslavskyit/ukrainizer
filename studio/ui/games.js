async function trashProject(btn){const t=DET.project.title;
 if(!btn.dataset.armed){btn.dataset.armed=1;btn.classList.add("danger");btn.innerHTML=`${I.warn}Натисніть ще раз — «${esc(t)}» піде в кошик`;
  setTimeout(()=>{if(btn.isConnected){delete btn.dataset.armed;btn.classList.remove("danger");btn.innerHTML=`${I.trash}Видалити проєкт`;}},5000);return;}
 try{await busy(btn,()=>api("/api/trash",{id:CUR}));CUR=null;DET=null;await loadProjects();toast(`«${t}» — у кошику Windows, відновити можна звідти`);}catch(e){toast(e.message);}}
async function exportGo(btn){try{const r=await busy(btn,()=>api("/api/export",{id:CUR})),mb=(r.size/1048576).toFixed(1);
 showText("Архів проєкту готовий",`${r.path}\n${mb} МБ, файлів: ${r.files}. Теку з архівом уже відкрито.\n\nНадішліть його іншому перекладачеві (наприклад, через Google Drive). Він відкриє архів у своїй Studio:\n«Новий проєкт» → «Отримали проєкт чи готовий переклад?».\n\n${r.notes?"":"Розмови з ШІ в архів не потрапляють. Якщо робота не завершена, спершу попросіть ШІ записати рішення й залишок роботи у work/coord_notes.md і зберіть архів ще раз.\n\n"}Файлів гри й програм в архіві немає: грі треба стояти й на тому комп'ютері. Працюйте по черзі, щоб не довелося зводити зміни вручну.`);}catch(e){toast(e.message);}}
let IMP=[];  // files chosen in the «Чужа готова локалізація» dialog
function openImport(){IMP=[];renderImp();const last=(DET&&DET.import&&DET.import.sources||[]).at(-1)||{};$("imp-author").value=last.author||"";$("imp-url").value=last.url||"";openM("m-imp",$("m-imp").querySelector(".bd button"));}
function renderImp(){const mb=n=>n>=1048576?(n/1048576).toFixed(1)+" МБ":Math.max(1,Math.round((n||0)/1024))+" КБ";
 $("imp-list").innerHTML=IMP.length?IMP.map(x=>`<div class="check"><span>${x.dir?I.folder:I.file}</span><span class="lbl">${esc(x.name)}<span class="note">${esc(x.path)} · ${mb(x.size)}${x.auto?" · додано самостійно: частина того самого мода":""}</span></span></div>`).join("")
  :"Нічого не обрано";
 const pr=IMP.length===1&&IMP[0].project,go=$("imp-go");$("imp-own").style.display=pr?"none":"";
 if(pr)$("imp-list").innerHTML+=`<div class="banner blue" style="margin:8px 0 0">${I.check}<span>Це проєкт Studio: <b>${esc(pr.title||pr.id)}</b>${+pr.lines?`, перекладено ${fmt(+pr.tr_lines)} з ${fmt(+pr.lines)} рядків`:""}${pr.date?`, зібрано ${esc(pr.date)}`:""}.</span></div>
  ${pr.same&&pr.same.length?`<div class="banner warn" style="margin:6px 0 0">${I.warn}<span>Це <b>той самий переклад</b>, що вже є у вас: «${esc(pr.same.join("», «"))}» (ідентифікатор ${esc(pr.uid)}). Отриманий ляже окремою копією поруч, і зміни між копіями самі не переходять. Щоб працювати над одним перекладом разом, краще спільна тека («Налаштування» гри → «Спільна робота»).</span></div>`
   :pr.same_game&&pr.same_game.length?`<div class="banner blue" style="margin:6px 0 0">${I.info}<span>Це <b>інший переклад</b> гри, яку ви вже перекладаєте («${esc(pr.same_game.join("», «"))}»): ляже окремим проєктом.</span></div>`:""}<div class="banner warn" style="margin:6px 0 0">${I.warn}<span>У проєкті є скрипти, які ШІ запускатиме на вашому комп'ютері. Відкривайте лише від людини, якій довіряєте.</span></div>`;
 else if(IMP.length)$("imp-list").innerHTML+=DET&&CUR?`<div style="margin-top:6px">Буде додано до проєкту «${esc(DET.project.title)}».</div>`:`<div class="warn" style="margin-top:6px">Спершу створіть проєкт цієї гри.</div>`;
 go.lastChild.textContent=pr?"Відкрити проєкт":"Додати й перевірити з ШІ";go.disabled=!IMP.length||!pr&&!(DET&&CUR);}
async function impPick(kind,btn){toast(kind==="folder"?"Відкриваю вікно вибору теки…":"Відкриваю вікно вибору файлів…");
 try{const r=await busy(btn,()=>api("/api/import/pick",{kind}));if(r.items.length){IMP=r.items;renderImp();}}catch(e){toast(e.message);}}
async function impDrop(btn){const id=CUR;try{await busy(btn,()=>api("/api/import/remove",{id,name:btn.dataset.n}));toast("Прибрано, копія в кошику Windows");}catch(e){toast(e.message);return;}if(id===CUR)refreshDetails();}
async function impGo(btn){if(!IMP.length)return;
 if(IMP.length===1&&IMP[0].project){if(tabHeld())return;
  try{const r=await busy(btn,()=>api("/api/receive",{path:IMP[0].path}));closeM("m-imp");termDetach();CUR=r.id;DET=null;gameNew();TAB="overview";await loadProjects(true);
   toast(r.same&&r.same.length?`Той самий переклад уже є («${r.same.join("», «")}»), отриманий додано копією: ${r.id}`:r.renamed?`Проєкт із такою назвою у вас уже є, тож отриманий додано окремо: ${r.id}`:"Проєкт додано");}catch(e){toast(e.message);}return;}
 const id=CUR;try{const r=await busy(btn,()=>api("/api/import/add",{id,paths:IMP.map(x=>x.path),author:$("imp-author").value,url:$("imp-url").value}));
  closeM("m-imp");toast("Скопійовано в "+r.dir);claudeTask(r.prompt,id);refreshDetails();}catch(e){toast(e.message);}}
async function openDir(what,btn){try{await busy(btn,()=>api("/api/open",{id:CUR,what}));}catch(e){toast(e.message);}}

function newTr(){const m=$("g-mode").value,sel=$("g-prov"),ps=PROV?PROV.providers:[{name:"ollama",title:"Ollama",ready:true}];
 if(!sel.options.length||sel._n!==ps.length){const was=sel.value;sel.innerHTML=ps.map(p=>`<option value="${p.name}">${esc(p.title)}${p.ready?"":" — немає ключа"}</option>`).join("");sel._n=ps.length;
  sel.value=was||(ps.find(p=>p.kind==="cloud"&&p.ready)||ps[0]).name;}
 $("g-provw").style.visibility=m==="claude"?"hidden":"";const p=ps.find(x=>x.name===sel.value)||{};
 const mo=$("g-mode").options;mo[1].text="Агент + "+pshort(p.title||"модель");mo[2].text=pshort(p.title||"Модель");
 $("g-hint").textContent=m==="claude"?"Найкраща якість. Змінити можна будь-коли у вкладці «Налаштування».":p.ready?"Змінити можна будь-коли у вкладці «Налаштування».":`${cap(p.why||"немає ключа")}: після створення відкриються налаштування Studio, щоб його додати.`;}
let NAMED=false,COV=null;  // the project folder was named by hand; the chosen picture {path,name}
async function openNew(){pickGame(null);$("g-mode").value="claude";newTr();provLoad().then(newTr);openM("m-new",$("g-q"));
 foundLoad();$("games").innerHTML=`<span class="spin"></span>`;GAMES=await api("/api/games");renderGames();$("g-q").focus();}
function renderGames(){const q=$("g-q").value.toLowerCase();
 $("games").innerHTML=GAMES.filter(g=>g.title.toLowerCase().includes(q)).map((g,i)=>`<div class="game ${SEL===g?"on":""}" role="button" tabindex="0" onclick="pickGame(GAMES[${GAMES.indexOf(g)}])">
  ${g.img?`<img src="${img(g.img)}" alt="" loading="lazy" decoding="async">`:`<div class="ph">${esc(g.title.slice(0,2).toUpperCase())}</div>`}${g.has_project?'<span class="has">є проєкт</span>':""}
  <div class="t">${esc(g.title)}</div><div class="small muted">${g.store.toUpperCase()}</div></div>`).join("")||`<span class="muted" style="grid-column:1/-1">Нічого не знайдено</span>`;}
function latin(t){return t.replace(/[^A-Za-z0-9 ]/g," ").split(/\s+/).filter(Boolean).map(w=>w[0].toUpperCase()+w.slice(1)).join("").slice(0,24);}
function pickGame(g){SEL=g;COV=null;NAMED=false;$("g-title").value=g?g.title:"";$("g-title").disabled=$("g-name").disabled=!g;newTitle();newCov();$("g-sel").textContent=g?g.path:"Оберіть встановлену гру. Будь-яку іншу додайте за її текою.";if(g)renderGames();}
function newTitle(){const t=$("g-title").value;if(!NAMED)$("g-name").value=SEL?latin(t)||latin(SEL.path.split(/[\\/]/).pop()):"";$("g-create").disabled=!SEL||!t.trim();}
// a game without a picture of its store may get one; it is never required
function newCov(){$("g-cov").innerHTML=!SEL||SEL.img?"":COV?`<img class="thumb" src="${img(COV.path)}" alt="Обрана обкладинка"><button class="ghost" onclick="COV=null;newCov()">Прибрати</button>`:`<button class="ghost" onclick="coverPick(this,r=>{COV=r;newCov();})" title="Необов'язково: без неї в списку стоятимуть літери назви">Обкладинка…</button>`;}
async function coverPick(btn,then){try{const r=await busy(btn,()=>api("/api/pick_image",{}));if(r.path)await then(r);}catch(e){toast(e.message);}}
async function pickFolder(btn){toast("Відкриваю вікно вибору теки…");const r=await busy(btn,()=>api("/api/pick_folder",{}));if(!r.path)return;
 pickGame(GAMES.find(g=>g.path.toLowerCase()===r.path.toLowerCase())||r);$("g-title").focus();$("g-title").select();}
async function createProject(){if(!SEL)return;const b=$("g-create");b.disabled=true;b.innerHTML=`<span class="spin"></span>Створюю й сканую гру…`;
 const mode=$("g-mode").value,prov=$("g-prov").value,pv=PROV&&PROV.providers.find(p=>p.name===prov),need=mode!=="claude"&&pv&&!pv.ready;
 try{const r=await api("/api/create",{game_path:SEL.path,name:$("g-name").value,title:$("g-title").value,cover:COV?COV.path:"",store:SEL.store,appid:SEL.appid,translator:mode,provider:prov});
  closeM("m-new");termDetach();CUR=r.id;gameNew();TAB="overview";await loadProjects(true);if(need){PSEL=prov;await openGlobal(true);}toast(need?`Проєкт створено. Додайте ключ ${pv.title}, тоді поверніться до гри в бічній панелі`:"Проєкт створено");}catch(e){toast(e.message);b.disabled=false;}finally{b.textContent="Створити";}}
function toggleClaude(){if(!CUR||!DET)return;setTab(TAB==="claude"?(PREV&&PREV!=="claude"?PREV:"overview"):"claude");}
/* keys that belong to the whole program, also inside the terminal -> what to do, or null */
function appKey(e){if(e.code==="F11"&&!e.ctrlKey&&!e.altKey&&!e.shiftKey)return CUR&&DET?()=>{if(!e.repeat)focusMode(!FOCUS);}:null;
 if(!e.ctrlKey||e.altKey||e.metaKey)return null;
 if(e.code==="KeyB"&&!e.shiftKey)return e.target.closest&&e.target.closest(".xterm")?null:()=>{if(!e.repeat)sideToggle();};  // in the terminal Ctrl+B is Claude's own key
 if(e.code==="Comma"&&!e.shiftKey)return()=>{let last=null;try{last=localStorage.lastProject;}catch(x){}if($("setpage")){if(PROJECTS.some(p=>p.id===last))select(last);}else openGlobal();};
 if(!SHELLV)return null;  // Edge has its own zoom and tab keys
 if(e.code==="Equal"||e.code==="NumpadAdd")return()=>zoomStep(1);if(e.code==="Minus"||e.code==="NumpadSubtract")return()=>zoomStep(-1);if(e.code==="Digit0"||e.code==="Numpad0")return()=>zoomStep(0);
 const n=/^Digit([1-8])$/.exec(e.code);return n&&!e.shiftKey?()=>{const b=document.querySelectorAll(".tabs .tab")[n[1]-1];if(b)b.click();}:null;}
document.addEventListener("keydown",e=>{const modal=document.querySelector(".modal.on"),ak=appKey(e);
 if(ak&&(!modal||!/^(Comma|KeyB|F11|Digit[1-8])$/.test(e.code))){e.preventDefault();ak();return;}
 if(e.ctrlKey&&e.code==="Backquote"&&!modal){e.preventDefault();toggleClaude();return;}  // Claude <-> the tab we came from
 if((e.key==="Enter"||e.key===" ")&&e.target.matches('[role="button"]')){e.preventDefault();e.target.click();return;}
 if(TAB==="editor"&&!modal&&$("eduk")){
  if((e.ctrlKey||e.metaKey)&&e.key==="Enter"){e.preventDefault();edSave(false,true);return;}
  if((e.ctrlKey||e.metaKey)&&e.code==="KeyH"){e.preventDefault();rpOpen();return;}
  if((e.ctrlKey||e.metaKey)&&e.code==="KeyS"){e.preventDefault();edSave(false,false);return;}
  if(e.altKey&&(e.key==="ArrowDown"||e.key==="ArrowUp")){e.preventDefault();edStep(e.key==="ArrowDown"?1:-1);return;}
  if(e.key==="Escape"&&edDirty()){e.preventDefault();edCancel();return;}}
 if(e.key==="Escape")document.querySelectorAll(".modal.on:not([inert])").forEach(m=>closeM(m.id));});
document.addEventListener("contextmenu",e=>{if(!e.target.closest("input,textarea")&&!String(getSelection()))e.preventDefault();});
let CLOSING=false;  // the user already confirmed in Studio's own dialog
window.addEventListener("beforeunload",e=>{if(!CLOSING&&closeRisks().length){e.preventDefault();e.returnValue="";}});  // closing Studio stops its Claude terminals
function closeRisks(){const r=[],on=new Set(Object.keys(TERMS).filter(id=>TERMS[id].running).concat(Object.keys(ACT).filter(id=>{const a=ACT[id];return a&&a.term&&(!a.chat||a.claude&&/working|waiting/.test(a.claude.state));}))),run=[...on].map(id=>(PROJECTS.find(p=>p.id===id)||{}).title||id);  // ACT: terminals this page has not opened (after a reload)
 if(run.length)r.push(`ШІ працює ${run.length>1?"в проєктах":"в проєкті"} ${run.map(t=>"«"+t+"»").join(", ")} і зупиниться. Сесію потім можна продовжити у вкладці «ШІ».`);
 const loc=Object.keys(ACT).filter(id=>ACT[id]&&ACT[id].local).map(id=>(PROJECTS.find(p=>p.id===id)||{}).title||id);
 if(loc.length)r.push(`Локальна модель перекладає ${loc.map(t=>"«"+t+"»").join(", ")} і зупиниться. Готові рядки збережено, потім можна продовжити.`);
 const bl=Object.keys(ACT).filter(id=>ACT[id]&&ACT[id].building).map(id=>(PROJECTS.find(p=>p.id===id)||{}).title||id);
 if(bl.length)r.push(`Збирається мод ${bl.map(t=>"«"+t+"»").join(", ")}. Якщо закрити зараз, файли мода в грі можуть лишитися недописаними, і його доведеться зібрати ще раз.`);
 if(CK&&CK.ai&&CK.ai.run&&CK.ai.run.on)r.push("ШІ читає переклад і зупиниться. Знайдені зауваження збережено.");
 if(LOC&&LOC.job&&LOC.job.on)r.push("Завантаження локальної моделі зупиниться. Потім воно продовжиться з того самого місця.");
 if(edDirty())r.push("У редакторі є незбережена правка, вона пропаде.");if(TAB==="gloss"&&(GL.edit||GL.dictEdit))r.push("У глосарії відкрито рядок, незбережене в ньому пропаде.");return r;}
// StudioShell asks before its window closes: our own dialog instead of the browser's «Leave site?»
if(ACRYLIC)chrome.webview.addEventListener("message",e=>{if(e.data!=="close?")return;const r=closeRisks();if(!r.length)return studioClose();
 $("c-body").innerHTML=r.map(x=>`<p style="margin:0 0 8px">${esc(x)}</p>`).join("");openM("m-close",$("c-stay"));chrome.webview.postMessage("asking");});
function studioClose(){CLOSING=true;closeM("m-close");chrome.webview.postMessage("close");}
