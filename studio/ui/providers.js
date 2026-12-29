function trSet(){const box=$("trset"),l=DET&&DET.local;if(!box)return;
 if(!l){box.innerHTML=`<span class="muted">Для цього проєкту вибору немає.</span>`;return;}
 const ps=PROV?PROV.providers:[{name:l.provider,title:l.ptitle,ready:true}],pv=ps.find(x=>x.name===l.provider)||{},off=l.running,cl=l.mode==="claude",t=esc(pshort(l.ptitle)),dis=off||cl?"disabled":"";
 let model,state="";
 if(l.provider==="ollama"){  // an empty answer is asked again: Ollama may have been closed or without models when Studio asked
  if(!cl&&(!LOC||!LOC.wait&&!(LOC.models||[]).length&&Date.now()-(LOC.t||0)>3000)){LOC={wait:true};locModels().then(()=>{if(TAB==="settings")trSet();});}
  const ms=(LOC&&LOC.models)||[],cur=ms.includes(l.model)?l.model:ms[0];
  model=ms.length?`<select id="smodel" aria-label="Модель" style="min-width:300px;max-width:100%" ${dis} onchange="locDo('set',{model:this.value})">${ms.map(m=>`<option value="${esc(m)}" ${m===cur?"selected":""}>${esc(m.replace(/^hf\.co\/[^/]+\//,""))}</option>`).join("")}</select>`
   :`<select id="smodel" aria-label="Модель" style="min-width:300px" disabled><option>${LOC&&LOC.wait?"Шукаю моделі в Ollama…":"Моделей ще немає"}</option></select>`;
  state=LOC&&!LOC.wait&&!ms.length?`<span class="warn">${LOC.ok?"Моделей в Ollama ще немає.":"Ollama не відповідає."}</span> <button class="ghost mini" onclick="locModels(this).then(trSet)">Перевірити ще раз</button> Встановити все потрібне можна у вкладці «ШІ», у смужці «ШІ-перекладач».`:"на цьому комп'ютері · безкоштовно";}
 else{model=modelPick("smodel",pv.models||[],l.model,"locDo('set',{model:this.value.trim()})",off||cl).replace(/^<(select|input) /,'<$1 aria-label="Модель" ');
  const m=pv.month||{},u=m.usd||l.month_usd||0,bu=pv.budget_usd!=null?pv.budget_usd:l.budget_usd;
  state=`через API · цього місяця ${usd(u)}${bu!=null?` з ${usd(bu)}`:" · ліміту не задано"}${m.unpriced?` · <span class="warn">ціна моделі невідома</span>`:""}`+(bu!=null?`<span class="trbar">${limBar(u,bu,"Витрати цього місяця: "+l.ptitle)}</span>`:"");}
 if(l.why)state+=`<div><span class="warn">${esc(cap(l.why))}.</span> <button class="ghost mini" onclick="provOpen(this,'${l.provider}')">${l.why.includes("ключ")?"Додати ключ":"Змінити ліміт"}</button></div>`;
 if(cl)state="Не потрібно, коли перекладає лише агент.";
 const opt=(k,title,desc)=>`<label class="tropt"><input type="radio" name="trmode" value="${k}" ${l.mode===k?"checked":""} onchange="locDo('set',{mode:this.value})"><span class="t">${title}<span class="trchip" data-mode="${k}"></span></span><span class="d">${desc}</span></label>`;
 box.innerHTML=`<fieldset class="tropts" ${off?"disabled":""}><legend class="vh">Хто перекладає цю гру</legend>
   ${opt("claude","Агент","Усе перекладає агент — ШІ, що веде весь проєкт: аналіз, глосарій, редактуру, збірку. Найкраща якість.")}
   ${opt("mixed","Агент + "+t,`Діалоги й записки — агент; інтерфейс, предмети й описи — ${t}.`)}
   ${opt("local",t,`Усе перекладає ${t} ${l.pkind==="local"?"на вашому комп'ютері":"через API з вашим ключем"}. Після нього потрібна вичитка.`)}</fieldset>
  <div class="trmodel ${cl?"off":""}"><span class="trlbl" aria-hidden="true">Модель</span>
   <select id="sprov" aria-label="Провайдер" style="min-width:200px" ${dis} onchange="locDo('set',{provider:this.value})">${ps.map(x=>`<option value="${x.name}" ${x.name===l.provider?"selected":""}>${esc(x.title)}${x.ready?"":String(x.why).includes("ключ")?" (немає ключа)":" (ліміт вичерпано)"}</option>`).join("")}</select>${model}</div>
  <div class="trstate small muted">${state}</div>
  <div class="small muted" style="margin-top:6px">Агент працює через: ${agentLabel()}. <button class="ghost mini" onclick="agOpen()">Змінити</button></div>
  <div class="small ${off?"warn":"muted"}" style="margin-top:6px">${off?"Зараз іде переклад. Щоб змінити вибір, зупиніть його у вкладці «ШІ».":"Вибір діє на рядки без перекладу. Запуск і прогрес — у вкладці «ШІ»."}</div>`;
 trPrices();}
/* a small price tag beside each choice: the forecast of the whole project, as in «Витрати» (asked once per provider and model) */
let TRP=null;
const trKey=()=>{const l=DET&&DET.local;return l&&CUR+"|"+l.provider+"|"+l.model;};
async function trPrices(){const id=CUR,k=trKey();if(!k)return;
 if(!TRP||TRP.k!==k){TRP={k,v:undefined};trChips();try{TRP.v=await api("/api/mode_prices?id="+encodeURIComponent(id));}catch(e){TRP.v=false;}if(TRP.k!==k)return;}
 trChips();if(STP&&id===CUR&&$("stepsbox"))stpDraw();}
function trChips(){const v=TRP&&TRP.v,tip="Прогноз усього проєкту, як у «Витратах»: агент (аналіз, глосарій, редактура, збірка) за цінами API ("+agentCost()+"); після «+» — час відеокарти або гроші провайдера.";
 document.querySelectorAll("#trset .trchip").forEach(c=>{const x=v&&v[c.dataset.mode];
  c.textContent=v===undefined?"…":v===false?"":v===null?"ціна — після аналізу":!x||x.usd==null?"":"≈ $"+Math.round(x.usd)+(x.gpu?" + "+x.gpu:x.other!=null?" + "+usd(x.other):"");
  c.title=v?tip:"";});}
/* One row per provider, its form opens under the row (PSEL; null: all closed). Every field is saved on change by itself:
   after that only the summaries are redrawn (provPaint), so the field being typed in next is never replaced. */
let PVKEY=false,PVQ=Promise.resolve();
const provNum=x=>x==null?"":String(x).replace(".",","),provOn=p=>p.kind==="local"?!!(p.checked||(p.all||{}).lines):p.name==="custom"?!!p.url:p.key;
function provSum(p){const m=p.month||{},spent=p.kind==="local"?"":` · цього місяця ${usd(m.usd||0)}${p.budget_usd!=null?` з ${usd(p.budget_usd)}`:""}`;
 if(!provOn(p))return p.kind==="local"?"На цьому комп'ютері, безкоштовно":"Не підключено";
 if(p.why&&p.key)return `<span class="warn">${esc(cap(p.why))}</span>`;
 return `${p.model?esc(p.model.replace(/^hf\.co\/[^/]+\//,"")):"Модель не обрано"}${spent}${p.kind==="cloud"&&!p.checked?" · ще не перевірено":""}`;}
const provIcon=p=>!provOn(p)?`<span class="muted" aria-hidden="true">○</span>`:p.kind==="cloud"&&(p.why||!p.checked)?`<span class="warn" aria-hidden="true">${I.warn}</span>`:`<span class="ok" aria-hidden="true">${I.check}</span>`;
function provFacts(p){const m=p.month||{},b=p.balance;let h="";
 if(p.budget_usd!=null)h+=`<div class="small muted">${usd(m.usd||0)} з ${usd(p.budget_usd)}</div>${limBar(m.usd||0,p.budget_usd,"Витрати цього місяця: "+p.title)}`;
 if(p.budget_tokens!=null)h+=`<div class="small muted" style="margin-top:4px">${ntok(m.tokens||0)} з ${ntok(p.budget_tokens)} токенів</div>${limBar(m.tokens||0,p.budget_tokens,"Токени цього місяця: "+p.title)}`;
 h+=`<div style="margin-top:8px"><div class="kv"><span>Цього місяця</span><b>${p.kind==="local"?"":usd(m.usd||0)+" · "}${ntok(m.tokens||0)} токенів · ${fmt(m.lines||0)} рядків</b></div>`;
 if(b)h+=`<div class="kv"><span>Баланс у провайдера</span><b class="${b.error?"warn":""}">${b.error?esc(b.error):(b.left!=null?usd(+b.left):"—")+(b.limit!=null?` (ліміт ключа ${usd(+b.limit)})`:"")}</b></div>`;
 else if(p.kind==="cloud"&&p.billing)h+=`<div class="kv"><span>Баланс у провайдера</span><b>${provLink(p.billing)}</b></div>`;
 if(p.rl)h+=`<div class="kv"><span>Квоти в останній відповіді</span><b>${rlText(p.rl)||"—"}</b></div>`;
 if(p.name==="anthropic"&&AG&&p.key)h+=`<div class="kv"><span>Хто користується ключем</span><b>${AG.auth==="key"?"агент і переклад":"лише переклад; агент — через акаунт"}</b></div>`;
 return h+"</div>";}
const provLink=t=>{const[h,...r]=t.split(" → ");return /^[a-z0-9.-]+\.[a-z]+$/.test(h)?`<a href="https://${h}" target="_blank" rel="noopener">${h}</a>${r.map(x=>" → "+esc(x)).join("")}`:esc(t);};
const provPrice=p=>p.price_in!=null||p.price_out!=null?"ваша ціна":p.price?"ціна провайдера; впишіть свою, якщо вона інша":"ціна невідома: впишіть, щоб рахувати гроші";
function provForm(p){const pr=p.price,cloud=p.kind==="cloud",ask=cloud&&(!p.key||PVKEY),on=provOn(p)||!cloud;let h=p.note?`<div class="small muted" style="margin-bottom:10px">${esc(p.note)}</div>`:"";
 if(p.url_edit)h+=`<div class="rowflex"><label for="pv-url">Адреса сервера</label><input id="pv-url" spellcheck="false" style="flex:1;min-width:200px" value="${esc(p.url)}" placeholder="http://127.0.0.1:8000/v1" onchange="provSet('url',this)"></div>`;
 if(ask)h+=`<div class="rowflex"><label for="pv-key">Ключ API</label><input id="pv-key" type="password" autocomplete="off" spellcheck="false" style="flex:1;min-width:200px" placeholder="${p.needs_key?"Вставте ключ":"Якщо сервер його просить"}" onkeydown="if(event.key==='Enter')provCheck($('pv-check'))"><button class="primary" id="pv-check" onclick="provCheck(this)">${p.key?"Замінити":"Підключити"}</button>${p.key?`<button class="ghost" onclick="PVKEY=false;provDraw();provFocus()">Скасувати</button>`:""}</div>${p.keys?`<div class="small muted" style="margin:-4px 0 10px">Де взяти ключ: ${provLink(p.keys)}</div>`:""}`;
 else if(cloud)h+=`<div class="rowflex"><span class="lbl">Ключ API</span><span style="flex:1;min-width:48px">…${esc(p.tail)}${p.key_from==="env"?` <span class="small muted">зі змінної Windows ${esc(p.env)}</span>`:""}</span><button class="ghost mini" id="pv-check" onclick="provCheck(this)" title="Спитати в провайдера, які моделі є і скільки грошей лишилося">${I.refresh}Перевірити</button><button class="ghost mini" onclick="PVKEY=true;provDraw();$('pv-key').focus()">Замінити…</button>${p.key_from==="own"?`<button class="ghost mini danger" onclick="provForget(this)">Забути</button>`:""}</div>`;
 if(on){h+=`<div class="rowflex"><label for="pv-model">Модель</label>${modelPick("pv-model",p.models,p.model,"provSet('model',this)",false,"Натисніть «Перевірити»")}${cloud?"":`<button class="ghost" id="pv-check" onclick="provCheck(this)" title="Спитати в програми, які моделі є">${I.refresh}Перевірити</button>`}</div>`;
  if(cloud)h+=`<div class="rowflex"><label for="pv-pin">Ціна, $ за 1 млн</label><input id="pv-pin" inputmode="decimal" style="width:84px" title="Запит: ціна за 1 млн токенів, $" value="${provNum(p.price_in)}" placeholder="${pr?provNum(pr[0]):"запит"}" onchange="provSet('price_in',this)"><input id="pv-pout" inputmode="decimal" style="width:84px" title="Відповідь: ціна за 1 млн токенів, $" aria-label="Ціна відповіді за 1 млн токенів, $" value="${provNum(p.price_out)}" placeholder="${pr?provNum(pr[1]):"відповідь"}" onchange="provSet('price_out',this)"><span class="small muted" id="pv-pnote" style="flex:1;min-width:90px">${provPrice(p)}</span></div>
   <div class="rowflex"><label for="pv-bu">Ліміт на місяць</label><span class="muted">$</span><input id="pv-bu" inputmode="decimal" style="width:84px" value="${provNum(p.budget_usd)}" placeholder="немає" onchange="provSet('budget_usd',this)"><span class="pair"><label for="pv-bt">або токенів</label><input id="pv-bt" inputmode="numeric" style="width:104px" value="${p.budget_tokens??""}" placeholder="немає" onchange="provSet('budget_tokens',this)"></span></div>`;}
 return `<div class="provform" id="pv-form">${h}<div id="pv-state" class="small" role="status"></div>${on?`<div id="pv-facts">${provFacts(p)}</div>`:""}</div>`;}
function provDraw(){const box=$("prov-body");if(!box||!PROV)return;const by=k=>PROV.providers.filter(p=>p.kind===k);
 const row=p=>{const o=p.name===PSEL;return `<button class="pvrow" data-pv="${p.name}" aria-expanded="${o}" onclick="provToggle('${p.name}')"><span data-i>${provIcon(p)}</span><span><b>${esc(p.title)}</b><span class="small muted" data-s>${provSum(p)}</span></span><span class="chev">${I.down}</span></button>${o?provForm(p):""}`;};
 box.innerHTML=`<div class="pvgroup">На цьому комп'ютері</div>${by("local").map(row).join("")}<div class="pvgroup">Через інтернет, з вашим ключем</div>${by("cloud").map(row).join("")}`;}
function provPaint(){if(!$("prov-body")||!PROV)return;for(const p of PROV.providers){const r=document.querySelector(`[data-pv="${p.name}"]`);if(!r)continue;
  r.querySelector("[data-i]").innerHTML=provIcon(p);r.querySelector("[data-s]").innerHTML=provSum(p);
  if(p.name!==PSEL)continue;if($("pv-facts"))$("pv-facts").innerHTML=provFacts(p);if($("pv-pnote"))$("pv-pnote").textContent=provPrice(p);
  if($("pv-pin")){$("pv-pin").placeholder=p.price?provNum(p.price[0]):"запит";$("pv-pout").placeholder=p.price?provNum(p.price[1]):"відповідь";}}}
function provFocus(){const e=$("pv-key")||$("pv-model")||$("pv-check")||document.querySelector(".pvrow");if(e)e.focus({preventScroll:true});const f=$("pv-form");if(f)f.scrollIntoView({block:"nearest"});}
function provToggle(n){PVKEY=false;PSEL=PSEL===n?null:n;provDraw();const r=document.querySelector(`[data-pv="${n}"]`);r.focus({preventScroll:true});if(PSEL)$("pv-form").scrollIntoView({block:"nearest"});}
function provSay(name,t,bad){const s=$("pv-state");if(s&&PSEL===name){s.className="small "+(bad?"bad":"ok");s.textContent=t;}else if(bad)toast(t);}
function provSet(field,el){const name=PSEL,value=el.value.trim();  // one after another: every answer is the whole state
 return PVQ=PVQ.then(async()=>{try{PROV=await api("/api/providers/set",{name,[field]:value});el.removeAttribute("aria-invalid");provSay(name,"Збережено");provPaint();provAfter();}
  catch(e){el.setAttribute("aria-invalid","true");provSay(name,e.message,true);}});}
async function provAfter(){provCard();if(!CUR||!DET)return;if(TAB==="overview"){refreshDetails(true);return;}
 if(TAB==="settings"){const id=CUR;try{const a=await api("/api/activity?id="+encodeURIComponent(id));if(id===CUR&&a.local){DET.local=a.local;trSet();}}catch(e){}}}
async function provCheck(btn){const name=PSEL,body={name},k=$("pv-key")&&$("pv-key").value.trim(),u=$("pv-url")&&$("pv-url").value.trim(),p=PROV.providers.find(x=>x.name===name);
 if(k)body.key=k;if(u!=null)body.url=u;if($("pv-key")&&!k&&p.needs_key){$("pv-key").focus();provSay(name,"Вставте ключ API",true);return;}
 let err="",r;try{await busy(btn,async()=>{await PVQ;if(k||u!=null){PROV=await api("/api/providers/set",body);PVKEY=false;}r=await api("/api/providers/check",{name});PROV=r;});}catch(e){err=e.message;}
 if(PSEL===name){if(!err||k&&!PVKEY)provDraw();if(document.activeElement===document.body)provFocus();}else provPaint();agDraw();
 provSay(name,err||(r.found?`Зв'язок є. Моделей: ${fmt(r.found)}`:"Зв'язок є, але моделей не знайдено"),!!err);provAfter();}
async function provForget(btn){try{PROV=await busy(btn,()=>api("/api/providers/set",{name:PSEL,forget:true}));toast("Ключ забуто"+(PSEL==="anthropic"?". Агент працює через акаунт Claude":""));agDraw();}catch(e){toast(e.message);return;}provDraw();provAfter();provFocus();}
const costSay=(box,id,h)=>{if(CUR===id&&$(box))$(box).innerHTML=h;};  // the answer may come when another game is open
