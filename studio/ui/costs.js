function renderCost(){const eng=(DET.project.engine||"").toLowerCase();
 const guess=eng.includes("gamemaker")?"complex":eng.includes("unreal")||eng.includes("unity")?"medium":"simple";
 $("page").innerHTML=`<div class="card" style="margin-bottom:14px">${cardHead("Провайдери й ліміти",`<button class="ghost" onclick="provOpen(this)">${I.plus}Підключити чи налаштувати…</button>`)}<div id="provcard"><span class="spin"></span></div></div>
  <div class="card" style="margin-bottom:14px"><h2>Прогноз витрат</h2>
  <div class="rowflex" style="margin-bottom:10px"><label for="cx">Складність:</label><select id="cx">
   <option value="simple">Проста — тексти у відкритих файлах, шрифти готові</option>
   <option value="medium">Середня — архіви рушія, шифрування, заміна шрифту</option>
   <option value="complex">Складна — нестандартні формати, домальовування літер</option></select>
   <button class="primary" onclick="runEst(this)">${I.calc}Порахувати</button></div><div id="est" class="muted small">Оцінка за моделями зі скілу (references/models.json) і виміряними лімітами підписки.</div></div>
  <div class="card" style="margin-bottom:14px"><h2>Економія токенів</h2><div id="cacheStats" class="small muted"></div></div>
  <div class="card" style="margin-bottom:14px"><h2>Переклад зі Studio</h2><div id="use"><span class="spin"></span></div></div>
  <div class="card"><h2>Сесії ШІ</h2><div class="rowflex"><button onclick="runActual(this)">${I.search}Знайти сесії ШІ цього проєкту</button></div><div id="act" style="margin-top:10px"></div></div>`;
 $("cx").value=guess;useLoad();provLoad().then(provCard);}
/* local model, free clouds and single lines by Claude: measured, every request is in llm_usage.jsonl */
const dur=s=>s<60?Math.round(s)+" с":s<5400?Math.round(s/60)+" хв":(s/3600).toFixed(1).replace(".",",")+" год",
 tok=n=>n>=1e6?(n/1e6).toFixed(1).replace(".",",")+" млн":n>=1e4?Math.round(n/1e3)+" тис.":fmt(n);
async function useLoad(){const id=CUR;let r;try{r=await api("/api/usage?id="+encodeURIComponent(id));}catch(e){r=null;}const box=$("use");if(!box||id!==CUR)return;
 if(!r){box.innerHTML=`<span class="muted">Не вдалося прочитати журнал.</span>`;return;}
 const cached=r.reduce((n,g)=>n+(g.cached||0),0),stats=$("cacheStats");
 if(stats){
  stats.textContent=`Провайдери за журналом · ${fmt(cached)} кешованих вхідних токенів. Вони можуть оплачуватися зі знижкою.`;
  api("/api/cache?id="+encodeURIComponent(id)).then(m=>{
   if(stats.isConnected&&CUR===id)stats.insertAdjacentHTML("afterbegin",`<div>За цей запуск Studio · повторно використано відповідей: <b>${fmt(m.hits)}</b> · орієнтовно заощаджено <b>${fmt(m.estimated)}</b> вхідних токенів.</div>`);
  }).catch(()=>{});
 }
 if(!r.length){box.innerHTML=`<span class="muted small">Порожньо. Тут з'являться час, токени й електрика, коли перекладатиме локальна модель або кнопки «Перекласти» в редакторі.</span>`;return;}
 const row=g=>{const loc=g.by==="local";return `<tr><td>${g.by==="claude"?"ШІ":esc(g.model.replace(/^hf\.co\/[^/]+\//,"").replace(/-GGUF(:.*)?$/,""))}<div class="small muted">${loc?"на цьому комп'ютері":g.by==="claude"?"окремі рядки й перевірка"+(g.via==="key"?" · ключ API":""):"через API: "+esc(provTitle(g.by))}</div></td><td class="num">${fmt(g.lines)}</td><td class="num">${dur(g.sec)}</td><td class="num">${tok(g.in)}</td><td class="num">${tok(g.out)}</td><td class="num">${loc?(g.sec?Math.round(g.out/g.sec)+"/с":"—"):"—"}</td><td class="num">${loc&&g.wh?(g.wh/1000).toFixed(g.wh<10?3:2).replace(".",",")+" кВт·год":"—"}</td><td class="num">${g.unpriced&&!g.usd?`<span class="warn" title="Ціна моделі невідома: впишіть її в налаштуваннях Studio (шестерня внизу бічної панелі)">?</span>`:g.usd?usd(g.usd):"$0"}</td></tr>`;};
 box.innerHTML=`<table><tr><th>Модель</th><th class="num">Рядків</th><th class="num">Час</th><th class="num">Токени: запит</th><th class="num">Токени: відповідь</th><th class="num">Швидкість</th><th class="num">Електрика</th><th class="num">Ціна</th></tr>${r.map(row).join("")}</table>
 <div class="small muted" style="margin-top:6px">Електрика — лише відеокарта. Ціна ШІ — API-еквівалент: на підписці окремо не списується, але витрачає ліміт; рядок «ключ API» — справжні гроші. Ціна інших провайдерів — справжні гроші з вашого балансу в них.</div>`;}
/* other translators: keys, prices and monthly limits (studio.py providers_*); what was spent is counted over every game */
let PROV=null,PSEL=null;
async function provLoad(){try{PROV=await api("/api/providers");}catch(e){}return PROV;}
const provTitle=n=>{const x=PROV&&PROV.providers.find(p=>p.name===n);return x?x.title:n;};
const ntok=n=>n>=1e6?(n/1e6).toFixed(n>=1e7?0:1).replace(".",",")+" млн":n>=1e3?Math.round(n/1e3)+" тис.":String(n||0);
function limBar(used,lim,label){const x=lim?used/lim:used?1:0;
 return `<div class="bar" role="progressbar" aria-label="${esc(label)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(Math.min(100,x*100))}"><i class="${x>=1?"over":x>=.8?"near":""}" style="width:${Math.max(2,Math.min(100,x*100))}%"></i></div>`;}
function rlText(rl){if(!rl)return"";const g=(...ks)=>ks.map(k=>rl[k]).find(v=>v!=null);  // OpenAI-style «remaining-tokens», Anthropic «tokens-remaining»
 const t=[[g("remaining-requests","requests-remaining"),"запитів"],[g("remaining-tokens","tokens-remaining","input-tokens-remaining"),"токенів"]].filter(x=>x[0]!=null).map(([v,w])=>`${esc(v)} ${w}`).join(", ");
 return t?"лишалося "+t:"";}
function provCard(){const box=$("provcard");if(!box)return;if(!PROV){box.innerHTML=`<span class="muted">Не вдалося прочитати налаштування провайдерів.</span>`;return;}
 const on=PROV.providers.filter(p=>p.key_from==="own"||p.budget_usd!=null||p.budget_tokens!=null||p.month.usd||p.month.tokens||p.balance||p.kind==="cloud"&&p.key);
 const row=p=>{const m=p.month,lim=[];
  if(p.budget_usd!=null)lim.push(`<div class="small">${usd(m.usd||0)} з ${usd(p.budget_usd)}</div>${limBar(m.usd||0,p.budget_usd,"Гроші цього місяця: "+p.title)}`);
  if(p.budget_tokens!=null)lim.push(`<div class="small" style="margin-top:4px">${ntok(m.tokens||0)} з ${ntok(p.budget_tokens)} токенів</div>${limBar(m.tokens||0,p.budget_tokens,"Токени цього місяця: "+p.title)}`);
  const b=p.balance,bal=b?(b.error?`<span class="warn small">${esc(b.error)}</span>`:`${b.left!=null?usd(+b.left):"—"}${b.limit!=null?`<div class="small muted">ліміт ключа ${usd(+b.limit)}</div>`:""}<div class="small muted">перевірено ${ago(Date.now()/1000-b.t)} тому</div>`)
   :`<span class="muted small">${p.kind==="local"?"безкоштовно":p.billing?esc(p.billing):"—"}</span>`;
  return `<tr><td><b>${esc(p.title)}</b><div class="small muted">${esc(p.model||"модель не обрано")}${p.running.length?` · перекладає «${p.running.map(esc).join("», «")}»`:""}</div>${p.why?`<div class="small warn">${esc(p.why)}</div>`:""}</td>
   <td class="num">${usd(m.usd||0)}${m.unpriced?` <span class="warn" title="Ціна моделі невідома, тож частину грошей не пораховано: впишіть ціну в налаштуваннях Studio">?</span>`:""}<div class="small muted">${ntok(m.tokens||0)} токенів · ${fmt(m.lines||0)} рядків</div></td>
   <td style="min-width:150px">${lim.join("")||`<span class="muted small">не задано</span>`}</td><td>${bal}</td><td class="small">${rlText(p.rl)||`<span class="muted">—</span>`}</td>
   <td><button class="ghost mini" onclick="provOpen(this,'${p.name}')" aria-label="Налаштувати ${esc(p.title)}">Налаштувати</button></td></tr>`;};
 const cl=PROV.claude;
 box.innerHTML=(on.length?`<div style="overflow-x:auto"><table><tr><th>Провайдер</th><th class="num">Цього місяця</th><th>Ліміт на місяць</th><th>Баланс у провайдера</th><th>Квоти</th><th><span class="vh">Дії</span></th></tr>${on.map(row).join("")}</table></div>`
   :`<div class="small muted">Окрім агента, перекладати можуть інші моделі: локальна (Ollama, LM Studio) або хмарна з вашим ключем API — Anthropic, OpenAI, Gemini, OpenRouter, Groq, DeepSeek, Mistral чи будь-який сумісний сервер. Тут буде видно, скільки кожен витратив і скільки лишилося до ліміту.</div>`)
  +(cl&&cl.usd?`<div class="small muted" style="margin-top:8px">ШІ для окремих рядків і «Перевірки» цього місяця: ${usd(cl.usd)} API-еквівалента (${ntok(cl.tokens)} токенів) — через акаунт Claude, на підписці окремо не списується.</div>`:"")
  +`<div class="small muted" style="margin-top:6px">Лічильники — за ${esc(PROV.month)}, по всіх іграх. Коли витрати дійдуть до ліміту, переклад зупиниться сам, а готове збережеться.</div>`;}
