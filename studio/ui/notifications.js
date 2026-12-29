/* ---- the look: applied at start (the settings come with the page) and at every change */
function termTheme(){return{background:css("well"),foreground:css("text"),cursor:css("yellow"),selectionBackground:css("blue-line")};}
function applyPrefs(k){applyTint();const c=document.documentElement.classList;c.toggle("acrylic",GLASS());c.toggle("still",!PF.motion);c.toggle("noside",!PF.side);
 if(SHELLV&&(!k||k==="zoom"))chrome.webview.postMessage("zoom "+PF.zoom/100);
 for(const t of Object.values(TERMS)){if(!k||k==="glass")t.term.options.theme=termTheme();if(!k||k==="term_font"){t.term.options.fontSize=PF.term_font;if(t.el.isConnected)try{t.fit.fit();}catch(e){}}}}
function zoomStep(d){const v=[80,90,100,110,125,150],n=d?(d>0?v.find(x=>x>PF.zoom):[...v].reverse().find(x=>x<PF.zoom)):100;if(!n||n===PF.zoom)return;setPref("zoom",n);if($("pf-zoom"))$("pf-zoom").value=n;toast("Масштаб "+n+"%");}
/* ---- notifications: the server answers the moment something happens (studio.py notices), also while the window is minimized */
function noticeShow(title,text){if(SHELLV>=2)chrome.webview.postMessage(["notify",title.replace(/\s+/g," "),text.replace(/\s+/g," "),PF.flash?1:0].join("\n"));
 else if(window.Notification&&Notification.permission==="granted"){const n=new Notification(title,{body:text});n.onclick=()=>{window.focus();n.close();};}}
function notice(x){if(!PF[x.kind==="ai"?"n_ai":"n_local"])return;const front=!document.hidden&&document.hasFocus();
 if(!front)return noticeShow(x.title,x.text);
 if(!(CUR===x.id&&(TAB==="claude"||x.kind==="local")))toast(`${x.title}: ${x.text}`);}  // in front: a quiet line, and nothing about what is on the screen already
async function noticeLoop(){let since=-1;for(;;){try{const r=await api("/api/notices?since="+since);since=r.seq;r.items.forEach(notice);}catch(e){await new Promise(r=>setTimeout(r,5000));since=-1;}}}
async function noticeTest(){if(!SHELLV&&window.Notification&&Notification.permission==="default")await Notification.requestPermission();
 if(!SHELLV&&!(window.Notification&&Notification.permission==="granted")){toast("Edge не дозволяє сповіщень для цієї сторінки");return;}noticeShow(APP,"Так виглядатиме сповіщення.");}
async function meSave(b){const i=$("me-name");b.disabled=true;
 try{const m=await api("/api/me",{name:i.value});i.value=m.set?m.name:"";$("me-note").textContent=m.set?"":"Поки що — ім'я користувача Windows";toast("Збережено");}
 catch(e){toast(e.message);}finally{b.disabled=false;}}
async function renderSettings(){const pid=CUR;
 $("page").innerHTML=`<div class="card" style="margin-bottom:14px">${cardHead("Хто перекладає цю гру",`<button class="ghost" onclick="provOpen(this)">${I.gear}Ключі API й ліміти…</button>`)}<div id="trset"><span class="spin"></span></div></div>
 <div class="card" style="margin-bottom:14px" id="sharecard">${shareCard()}</div>
 <div class="card"><h2>Проєкт</h2>${gameHTML()}${kinHTML()}<div class="rowflex"><span class="small muted" style="flex:1">Робоча тека проєкту піде в кошик Windows, звідти її можна відновити. Гра не зачіпається.</span>
  <button class="ghost" onclick="trashProject(this)" title="Робоча тека проєкту піде в кошик Windows (звідти її можна відновити). Гра не зачіпається.">${I.trash}Видалити проєкт</button></div></div>`;
 await provLoad();if(pid!==CUR||TAB!=="settings")return;trSet();}
/* the name and the picture of the game; in a shared game they belong to the coordinator */
function gameHTML(){const im=DET.images,t=DET.project.title,own=!DET.share||DET.share.coord;
 return `<div class="rowflex" style="gap:12px;margin-bottom:14px">${gameThumb(im.portrait,t)}${own?`<label class="small" style="flex:1;max-width:420px">Назва гри<input id="gm-title" maxlength="120" value="${esc(t)}" style="width:100%" onchange="gameSet({title:this.value})"></label>
  <button class="ghost" style="align-self:flex-end" onclick="coverPick(this,r=>gameSet({cover:r.path}))">${im.portrait?"Змінити обкладинку…":"Обкладинка…"}</button>${im.own?`<button class="ghost" style="align-self:flex-end" onclick="gameSet({cover:''})">Прибрати свою</button>`:""}`:`<span><b>${esc(t)}</b><br><span class="small muted">Назву й обкладинку спільної гри змінює координатор.</span></span>`}</div>`;}
async function gameSet(x){const id=CUR;try{await api("/api/game",{id,...x});await loadProjects(false,true);if(CUR===id){await select(id);toast("Збережено");}}catch(e){toast(e.message);if($("gm-title"))$("gm-title").value=DET.project.title;}}
/* which translation this is: its own id (the same in a copy, a received archive, a shared or backed-up folder) and the game's */
function kinHTML(){const d=DET,k=d.kin||{twins:[],same_game:[]},link=x=>`<button class="rowlink" style="display:inline;width:auto" onclick="select('${x.id}')">«${esc(x.title)}» (${esc(x.id)})</button>`;
 return `<div class="small" style="margin-bottom:6px">Ідентифікатор перекладу: <b style="font-family:Consolas,monospace">${esc(d.project.uid||"—")}</b> · гра: <span class="muted">${esc(d.game_key||"")}</span></div>
  <div class="small muted" style="margin-bottom:10px">Ідентифікатор лишається в копіях, отриманих архівах, спільній теці й резервних копіях: так Studio відрізняє той самий переклад від іншого перекладу тієї самої гри.</div>
  ${k.twins.length?`<div class="small warn" style="margin-bottom:6px">Той самий переклад є ще тут: ${k.twins.map(link).join(", ")}. Це копії: зміни в одній не потрапляють в іншу.</div>`:""}
  ${k.same_game.length?`<div class="small" style="margin-bottom:10px">Інші переклади цієї гри: ${k.same_game.map(link).join(", ")}.</div>`:""}`;}
/* backups in a cloud folder: every project mirrored there every 30 minutes; restored from «Новий проєкт» */
async function backupCard(){const b=$("bkcard");if(!b)return;let r;try{r=await api("/api/backup");}catch(e){return;}if(!$("bkcard"))return;
 $("bkcard").innerHTML=`${cardHead("Резервні копії в хмару",r.root?`<button class="ghost" onclick="backupDo('run',this)">${I.refresh}Зробити зараз</button>`:"")}
  ${r.root?`<div class="small" style="overflow-wrap:anywhere">Тека: <span class="muted">${esc(r.root)}</span></div><div class="small muted" style="margin-top:4px">${r.running?`<span class="spin"></span> Копіюю…`:r.t?`Остання копія ${ago(Date.now()/1000-r.t)} тому: проєктів ${r.projects}, оновлено файлів ${fmt(r.copied)}.`:"Ще не копіювала."} Studio робить це сама раз на 30 хвилин, поки відкрита.</div>
   ${r.error?`<div class="small warn" style="margin-top:6px">${esc(r.error)}</div>`:""}${Object.entries(r.bad||{}).map(([k,v])=>`<div class="small warn" style="margin-top:4px">${esc(k)}: ${esc(v)}</div>`).join("")}
   <div class="rowflex" style="margin-top:10px"><span class="small muted" style="flex:1">Відновити — «Новий проєкт» → «Відновити з резервної копії…». Studio відновлює файли з переліку останньої копії. Історію версій зберігає хмара.</span><button class="ghost" onclick="backupDo('pick',this)">Інша тека…</button><button class="ghost" onclick="backupDo('off',this)">Вимкнути</button></div>`
  :`<div class="rowflex"><span class="small muted" style="flex:1">Оберіть теку в Google Drive, OneDrive чи Dropbox для комп'ютера, і Studio раз на 30 хвилин класиме туди всі ваші проєкти: переклад, глосарій, частини, правки, релізи. Без файлів гри й програм. Кожен проєкт лягає у власну теку з його ідентифікатором.</span><button class="ghost" onclick="backupDo('pick',this)">${I.folder}Обрати теку…</button></div>`}`;
 if(r.running)setTimeout(backupCard,2000);}
async function backupDo(what,b){
 try{if(what==="pick"){toast("Оберіть теку у своїй хмарі");const r=await busy(b,()=>api("/api/share/pick",{title:"Куди класти резервні копії (Google Drive, OneDrive, Dropbox…)"}));if(!r.path)return;await api("/api/backup/set",{path:r.path});}
  else if(what==="off")await busy(b,()=>api("/api/backup/set",{off:true}));else await busy(b,()=>api("/api/backup/run",{}));backupCard();}catch(e){toast(e.message);}}
async function backupRestore(b){toast("Оберіть теку проєкту в резервних копіях, наприклад «Norse_UA.7KQ2-M9XA»");
 try{const r=await busy(b,()=>api("/api/share/pick",{title:"Тека проєкту в резервних копіях"}));if(!r.path)return;const j=await busy(b,()=>api("/api/backup/restore",{path:r.path}));
  closeM("m-new");await loadProjects();select(j.id);toast(`Відновлено копію від ${j.date}`+(j.legacy?". Стара копія без переліку файлів може містити раніше видалені файли.":"")+(j.same.length?`. Цей переклад у вас уже є: «${j.same.join("», «")}» — відновлене лягло поруч`:""));}catch(e){toast(e.message);}}
