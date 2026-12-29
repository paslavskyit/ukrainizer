/* «Спільна робота»: the project in a shared cloud folder; Studio syncs it every minute (skill/scripts/share.py) */
function shareCard(){const sh=DET&&DET.share;
 if(!sh)return `<h2>Спільна робота</h2><div class="rowflex"><span class="small muted" style="flex:1">Перекладайте гру разом. Проєкт ляже у спільну теку Google Drive, OneDrive чи Dropbox, і Studio щохвилини надсилатиме туди ваші зміни й забиратиме чужі. Ви будете координатором: аналіз, глосарій, поділ на частини, збірка й реліз — ваші, а інші беруть частини в «Прогрес» → «Частини». Далі Studio підкаже, як запросити людей.</span><button class="ghost" onclick="shareCreate(this)">${I.folder}Зробити спільним…</button></div>`;
 const list=(k,t,cls="")=>sh[k].length?`<div class="small ${cls}" style="margin-top:6px">${t} (${sh[k].length}): <span class="muted">${esc(sh[k].slice(0,8).join(", "))}${sh[k].length>8?" …":""}</span></div>`:"";
 const when=sh.t?`синхронізовано ${ago(Date.now()/1000-sh.t)} тому`+(sh.pulled.length||sh.pushed.length?` · отримано ${sh.pulled.length}, надіслано ${sh.pushed.length}`:" · без змін"):"ще не синхронізовано";
 return `${cardHead("Спільна робота",`<button class="ghost" onclick="shareSync(this)">${I.refresh}Синхронізувати зараз</button>`)}
  <div class="small" style="overflow-wrap:anywhere">Спільна тека: <span class="muted">${esc(sh.path)}</span></div>
  <div class="small" style="margin-top:4px">Координатор: <b>${esc(sh.coord?"ви":sh.coordinator)}</b>${sh.coord?"":` · ваша роль: <b>${esc(sh.role_name)}</b>`} · учасники: ${esc(sh.members.join(", ")||sh.me)}</div>
  ${sh.coord?`<details style="margin-top:10px" ${sh.others.length?"":"open"}><summary>Запросити людину</summary><ol class="small" style="margin:8px 0;padding-left:20px;line-height:1.7">
    <li>Відкрийте їй цю теку у своїй хмарі з правом редагувати й скопіюйте посилання. <button class="ghost mini" onclick="openDir('share',this)">${I.folder}Показати теку</button></li>
    <li><label for="sh-link">Вставте посилання:</label> <input id="sh-link" type="url" placeholder="https://…" autocomplete="off" spellcheck="false" style="width:min(340px,100%)"></li>
    <li><button onclick="copy(inviteText($('sh-link').value.trim()))">${I.copy}Скопіювати запрошення</button> і надішліть його людині.</li></ol>
   <div class="small muted">Новий учасник — перекладач. Роль зможете змінити тут, коли людина приєднається. У теці лежить текст гри, тож відкривайте її лише тим, кому довіряєте.</div></details>`:""}
  ${sh.coord&&sh.others.length?`<div style="margin-top:10px"><div class="ep-lbl">Ролі</div>${sh.others.map(o=>`<div class="rowflex small" style="margin-top:4px"><label for="rl-${esc(o.id)}" style="flex:1">${esc(o.name)}</label><select id="rl-${esc(o.id)}" onchange="shareRole(${esc(JSON.stringify(o.id))},this)"><option value="translator" ${o.role==="translator"?"selected":""}>Перекладач</option><option value="editor" ${o.role==="editor"?"selected":""}>Редактор</option></select></div>`).join("")}
   <div class="small muted" style="margin-top:6px">Перекладач бере частини перекладу, а його правки в «Редакторі» стають пропозиціями. Редактор бере будь-які частини, править одразу й приймає пропозиції. Глосарій, поділ на частини й реліз — ваші.</div></div>`:""}
  <div class="small muted" style="margin-top:4px">${when}. Studio синхронізує сама щохвилини, поки відкрита.</div>
  ${sh.error?`<div class="small warn" style="margin-top:6px">${esc(sh.error)}</div>`:""}
  ${sh.merge_wait?`<div class="small" style="margin-top:6px">Прийшли нові частини чи правки: переклад перебудується, коли ШІ закінчить роботу.</div>`:""}
  ${sh.merge_error?`<div class="small warn" style="margin-top:6px">Не вдалося перебудувати переклад: ${esc(sh.merge_error)}</div>`:""}
  ${list("code","Прийшли змінені скрипти — перегляньте їх (або попросіть ШІ), перш ніж запускати","warn")}
  ${list("kept",sh.coord?"Змінено у вас, але це файли інших учасників — не надсилаються":"Ви змінили файли координатора — вони не надсилаються, і їх перезапише його версія","warn")}
  ${list("conflicts","Копії, які зробила хмара, коли двоє писали водночас — перегляньте й видаліть","warn")}
  ${list("errors","Не вдалося синхронізувати","warn")}
  ${sh.coord&&sh.others.length?`<div class="rowflex" style="margin-top:10px"><label class="small" for="sh-to" style="flex:1">Передати координацію: глосарій, частини, збірка й реліз перейдуть цій людині</label><select id="sh-to">${sh.others.map(o=>`<option value="${esc(o.id)}">${esc(o.name)}</option>`).join("")}</select><button class="ghost" onclick="shareHand(this)">Передати</button></div>`:""}
  <div class="rowflex" style="margin-top:10px"><span class="small muted" style="flex:1">Відключення лише зупиняє синхронізацію на цьому комп'ютері: файли лишаються і тут, і в спільній теці.</span><button class="ghost" onclick="shareLeave(this)">Відключити</button></div>`;}
const inviteText=link=>`Запрошую перекладати разом українською гру «${DET.project.title}».

1. Відкрийте теку проєкту в хмарі: ${link||"(посилання на теку)"}
   Google Drive: додайте ярлик на неї до «Мого диска». OneDrive: «Додати ярлик до моїх файлів». Dropbox: «Додати до Dropbox».
2. На комп'ютері має працювати програма цієї хмари (Google Drive, OneDrive чи Dropbox), щоб тека з'явилася на диску.
3. Відкрийте ${APP}, впишіть своє ім'я в налаштуваннях (шестерня внизу ліворуч).
4. Натисніть «Новий проєкт»: угорі буде «${DET.project.title}» і кнопка «Приєднатися».
   Якщо її немає, зачекайте, поки тека завантажиться, або оберіть її самі: «Приєднатися до спільного…» → ${DET.share.path.split(/[\\/]/).pop()}.

Далі: «Прогрес» → «Частини» → візьміть вільну частину. Оригінальний текст гри нікому не передавайте.`;
async function shareCreate(b){toast("Оберіть теку у своїй хмарі — проєкт стане її підтекою");
 try{const r=await busy(b,()=>api("/api/share/pick",{title:"Куди покласти спільний проєкт (Google Drive, OneDrive, Dropbox…)"}));if(!r.path)return;
  DET.share=await busy(b,()=>api("/api/share/create",{id:CUR,path:r.path}));$("sharecard").innerHTML=shareCard();toast("Проєкт спільний. Тепер запросіть людей");}
 catch(e){toast(e.message);}}
async function shareSync(b){try{DET.share=await busy(b,()=>api("/api/share/sync",{id:CUR}));if($("sharecard"))$("sharecard").innerHTML=shareCard();}catch(e){toast(e.message);}}
async function shareLeave(b){try{await busy(b,()=>api("/api/share/leave",{id:CUR}));DET.share=null;$("sharecard").innerHTML=shareCard();toast("Синхронізацію вимкнено");}catch(e){toast(e.message);}}
async function shareJoin(b){toast("Оберіть теку гри, яку вам відкрили у хмарі, — наприклад «Norse_UA»");
 try{const r=await busy(b,()=>api("/api/share/pick",{title:"Тека спільного проєкту (наприклад, Norse_UA у Google Drive)"}));if(!r.path)return;
  await shareJoinAt(r.path,b);}catch(e){toast(e.message);}}
/* shared projects Studio itself found in the cloud folders of this computer: one click instead of looking for the folder */
let FOUND=[];
async function foundLoad(){FOUND=[];$("g-found").innerHTML="";try{FOUND=await api("/api/share/found");}catch(e){}
 $("g-found").innerHTML=FOUND.map((x,i)=>`<div class="banner blue">${I.info}<span style="flex:1"><b>${esc(x.title)}</b> — спільний переклад у вашій хмарі${x.coordinator?`. Координатор: ${esc(x.coordinator)}`:""}, учасників: ${x.members}</span><button class="primary" onclick="shareJoinAt(FOUND[${i}].path,this)">Приєднатися</button></div>`).join("");}
async function shareJoinAt(path,b){
 try{const j=await busy(b,()=>api("/api/share/join",{path}));closeM("m-new");await loadProjects();select(j.id);toast(j.same?`Учасник «${j.same}» тут уже є. Якщо це не ви, змініть своє ім'я в налаштуваннях Studio`:j.attached?"Цей переклад у вас уже був — його приєднано до спільної теки, а архів колишнього стану лежить у теці exports":j.game?"Приєдналися. Спершу ШІ перегляне проєкт — кнопка в «Огляді»":"Приєдналися. Гру на цьому комп'ютері не знайдено — ШІ спитає, де вона");}
 catch(e){toast(e.message);}}
/* glossary proposals: a member suggests a term, the coordinator accepts it into glossary.md (its own table) or leaves it */
function propList(d){const ps=(d.proposals||[]).filter(x=>x.state==="open"&&!x.ai),coord=!d.share||d.share.coord;if(!ps.length)return"";
 return `<div style="margin-top:10px"><div class="ep-lbl">Пропозиції учасників (${ps.length})</div>${ps.slice(0,12).map(x=>`<div class="hint" style="align-items:center"><span style="flex:1"><b>${esc(x.en)}</b> → ${esc(x.uk)}<span class="muted"> · ${esc(x.by)}${x.why?" · "+esc(x.why):""}</span></span>${coord?`<button class="ghost mini" onclick="propDecide(${esc(JSON.stringify(x.pid))},true,this)">Прийняти</button><button class="ghost mini" onclick="propDecide(${esc(JSON.stringify(x.pid))},false,this)">Залишити</button>`:`<span class="muted small">чекає координатора</span>`}</div>`).join("")}</div>`;}
function propOpen(b){["pr-en","pr-uk","pr-why"].forEach(i=>$(i).value="");$("pr-note").textContent=DET.share&&!DET.share.coord?`Глосарій змінює координатор (${DET.share.coordinator}): він побачить пропозицію в «Огляді» й прийме чи залишить її.`:"Пропозиція з'явиться в картці глосарія: прийнята піде в glossary.md окремою таблицею.";openM("m-prop",$("pr-en"));}
async function propSend(b){try{const r=await busy(b,()=>api("/api/propose",{id:CUR,en:$("pr-en").value,uk:$("pr-uk").value,why:$("pr-why").value}));DET.proposals=r.proposals;closeM("m-prop");toast("Запропоновано");if(TAB==="overview")renderOverview();}catch(e){toast(e.message);}}
async function propDecide(pid,ok,b){try{const r=await busy(b,()=>api("/api/decide",{id:CUR,pid,accept:ok}));DET.proposals=r.proposals;toast(ok?"Додано в glossary.md":"Залишено без змін");if(TAB==="overview")renderOverview();}catch(e){toast(e.message);}}
async function shareRole(who,sel){const role=sel.value;try{DET.share=await busy(sel,()=>api("/api/share/role",{id:CUR,who,role}));$("sharecard").innerHTML=shareCard();toast("Роль змінено");}catch(e){toast(e.message);}}
async function shareHand(b){const to=$("sh-to").value;if(!to)return;try{DET.share=await busy(b,()=>api("/api/share/hand",{id:CUR,to}));$("sharecard").innerHTML=shareCard();toast("Координатор тепер — "+DET.share.coordinator);}catch(e){toast(e.message);}}
const cap=s=>s?s[0].toUpperCase()+s.slice(1):s;
/* the model of a provider: a full list when the provider told its models (a field with suggestions would show only those
   matching what is already typed), «Інша модель…» turns it into a field for a name the list does not have */
function modelPick(id,ms,val,js,off,ph="Назва моделі"){val=val||"";
 const field=v=>`<input id="${id}" spellcheck="false" style="flex:1;min-width:180px" value="${esc(v)}" ${off?"disabled":""} placeholder="${esc(ph)}" ${js?`onchange="${js}"`:""}>`;
 if(!ms.length)return field(val);
 const all=val&&!ms.includes(val)?[val,...ms]:ms;
 return `<select id="${id}" style="flex:1;min-width:180px;max-width:100%" ${off?"disabled":""} data-js="${js}" onchange="if(this.value==='__other__')modelOther(this);else{${js}}">${val?"":`<option value="" selected>— оберіть модель —</option>`}${all.map(m=>`<option value="${esc(m)}" ${m===val?"selected":""}>${esc(m)}</option>`).join("")}<option value="__other__">Інша модель…</option></select>`;}
function modelOther(sel){const i=document.createElement("input");i.id=sel.id;i.spellcheck=false;i.style.cssText="flex:1;min-width:180px";i.placeholder="Назва моделі, як її пише провайдер";
 if(sel.dataset.js)i.setAttribute("onchange",sel.dataset.js);const lab=document.querySelector(`label[for="${sel.id}"]`);sel.replaceWith(i);i.focus();if(lab)lab.htmlFor=i.id;}
/* who translates this game: three choices in one list (what each does is written on it), then one row «Модель» for the
   provider and its model, then its state on a line of fixed height — so nothing jumps when the choice changes */
