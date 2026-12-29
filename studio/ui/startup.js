function taskbar(){if(!ACRYLIC)return;const v=Object.values(ACT).filter(Boolean),wait=x=>x&&x.claude&&x.claude.state==="waiting",on=x=>x&&(x.live||wait(x));
 const a=on(ACT[CUR])?ACT[CUR]:v.find(wait)||v.find(x=>x.live);let m="none 0";
 if(a){const f=a.total?a.done/a.total:null;m=wait(a)?`paused ${f==null?1:f}`:f==null?"indeterminate 0":`normal ${f}`;}
 if(m!==TB){TB=m;chrome.webview.postMessage(m);}}  // StudioShell: green bar on the taskbar icon, yellow while Claude waits for you
let NOTES=[],APPI=null;
async function loadApp(start){try{APPI=await api("/api/app"+(start?"?wait=1":""));}catch(e){return;}const u=APPI.update;
 $("appver").innerHTML=(u?`<button class="primary" onclick="showUpdate()" title="Оновлення v${esc(u.version)}">${I.refresh}<span class="wide">Оновлення v${esc(u.version)}</span></button>`:"")
  +`<div class="verrow">${APPI.version?`<button class="ghost mini" onclick="showMd('Що нового в ${APP}',APPI.changelog)" title="Що нового">${APP} v${esc(APPI.version)}</button>`:""}`
  +`<button class="ghost mini iconly" id="gear" onclick="openGlobal()" title="Налаштування ${APP} (Ctrl+,)" aria-label="Налаштування ${APP}">${I.gear}</button><button class="ghost mini iconly" id="heart" onclick="openGlobal(false,'about')" title="Підтримати розвиток ${APP}" aria-label="Підтримати розвиток ${APP}">${I.heart}</button>`
  +(u?"":(t=>`<button class="ghost mini iconly ${APPI.update_error?"warn":""}" onclick="checkUpdate(this)" title="${t}" aria-label="${t}">${APPI.update_error?I.warn:I.refresh}</button>`)(APPI.update_error?"Оновлення не перевірено — натисніть, щоб перевірити ще раз":"Перевірити оновлення"))+`</div>`
  +(!ACRYLIC&&APPI.shell===false?`<button class="ghost mini" onclick="showText('Вікно без прозорості',NOSHELL())">${I.warn}Немає власного вікна</button>`:"");
 if(start&&u&&localStorage.updSeen!==u.version){localStorage.updSeen=u.version;showUpdate();}}  // once per new version, only at start (not mid-edit)
const UPERR={offline:"Немає зв'язку з GitHub. Studio спробує ще раз за 10 хвилин.",noaccess:"GitHub не дав доступу до репозиторію. Якщо він приватний, автор має додати вас до нього, а ви — один раз увійти: у PowerShell виконайте git pull у теці Studio.",
 norelease:"На GitHub ще немає жодної версії для завантаження.",
 noclone:"Цю копію завантажено архівом, а не через git, тому нових версій вона не бачить. Завантажте Studio командою git clone, як написано в README, і перенесіть туди теку games.",nogit:"Не знайдено програму git. Встановіть її з git-scm.com і запустіть Studio знову."};
async function checkUpdate(btn){try{APPI=await busy(btn,()=>api("/api/app?check=1"));}catch(e){toast(e.message);return;}
 await loadApp();if(APPI.update)showUpdate();else if(APPI.update_error)showText("Не вдалося перевірити оновлення",UPERR[APPI.update_error]||APPI.update_error);else toast(`У вас найновіша версія ${APPI.version}`);}
const NOSHELL=()=>`${APP} відкрилася в Edge, бо її власного вікна (studio\\shell\\bin\\StudioShell.exe) немає. Тому немає прозорості й прогресу на панелі завдань.\n\nЯк повернути: `+(APPI.installed?`встановіть ${APP} ще раз. Проєкти й налаштування лишаться.`:`закрийте ${APP}, у PowerShell виконайте\n  cd "${APPI.root}"; .\\setup.bat\nі запустіть ${APP} знову.`);
async function updNow(btn){if(tabHeld())return;
 const box=$("upd-st"),end=t=>{btn.disabled=false;box.textContent=t;};btn.disabled=true;
 try{let j=await api("/api/update",{});
  for(;;){if(j.error)return end(j.error);if(j.ready)break;box.textContent="Завантажую"+(j.share!=null?`: ${Math.floor(j.share*100)}%`:"…");await new Promise(r=>setTimeout(r,700));j=(await api("/api/app")).job||{error:"Оновлення перервалося"};}
  box.textContent=`Встановлюю. ${APP} закриється й відкриється знову сама.`;setTimeout(()=>{if(ACRYLIC)chrome.webview.postMessage("close");else window.close();},1200);}catch(e){end(e.message);}}
function showUpdate(){const u=APPI.update;if(APPI.installed){showMd(`Оновлення ${APP} до v${u.version}`,u.notes,`<div class="rowflex" style="margin-top:14px"><button class="primary" onclick="updNow(this)">${I.refresh}Оновити зараз${u.size?` (${Math.round(u.size/1e6)} МБ)`:""}</button><span class="small muted" id="upd-st" role="status">Проєкти й налаштування лишаться на місці.</span></div>`);return;}
 const cmd=`cd "${APPI.root}"; git pull; .\\setup.bat`;
 showMd(`Оновлення ${APP} до v${u.version}`,u.notes,`<div class="md" style="margin-top:12px"><h4>Як оновити</h4><p>Закрийте ${APP}, у PowerShell виконайте</p><pre>${esc(cmd)}</pre><p>і запустіть ${APP} знову.</p></div>`);T_RAW=u.notes+`\n\nЯк оновити: закрийте ${APP}, у PowerShell виконайте\n  ${cmd}\nі запустіть ${APP} знову.`;}
loadApp();loadApp(true);setInterval(loadApp,3600e3);  // version right away, then again after the start-up git check
const CID=Math.random().toString(36).slice(2);  // this window; closing it (X) stops Studio unless another window is open
setInterval(()=>api("/api/ping?cid="+CID).catch(()=>{}),30000);api("/api/ping?cid="+CID);
addEventListener("pagehide",()=>navigator.sendBeacon(`/api/bye?t=${TOKEN}&cid=${CID}`,"{}"));
{const h=new URLSearchParams(location.hash.slice(1));if(h.get("tab"))TAB=h.get("tab");if(h.get("p"))CUR=h.get("p");loadProjects(!!CUR).then(()=>{poll();firstRun();},e=>{$("main").innerHTML=`<div class="empty"><div>Не вдалося прочитати проєкти: ${esc(e instanceof TypeError?"Studio не відповідає":e.message)}</div><button class="primary" onclick="location.reload()">Спробувати ще</button></div>`;});noticeLoop();setInterval(poll,4000);
 if(h.get("act")==="new")openNew();}
window.addEventListener("error",e=>console.error("[studio] "+e.message+" @"+e.lineno));
