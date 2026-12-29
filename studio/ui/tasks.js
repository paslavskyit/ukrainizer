/* «Частини»: every part of every stage. A finished part shows how much of it the checks corrected — a map of the weak places;
   one that is not done is somebody's or free (skill/scripts/tasks.py, claims/<part>.json). A finished stage is folded to one line */
const TKS={done:"готово",taken:"у роботі",partial:"почато й покинуто — вільна",free:"вільна",model:"перекладає модель (вкладка «ШІ»)"};
let TKO={},TKP=null,TKSORT="game";  // stages unfolded or folded by hand; the part whose details are open; the order of finished parts
const tkFind=id=>(DET.tasks||[]).flatMap(s=>s.parts).find(p=>p.id===id);
const tkNum=p=>p.id.replace(/^\D+0*(?=\d)/,""),tkShare=p=>p.lines?p.fixed/p.lines:0,tkCheck=p=>!!{review:1,proof:1,gender:1}[p.stage];
const tkRead=()=>(DET.tasks||[]).some(s=>s.parts.some(p=>tkCheck(p)&&p.state==="done"));  // the checks have begun: a translation part has something to show
const tkFixed=p=>p.state==="done"&&(tkCheck(p)||tkRead())?`виправлено${tkCheck(p)?"":" на перевірках"} ${revText(p.fixed)} (${Math.round(100*tkShare(p))} %)`:"";
const tkTitle=p=>`${revText(p.lines)} · ${fmt(p.words)} ${plural(p.words,"слово","слова","слів")} · `+(p.state==="taken"?(p.mine?"у роботі у вас":`у роботі: ${p.by}`):TKS[p.state])+(p.stale?` (брав(-ла) ${p.by})`:"")+(tkFixed(p)?` · ${tkFixed(p)}`:"");
const tkTeam=()=>!!DET.share||(DET.tasks||[]).some(s=>s.parts.some(p=>p.state==="taken"&&!p.mine));  // someone else works on this game
function tkCell(p,js,open){const sh=tkShare(p),done=p.state==="done",q=done&&tkFixed(p)?sh<.03?0:sh<.08?1:sh<.15?2:3:0;
 const n=done?tkCheck(p)?fmt(p.fixed):tkRead()?Math.round(100*sh)+" %":"✓":tkCheck(p)?"—":Math.round(p.lines?100*p.done_lines/p.lines:0)+" %";
 return `<button class="tk ${p.state} q${q}${p.mine&&!done?" mine":""}" ${open==null?"":`aria-expanded="${open}"`} onclick="${js}('${p.id}')" title="${esc(tkTitle(p))}" aria-label="${esc(`Частина ${tkNum(p)}: ${tkTitle(p)}`)}"><b>${tkNum(p)}</b><span>${n}</span></button>`;}
function tasksCard(){const b=DET.tasks;if(!b||!b.some(s=>s.parts.length))return"";const team=tkTeam();let cells=false,rated=false;
 const w1=b.find(s=>!s.parts.length&&s.wait);  // only the nearest stage that waits: the ones after it wait for it anyway
 const rows=b.filter(s=>s.parts.length||s===w1).map(s=>{const n=k=>s.parts.filter(p=>p.state===k).length,free=n("free")+n("partial"),mine=s.parts.filter(p=>p.mine&&p.state!=="done").length,all=s.parts.length;
  if(!all)return `<div class="tkrow"><div class="tkh"><b>${s.title}</b><span class="muted small">чекає, поки закінчиться «${esc(s.wait)}»</span></div></div>`;
  const ready=n("done")===all,open=TKO[s.key]??!ready,forMe=DET.role!=="translator"||s.key==="translate",fx=s.parts.reduce((a,p)=>a+p.fixed,0),shown=open&&s.parts.find(p=>p.id===TKP);
  if(open){cells=true;rated=rated||s.parts.some(p=>tkFixed(p));}
  const go=s.key!=="local"&&forMe&&(free||mine)?`<button class="ghost mini" onclick="tkDo({next:'${s.key}',ai:true},this)">${I.term}${!free?"Продовжити мої з ШІ":team?"Взяти вільні й зробити з ШІ":"Зробити решту з ШІ"}</button>`:"";
  const sum=ready?`${all} ${plural(all,"частина","частини","частин")}${s.parts.some(p=>tkFixed(p))?` · виправлено${{translate:1,local:1}[s.key]?" на перевірках":""} ${revText(fx)}`:""}`:`готово ${n("done")} з ${all}${n("taken")?` · у роботі ${n("taken")}${mine&&team?`, з них ваших ${mine}`:""}`:""}${free?` · ${team?"вільних":"лишилося"} ${free}`:""}`;
  const ps=TKSORT==="fix"?[...s.parts].sort((x,y)=>tkShare(y)-tkShare(x)):s.parts;
  return `<div class="tkrow"><div class="tkh"><b>${s.title}</b><span class="muted small">${sum}</span><span style="margin-left:auto"></span>${go}<button class="ghost mini" aria-expanded="${open}" aria-label="${open?"Згорнути":"Показати"}: ${esc(s.title)}" onclick="tkFold('${s.key}',${!open})">${open?"Згорнути":"Показати"}</button></div>
   ${open?`<div class="tkparts">${ps.map(p=>tkCell(p,"tkOpen",p.id===TKP)).join("")}</div>${shown?tkMore(shown,team):""}`:""}</div>`;}).join("");
 const lg=(rated?[["done q0","до 3 % рядків виправлено"],["done q1","3–8 %"],["done q2","8–15 %"],["done q3","понад 15 %"]]:[]).concat(team?[["taken mine","ваша"],["taken","у роботі в іншого"],["free","вільна"],["partial","почата й покинута"]]:[]);
 return `<div class="card" id="tkcard" style="margin-bottom:14px"><div class="rowflex" style="margin-bottom:8px"><h2 style="margin:0;margin-right:auto">Частини</h2>${rated?`<div class="seg" role="group" aria-label="Порядок частин">${[["game","Як у грі"],["fix","Спершу найбільше правок"]].map(([k,t])=>`<button class="${TKSORT===k?"on":""}" aria-pressed="${TKSORT===k}" onclick="TKSORT='${k}';renderStrings()">${t}</button>`).join("")}</div>`:""}</div>
  ${team?`<div class="small muted" style="margin:6px 0 10px">Візьміть частини собі — ваш ШІ робитиме лише їх, а решту можуть узяти інші люди, що перекладають цю гру. Ви тут — ${esc(DET.me||"")}.</div>`:""}${rows}
  ${cells&&lg.length?`<div class="tklegend small muted">${lg.map(([c,t])=>`<span><i class="tk ${c}"></i>${t}</span>`).join("")}</div>`:""}</div>`;}
function tkMore(p,team){const s=(DET.tasks||[]).find(x=>x.key===p.stage),q=`'${p.id}'`,done=p.state==="done",b=(t,js,cls="")=>`<button class="${cls}" onclick="${js}">${t}</button>`,ed=DET.overview&&DET.overview.editable;let f="",note="";
 if(ed||DET.overview&&DET.overview.draft)f+=b(I.edit+"Відкрити в редакторі",`edPart(${q},'all')`);
 if(done){if(p.fixed)f+=b(`${I.eye}Показати виправлені: ${fmt(p.fixed)}`,`edPart(${q},'reviewed')`);if(ed)f+=b(I.search+"Перечитати з ШІ…",`tkReread(${q})`,"ghost");}
 else if(p.state==="model")note="Її перекладає модель: запуск і хід — у вкладці «ШІ».";
 else if(DET.role==="translator"&&tkCheck(p))note="Редактуру, коректуру й рід роблять редактори. Ви в цій грі перекладач.";
 else if(p.mine){if(team)note=`Частина ваша: інші її не візьмуть, поки вона змінюється. Без змін ${TK_STALE} годин вона знову стане вільною.`;f+=b(I.term+"Зробити з ШІ",`tkDo({parts:[${q}],ai:true},this)`,"primary")+(team?b("Віддати назад",`tkDo({parts:[${q}],drop:true},this)`,"ghost"):"");}
 else if(p.state==="taken"){note=`Забирайте її, лише якщо домовилися з ${p.by}: інакше ви зробите ту саму роботу двічі.`;f+=b("Забрати собі",`tkDo({parts:[${q}],force:true},this)`,"danger");}
 else f+=b(I.term+(team?"Взяти й зробити з ШІ":"Зробити з ШІ"),`tkDo({parts:[${q}],ai:true},this)`,"primary")+(team?b("Взяти собі",`tkDo({parts:[${q}]},this)`):"");
 const at=[done?`готово ${new Date(p.at*1000).toLocaleDateString("uk-UA",{day:"numeric",month:"long",year:"numeric"})}`:"",done&&team&&p.by?`зробив(-ла) ${p.by}`:"",!done&&p.done_lines&&!tkCheck(p)?`уже перекладено ${fmt(p.done_lines)} з ${fmt(p.lines)}`:""].filter(Boolean).join(" · ");
 return `<div class="tkd" id="tkd" role="group" aria-label="Частина ${tkNum(p)}"><b>${esc(s.title)}, частина ${tkNum(p)}</b><p>${esc(tkTitle(p))}</p>${at?`<p class="small muted">${esc(at)}</p>`:""}${note?`<p class="small ${p.state==="taken"&&!p.mine?"warn":"muted"}">${esc(note)}</p>`:""}${f?`<div class="rowflex">${f}</div>`:""}</div>`;}
function tkOpen(id){TKP=TKP===id?null:id;renderStrings();}
function tkFold(k,on){TKO[k]=on;renderStrings();}
function tkShow(k,id){if(TAB!=="strings"&&tabHeld())return;TKO[k]=true;if(id)TKP=id;if(TAB==="strings")renderStrings();else setTab("strings");const e=$(id?"tkd":"tkcard");if(e)e.scrollIntoView({block:"center"});}
const tkGo=id=>{const p=tkFind(id);if(p)tkShow(p.stage,id);};  // from the talk with the AI
function tkReread(id){RVP={id:CUR,part:id};RVS="part";RVN="0";CK=null;setTab("check");}  // «Перевірка» shows the price first
const TK_STALE=12;
async function tkDo(body,btn){const id=CUR;if(btn)btn.disabled=true;
 try{const r=await api("/api/tasks",{id,...body});if(CUR===id)DET.tasks=r.tasks;if(TAB==="strings")renderStrings();
  const bad=Object.entries(r.bad||{});if(bad.length)toast("Не взято: "+bad.map(([k,v])=>`${k} — ${v}`).join("; "));
  else if(!r.prompt)toast(body.drop?"Частину віддано":`Ваші частини: ${r.got.join(", ")}`);
  if(r.prompt)claudeTask(r.prompt,id);}
 catch(e){toast(e.message);}finally{if(btn&&btn.isConnected)btn.disabled=false;}}
