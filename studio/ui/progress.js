// ---------------------------------------------------------------- who translates: Claude, a local model (Ollama) or both
let LOC=null;  // models of Ollama: {ok, models}; asked once, again by the button
const pshort=t=>String(t||"").replace(/ \(.*\)$/,"");  // «Anthropic API (Claude)» -> «Anthropic API»
const MODES=t=>[["claude","Агент"],["mixed","Агент + "+pshort(t)],["local",pshort(t)]];  // what translates, named by the chosen provider
const who=l=>l.provider==="ollama"?"Локальна модель":l.ptitle;  // the translator that is not Claude Code
async function locModels(btn){LOC={wait:true};try{LOC=await busy(btn,()=>api("/api/local/models"));}catch(e){LOC={ok:false,models:[]};}LOC.t=Date.now();locWatch();}
async function locInstall(btn){try{LOC=await busy(btn,()=>api("/api/local/install",{id:CUR}));}catch(e){toast(e.message);}locWatch();}
async function locWatch(){for(;;){if($("pcset"))pcDraw();else locDraw();if(!(LOC&&LOC.job&&LOC.job.on))return;  // the download goes on in the server, whatever tab is open
 await new Promise(r=>setTimeout(r,1500));try{LOC=await api("/api/local/models");}catch(e){}}}
async function locDo(what,body,btn){const id=CUR;if(document.activeElement)document.activeElement.blur();  // a focused list would stop the live updates
 try{const r=await busy(btn,()=>api("/api/local/"+what,{id,...body}));if(id!==CUR)return;DET.local=r;
  if(what==="merge")toast("Переклад додано в проєкт");}catch(e){toast(e.message);}if(id!==CUR)return;locDraw();if(DET.local.ask){if(TAB!=="claude")toast(DET.local.ask);return;}if(TAB==="overview"||TAB==="claude")refreshDetails(true);else if(TAB==="settings")trSet();else if(TAB==="editor"){edInfo();if(what==="merge"&&!edDirty())edLoad(true,ED.sel,true);}}
const locSel=(id,label,opts,val,js,off)=>`<label for="${id}">${label}</label> <select id="${id}" style="max-width:100%" ${off?"disabled":""} onchange="${js}">${opts.map(([k,t])=>`<option value="${esc(k)}" ${k===val?"selected":""}>${esc(t)}</option>`).join("")}</select>`;
const locFin=(l,trp)=>!(trp<.999||l.running||l.done<l.total||l.done&&!l.merged);  // all translated: nothing to run, the choice is for the next game update
const locOn=(l,trp)=>!!l&&(l.running||l.mode!=="claude"&&(l.total?l.done<l.total||!l.merged:trp<.999));  // the model has something to do or to hand over
/* the choice itself lives in the «Переклад» tile of «Огляд»; its start and progress — in the strip at the top of the tab «ШІ» (localCard) */
function locMode(d,trp){const l=d.local;if(!l)return"";if(!PROV)provLoad().then(()=>{if(TAB==="overview"&&DET)renderOverview();});
 const ps=PROV?PROV.providers.filter(p=>p.ready||p.name===l.provider):[{name:l.provider,title:l.ptitle}],cur=l.mode==="claude"?"claude":l.mode+":"+l.provider;
 const opts=[["claude","Агент"],...ps.map(p=>["local:"+p.name,pshort(p.title)]),...ps.map(p=>["mixed:"+p.name,"Агент + "+pshort(p.title)]),["__set__","Налаштувати…"]];
 const js="if(this.value==='__set__'){setTab('settings');return;}const[m,p]=this.value.split(':');locDo('set',m==='claude'?{mode:m}:{mode:m,provider:p})";
 return `<div class="rowflex small" style="margin-top:8px" title="Агент — ШІ, що веде весь проєкт (аналіз, глосарій, редактура, збірка); коли перекладає він сам — найкраща якість. «Агент + …» — діалоги й записки перекладає агент, решту — обрана модель. Сама модель — усе перекладає вона: на вашому комп'ютері чи через API з вашим ключем. Можна перемкнутися на іншого провайдера й продовжити: готові рядки лишаються.${locFin(l,trp)?" Гру вже перекладено: вибір подіє на нові рядки, коли вона оновиться.":""}">${locSel("lmode","Перекладає",opts,cur,js,l.running)}</div>`
  +(l.mode!=="claude"&&l.model?`<div class="small muted" style="margin-top:4px">модель ${esc(l.model.replace(/^hf\.co\/[^/]+\//,""))}</div>`:"")
  +(l.total&&(l.running||l.mode!=="claude")?`<div class="small muted" style="margin-top:4px">${l.running?"перекладає":"переклала"} ${fmt(l.done)} з ${fmt(l.total)} рядків</div>`:"")
  +(locOn(l,trp)?`<button class="mini" id="locgo" style="margin-top:6px" onclick="setTab('claude')">${l.running?"Хід і зупинка":"Запуск і хід"} — у вкладці «ШІ» →</button>`:"");}
function locDraw(){const b=$("clloc"),e=document.activeElement;if(!b||!DET||b.contains(e)&&e.matches("input,select"))return;  // a model is being typed or chosen
 const st=DET.stats;keep(b,localCard(DET,st.words?st.tr_words/st.words:(st.tr_lines?1:0)));}
function localCard(d,trp){const l=d.local;if(!locOn(l,trp))return"";
 const sel=locSel;let b="",st="",go="",install=false;
 const btn=(js,t,cls="ghost")=>`<button class="${cls}" onclick="${js}">${t}</button>`;
 if(!PROV)provLoad().then(locDraw);
 const ps=PROV?PROV.providers:[{name:l.provider,title:l.ptitle,ready:true}],pv=ps.find(x=>x.name===l.provider)||{};
 b+=`<div class="rowflex" style="flex-wrap:wrap">${sel("lprov","Хто",ps.map(x=>[x.name,x.title+(x.ready?"":` — ${x.why}`)]),l.provider,"locDo('set',{provider:this.value})",l.running)}${btn(`provOpen(this,'${l.provider}')`,"Ключі й ліміти…")}</div>`;
 if(l.provider==="ollama"){if(!LOC){LOC={wait:true};locModels();}
  const ms=LOC.models||[],model=ms.includes(l.model)?l.model:ms[0];install=true;
  if(LOC.wait)st=`<span class="spin"></span> Шукаю моделі в Ollama…`;
  else if(LOC.job&&LOC.job.on){const s=LOC.job.share;st=`<span class="spin"></span> ${esc(LOC.job.text)}${s!=null?` · ${Math.floor(s*100)}%`:""}<br>Можна працювати далі, лише не закривайте Studio.`;}
  else if(!ms.length&&!l.running){const g=LOC.gpu,gb=String(LOC.gb).replace(".",",");
   st=(LOC.ok?`Ollama є, бракує моделі.`:LOC.program?`Ollama встановлено, але не запущено.`:`Потрібні безкоштовна програма Ollama і модель для перекладу.`)
    +` ${g?`Відеокарта: ${esc(g[0])}, ${g[1]} ГБ${g[1]<10?" — замало, щоб модель вмістилася повністю, тож перекладатиме повільно":""}.`:"Відеокарти NVIDIA не знайдено: переклад може бути дуже повільним."}`
    +(LOC.job&&LOC.job.error?`<div class="warn" style="margin-top:4px">${esc(LOC.job.error)}</div>`:"");
   go=btn("locInstall(this)",!LOC.ok&&LOC.program?"Запустити Ollama":LOC.ok?`Завантажити модель (${gb} ГБ)`:`Встановити все потрібне (≈ ${gb} ГБ)`,"primary")+btn("locModels(this)","Перевірити ще раз");}
  else{install=false;b+=`<div class="rowflex">${sel("lmodel","Модель",ms.map(m=>[m,m.replace(/^hf\.co\/[^/]+\//,"")]),model,"locDo('set',{model:this.value})",l.running)}</div>`;}}
 else b+=`<div class="rowflex"><label for="lmodel">Модель</label> ${modelPick("lmodel",pv.models||[],l.model,"locDo('set',{model:this.value.trim()})",l.running)}</div>`
   +`<div class="small muted" style="margin-top:4px">${spendLine(l,pv)}</div>`;
 if(!install){
  if(l.why&&!l.running){st=`<span class="warn">${esc(l.why[0].toUpperCase()+l.why.slice(1))}.</span>`;go=btn(`provOpen(this,'${l.provider}')`,"Додати ключ або змінити ліміт","primary");}
  else if(l.ask){st=`<span class="warn">${esc(l.ask)}</span>`;go=btn("locDo('start',{},this)","Перевірити ще раз","primary")+btn("locDo('start',{force:true},this)","Усе одно почати");}
  else if(l.running){st=`Перекладає: ${fmt(l.done)} з ${fmt(l.total)} рядків${l.left!=null?` · лишилося приблизно ${l.left<90?"хвилину":l.left<5400?Math.round(l.left/60)+" хв":(l.left/3600).toFixed(1).replace(".",",")+" год"}`:""}.${l.provider==="ollama"?" Відеокарта зараз зайнята.":""}${l.warn?`<div class="warn" style="margin-top:4px">${esc(l.warn)}</div>`:""}`;go=btn("locDo('stop',{},this)",I.pause+"Зупинити");}
  else if(!l.total&&l.mode==="mixed")st=`Частини для моделі підготує ШІ в сесії «Глосарій і переклад». Тоді тут з'явиться кнопка.`;
  else if(!l.ready)st=`Спершу аналіз гри: ШІ знайде тексти й витягне рядки.`;
  else if(!l.total){st=`Перекладе рядки, у яких ще немає українського тексту. Без глосарія терміни будуть різними, тож краще спершу скласти його.`;go=btn("locDo('start',{},this)","Почати переклад","primary");}
  else{st=l.done<l.total?`Готово ${fmt(l.done)} з ${fmt(l.total)} рядків.`:`Усі рядки для ${l.provider==="ollama"?"локальної моделі":esc(l.ptitle)} перекладено (${fmt(l.total)}).`;
   if(l.done<l.total)go=btn("locDo('start',{},this)",l.done?"Продовжити":"Почати переклад","primary");
   if(l.done&&!l.merged)go+=btn("locDo('merge',{},this)","Додати в переклад",l.done<l.total?"ghost":"primary");}}
 b+=`<div class="small muted" style="margin-top:6px">${l.provider==="ollama"?"Локальний переклад слабший, ніж в агента, особливо в діалогах":"Переклад іншою моделлю"}: після нього потрібні редактура й коректура.</div>`;
 const mn=l.model||l.provider==="ollama"&&LOC.models&&LOC.models[0];
 return `<div class="card" id="loccard"><div class="rowflex"><h2>ШІ-перекладач</h2><div class="st small muted">${st}${l.note?`<div class="warn">${esc(l.note)}</div>`:""}</div>${go}</div>${l.total?bar(l.done/l.total):""}
  <details style="margin-top:6px"><summary>${esc(pshort(l.ptitle))}${mn?" · "+esc(mn.replace(/^hf\.co\/[^/]+\//,"")):""}</summary><div style="margin-top:8px">${b}</div></details></div>`;}
/* money of one provider this month, against its limit: «$1,20 з $5 цього місяця» */
const usd=x=>"$"+(x<1?x.toFixed(x<0.1?3:2):x.toFixed(2)).replace(".",",");
function spendLine(l,pv){const m=(pv&&pv.month)||{},u=m.usd||l.month_usd||0,b=pv&&pv.budget_usd!=null?pv.budget_usd:l.budget_usd;
 return `Цього місяця на ${esc(l.ptitle)}: ${usd(u)}${b!=null?` з ${usd(b)} ліміту`:" · ліміту не задано"}${m.unpriced?" · <span class=\"warn\">ціна моделі невідома, гроші не пораховано</span>":""}.`;}
function renderOverview(){const d=DET,p=d.project,sc=d.scan,st=d.stats,ov=d.overview&&!d.overview.error?d.overview:{},c=ov.counts||{},hf=d.hotfix,rel=d.release,pk=rel.packages[0];
 const trp=st.words?st.tr_words/st.words:(st.tr_lines?1:0),started=st.lines>0||!!st.quick;
 const act=(js,label,cls="ghost")=>`<button class="${cls}" onclick="${js}">${label}</button>`;
 const date=t=>t?new Date(t*1000).toLocaleString("uk-UA",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"}):"";
 const line=(label,val,js,cls="")=>`<div class="kv ${js?"click":""}" ${js?`onclick="${js}"`:""}><span>${label}</span><b class="${cls}">${js?`<button class="rowlink" aria-label="${esc(label)}: ${esc(val)}">${val}</button>`:val}</b></div>`;
 /* next step: one suggestion with one action */
 let nx;const im=d.import&&!d.import.error?d.import:null;
 if(d.received)nx=[`Цей проєкт вам передав інший перекладач. ШІ перевірить його скрипти, підлаштує шляхи під ваш комп'ютер і скаже, що лишилося.`,act("claudeTask(DET.received)",I.term+"Перевірити й продовжити з ШІ","primary")];
 else if(im&&!im.lines&&trp<.999)nx=[`Додано готовий переклад «${esc((im.sources.at(-1)||{}).name||"")}». ШІ витягне з неї рядки, зіставить з оригіналом гри й перевірить.`,act("claudeTask(DET.import.prompt)",I.term+"Витягнути й перевірити з ШІ","primary")];
 else if(d.next)nx=[`${d.next.done?esc(d.next.done)+" ":""}Далі — «${esc(d.next.name)}».${d.next.open?` <span class="muted">Лишилося вирішити: ${esc(d.next.open)}</span>`:""}`,act("clNext()",I.term+`Почати сесію «${esc(d.next.name)}»`,"primary")];
 else if((!d.share||d.share.coord)&&askedTerms(d).length)nx=[`ШІ питає про терміни: ${askedTerms(d).length}. Оберіть варіант для кожного або прийміть усі, що він радить.`,act("glOpen('glossary')",I.book+"Вирішити","primary")];
 else if(d.stage&&d.stage.step&&stgIdle())nx=[`Сесію «${esc(d.stage.name)}» не закінчено: ${stgStep()}, «${esc(d.stage.steps[d.stage.step-1])}».`,act("stgGo(this)",I.play+"Продовжити етап","primary")];
 else if(!started)nx=[`Почніть з аналізу гри: ШІ знайде тексти, порахує обсяг і витрати. Або візьміть за основу готовий переклад іншого автора.`,act("claudeGo(false)",I.term+"Запустити ШІ","primary"),act("openImport()",I.plus+"Готовий переклад…")];
 else if(d.local&&d.local.mode==="local"&&d.local.ready&&locOn(d.local,trp))nx=[`Перекладає ${d.local.provider==="ollama"?"локальна модель":esc(d.local.ptitle)}. Запуск і прогрес — у вкладці «ШІ».`,act("setTab('claude')",I.term+"До перекладу","primary")];
 else if(!ov.editable&&trp<.999)nx=[`Переклад ще не зібрано${ov.draft?" — є чернетки перекладачів":""}. Продовжіть роботу з ШІ.`,act("claudeGo(true)",I.term+"Продовжити з ШІ","primary")];
 else if(c.todo)nx=[`Неперекладених рядків: ${fmt(c.todo)}.`,act("edGoFilter('todo')",I.edit+"Відкрити в редакторі","primary")];
 else if(ov.unbuilt)nx=[`${ov.unbuilt} ${plural(ov.unbuilt,"ваша правка ще не в грі","ваші правки ще не в грі","ваших правок ще не в грі")} — мод треба перезібрати.`,modBtn()];
 else if(hf&&hf.count)nx=[`Від v${esc(hf.snapshot)} змінено ${fmt(hf.count)} ${plural(hf.count,"рядок","рядки","рядків")} — можна випускати хотфікс v${esc(hf.next)}.`,act("setTab('release')",I.term+"До хотфікса","primary")];
 else if(!pk)nx=[`Переклад готовий, релізу ще немає.`,act("setTab('release')",I.term+"Підготувати реліз","primary")];
 else if(pk.outdated)nx=[`Гра оновилася після релізу v${esc(pk.version)} — перевірте, чи мод ще працює.`,act("setTab('release')",I.term+"До релізу","primary")];
 else nx=[`Усе зроблено: реліз v${esc(pk.version)} відповідає перекладу${c.warn?` (рядків з попередженнями: ${fmt(c.warn)} — можна переглянути)`:""}.`,c.warn?act("edGoFilter('warn')",I.edit+"Переглянути"):""];
 /* tiles */
 const tTr=`<div class="card"><h2>Переклад</h2>${started?`<div class="big">${pct(trp)}</div>${bar(trp)}
   <div class="small muted" style="margin-top:5px">${fmt(st.tr_lines)} з ${fmt(st.lines||0)} рядків · ${fmt(st.words||(st.quick&&st.quick.words)||0)} англ. слів${ov.draft&&!ov.editable?" · чернетки":""}</div>`:`<div class="muted">Обсяг порахує ШІ на етапі аналізу.</div>`}${locMode(d,trp)}</div>`;
 const tQ=`<div class="card"><h2>Якість</h2>${st.lines?line("Неперекладені",fmt(c.todo||0),c.todo?"edGoFilter('todo')":"",c.todo?"warn":"ok")
   +line("З попередженнями",fmt(c.warn||0),c.warn?"edGoFilter('warn')":"",c.warn?"warn":"ok")
   +line("Усі перевірки","відкрити","setTab('check')")
   +line("Змінено на перевірках",fmt(c.reviewed||0),c.reviewed?"edGoFilter('reviewed')":"")
   +line("Ручні виправлення",fmt(c.overrides||0),c.overrides?"edGoFilter('overrides')":""):`<div class="muted small">З'явиться, коли будуть рядки.</div>`}</div>`;
 const tR=`<div class="card"><h2>Реліз</h2>${pk?`<div class="big">v${esc(pk.version||"?")}</div><div class="small muted">${new Date(pk.mtime*1000).toLocaleDateString("uk-UA")} · ${pk.outdated?'<span class="warn">гра оновилася після релізу</span>':'<span class="ok">збірка гри та сама</span>'}</div>
   <div style="margin-top:7px">${hf&&hf.snapshot?(hf.count?line(`Хотфікс v${esc(hf.next)}`,`${fmt(hf.count)} ${plural(hf.count,"зміна","зміни","змін")}`,"setTab('release')","warn"):line(`Від v${esc(hf.snapshot)}`,"змін немає","","ok")):line("Знімок релізу","немає","setTab('release')","warn")}</div>`
   :`<div class="muted">Релізу ще немає.</div>`}</div>`;
 const tE=`<div class="card"><h2>Ваші правки</h2><div class="big">${fmt(ov.edits||0)}</div><div class="small muted">${ov.edits?`у ${fmt(ov.edited_lines)} ${plural(ov.edited_lines,"рядку","рядках","рядках")} · `:""}через «Редактор»</div>
   <div style="margin-top:7px">${ov.unbuilt?line("Ще не в грі",fmt(ov.unbuilt),"","warn"):ov.edits?line("Усі вже в грі","так","","ok"):act("edGo('')",I.edit+"Відкрити редактор")}</div></div>`;
 /* game */
 const refs=ov.refs||[],refTxt=refs.includes("pl")?'<span class="ok">польська — головна довідка</span>':refs.includes("cs")?'<span class="warn">чеська (польської немає)</span>':refs.includes("ru")?'<span class="warn">лише російська (запасна)</span>':'<span class="muted">ще не визначено</span>';
 const langs=sc&&sc.langs.length?sc.langs.map(l=>`<span class="lang ${l==="pl"?"ref":l==="uk"?"uk":""}">${l}${l==="uk"?" · вже є?":""}</span>`).join(""):`<span class="muted small">у архівах рушія — стануть відомі після аналізу</span>`;
 const game=`<div class="card"><h2>Гра</h2><div style="font-weight:600;margin-bottom:2px">${esc(p.title)}</div>
   <div class="small muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:6px" title="${esc(p.game_path||"")}">${esc(p.game_path||"шлях не вказано")}</div>
   ${line("Магазин",esc([(p.store||"тека").toUpperCase(),p.store==="steam"&&p.appid?"app "+p.appid:"",d.build?"збірка "+d.build:""].filter(Boolean).join(" · ")))}
   ${line("Рушій",esc([shortEng(p.engine)||"?",sc?sc.evidence.join(" · "):""].filter(Boolean).join(" · ")))}
   ${line("Довідка для роду й ти/ви",refTxt)}${line("Шрифтів у теці гри",sc?sc.fonts:"—")}${d.mod&&(d.mod.at||d.mod.marked)?line("Мод у грі",d.mod.marked?"тестовий":"зібрано "+date(d.mod.at),"",d.mod.marked||ov.unbuilt?"warn":""):""}
   <div style="margin-top:6px">${langs}</div>${d.mod&&d.mod.can?`<div class="rowflex" style="margin-top:8px">${ov.editable?modBtn("ghost"):""}${d.mod.test?act("modGo('test',this)",I.eye+"Тестовий мод"):""}</div>`:""}</div>`;
 const glos=`<div class="card"><h2>Глосарій і персонажі</h2>${line("Термінів",fmt(ov.terms||0),"glOpen('glossary')")}${line("Персонажів",fmt(ov.chars||0),"glOpen('characters')")}
   <div class="rowflex" style="margin-top:8px">${act("glOpen('glossary')",I.book+(ov.glossary?"Глосарій":"Почати глосарій"))}${act("glOpen('characters')",I.book+(ov.characters?"Персонажі":"Додати персонажів"))}${!ov.glossary&&!ov.characters?'<span class="muted small">Їх складе ШІ перед перекладом, або почніть самі.</span>':""}${d.share?act("propOpen(this)",I.plus+"Запропонувати термін…"):""}</div>${propList(d)}</div>`;
 const files=`<div class="card"><h2>Файли проєкту</h2>${(ov.files||[]).map(f=>`<div class="check"><span class="lbl"><span style="font-family:Consolas,monospace;font-size:12px">${esc(f.name)}</span><span class="note">${esc(f.note)}${f.note?" · ":""}змінено ${date(f.mtime)}</span></span></div>`).join("")||'<span class="muted small">Файлів перекладу ще немає.</span>'}
   <div class="rowflex" style="margin-top:8px">${act("openDir('project',this)",I.folder+"Робоча тека")}${act("exportGo(this)",I.ext+"Передати проєкт")}<span class="small muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:260px" title="${esc(p.dir)}">${esc(p.dir)}</span></div>
   ${im?"":`<div class="rowflex" style="margin-top:4px">${act("openImport()",I.plus+"Додати готовий переклад")}<span class="small muted">щоб перевірити й покращити його</span></div>`}</div>`;
 const mb=n=>n>=1048576?(n/1048576).toFixed(1)+" МБ":Math.max(1,Math.round((n||0)/1024))+" КБ",rp=im&&im.report;
 const impCard=im?`<div class="card"><h2>Готовий переклад</h2>${im.sources.map(x=>`<div class="check"><span class="lbl"><b style="font-weight:600">${esc(x.name)}</b>
    <span class="note">${esc([x.author?"автор: "+x.author:"",x.files.length+" "+plural(x.files.length,"файл","файли","файлів"),mb(x.size),"додано "+x.added].filter(Boolean).join(" · "))}${x.url?` · <span title="${esc(x.url)}">${esc(x.url.replace(/^https?:\/\//,"").slice(0,40))}</span>`:""}</span></span>${im.lines?"":`<button class="ghost mini" data-n="${esc(x.name)}" onclick="impDrop(this)" title="Прибрати з проєкту. Копія піде в кошик Windows, ваш файл лишиться на місці.">${I.trash}Прибрати</button>`}</div>`).join("")}
   <div style="margin-top:6px">${im.lines?line("Рядків з готового перекладу",fmt(im.lines)+(rp&&rp.text_units?" з "+fmt(rp.text_units):""))
    +line("Змінено нашим конвеєром",fmt(im.changed),im.changed?"edGoFilter('imp')":"",im.changed?"warn":"")
    +(rp?line("Не було в готовому перекладі",fmt(rp.missing),"",rp.missing?"warn":"ok")+line("Лишилися англійською",fmt(rp.same_as_en),"",rp.same_as_en?"warn":"ok")
     +line("Змінні, теги чи переноси не збігалися",fmt(rp.problems),"",rp.problems?"warn":"ok"):"")
    :`<div class="muted small">Рядки з нього ще не витягнуто — це зробить ШІ.</div>`}</div>
   <div class="rowflex" style="margin-top:8px">${act("claudeTask(DET.import.prompt)",I.term+(im.lines?"Продовжити перевірку з ШІ":"Витягнути й перевірити з ШІ"),im.lines?"ghost":"primary")}${act("openImport()",I.plus+"Додати ще файли")}</div></div>`:"";
 const cover=d.images.ua_cover?`<div class="card"><h2>Локалізована обкладинка</h2><button class="imgbtn" onclick="big('${esc(d.images.ua_cover).replace(/\\/g,"\\\\")}')" title="Показати в повному розмірі"><img class="cover fade" alt="Локалізована обкладинка" loading="lazy" style="max-height:190px;object-fit:cover" onload="this.classList.add('in')" src="${img(d.images.ua_small||d.images.ua_cover)}"></button></div>`:"";
 setPage(`<div class="nextstep">${I.info}<div style="flex:1"><h2>Наступний крок</h2><div>${nx[0]}</div></div>${nx[2]||""}${nx[1]||""}</div>
  ${d.health?`<div class="banner warn" style="align-items:flex-start">${I.warn}<span><b>Проблеми з файлами проєкту</b>${d.health.bad.slice(0,6).map(x=>`<div>${esc(x)}</div>`).join("")}${d.health.bad.length>6?`<div class="muted">і ще ${d.health.bad.length-6}</div>`:""}</span><button onclick="claudeTask(DET.health.prompt)">${I.term}Виправити з ШІ</button></div>`:""}
  ${ov.error?`<div class="banner warn">${I.warn}<span>Частину даних не вдалося прочитати: ${esc(ov.error)}</span></div>`:""}
  <div class="ovgrid4">${tTr}${tQ}${tR}${tE}</div>
  <div class="ovgrid2">${game}${glos}</div>
  ${d.import&&d.import.error?`<div class="banner warn">${I.warn}<span>Готовий переклад не вдалося прочитати: ${esc(d.import.error)}</span></div>`:""}
  <div class="ovgrid2">${impCard}${files}${cover}</div>`);}
/* find and replace: nothing is written before the user has seen every line and pressed «Замінити»; one click takes it back */
let RP=[],RPUNDO=[],rpSeq=0;
function rpOpen(){if(edDirty())return toast("Спершу збережіть (Ctrl+Enter) або скасуйте (Esc) зміни");if(!ED.info||!ED.info.editable)return toast("Переклад ще не зібрано — замінювати нічого");
 const s=String(getSelection()).trim();if(s&&s.length<60&&!s.includes("\n"))$("rp-f").value=s;rpStale();openM("m-rep",$("rp-f"));$("rp-f").select();}
function rpStale(){rpSeq++;RP=[];RPUNDO=[];$("rp-list").innerHTML="";$("rp-n").textContent="";$("rp-do").disabled=true;$("rp-do").textContent="Замінити";}
async function rpFind(){rpStale();const f=$("rp-f").value;if(!f)return;const my=rpSeq;
 try{const r=await busy($("rp-go"),()=>api("/api/replace/find",{id:CUR,find:f,repl:$("rp-r").value,case:$("rp-c").checked,word:$("rp-w").checked}));if(my!==rpSeq)return;
  RP=r.items.map(x=>({...x,on:!x.bad.length}));
  $("rp-list").innerHTML=RP.length?`<table>${RP.map((x,i)=>{const[o,n]=diffHL(x.old,x.new);return `<tr><td style="width:1%"><input type="checkbox" aria-label="Замінити в цьому рядку" ${x.on?"checked":""} onchange="RP[${i}].on=this.checked;rpCount()"></td><td class="small"><div class="muted">${esc(x.en)}</div><div>${o}</div><div>${n}</div>${x.bad.length?`<div class="warn">${esc(x.bad.join("; "))}</div>`:""}</td></tr>`;}).join("")}</table>`:`<span class="muted">Такого в перекладі немає${$("rp-w").checked?" — спробуйте без «ціле слово»":""}.</span>`;
  RP.total=r.total;rpCount();}catch(e){toast(e.message);}}
function rpCount(){const n=RP.filter(x=>x.on).length;$("rp-do").disabled=!n;$("rp-do").textContent=n?`Замінити (${fmt(n)})`:"Замінити";$("rp-n").textContent=RP.length?`Знайдено рядків: ${fmt(RP.total)}${RP.total>RP.length?`, показано перші ${fmt(RP.length)}`:""}`:"";}
async function rpDo(btn){const undo=RPUNDO.length>0,items=undo?RPUNDO:RP.filter(x=>x.on).map(x=>({k:x.id,base:x.old,uk:x.new}));if(!items.length)return;$("rp-do").disabled=true;
 let r;try{r=await api("/api/replace",{id:CUR,items});}catch(e){toast(e.message);$("rp-do").disabled=false;return;}
 rpStale();$("rp-list").innerHTML=`<div class="banner">${I.check}<span>${undo?"Повернуто":"Замінено"} рядків: ${fmt(r.saved.length)}.${r.conflicts?` Пропущено ${fmt(r.conflicts)}: їх тим часом змінено.`:""}${undo?"":" Щоб зміни потрапили в гру, перезберіть мод."}</span></div>`;
 if(!undo&&r.saved.length){RPUNDO=r.saved.map(x=>({k:x.id,base:x.new,uk:x.old}));$("rp-do").textContent="Скасувати цю заміну";$("rp-do").disabled=false;}
 if(TAB==="editor")edLoad(true,ED.sel,true);}
