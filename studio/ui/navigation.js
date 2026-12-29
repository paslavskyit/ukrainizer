const gameThumb=(p,title)=>p?fadeImg(p,"thumb"):`<div class="thumb ltr" aria-hidden="true">${esc(title.trim().slice(0,2).toUpperCase())}</div>`;  // no picture: the first letters of the name
function toast(t){const e=$("toast");e.textContent=t;e.classList.add("on");clearTimeout(e._t);e._t=setTimeout(()=>e.classList.remove("on"),Math.max(2200,t.length*60));}
function copy(t){navigator.clipboard.writeText(t).then(()=>toast("Скопійовано"));}
/* Dialogs: the page behind is inert (no Tab, no clicks), focus goes in and comes back to where it was. */
let BACK=null;
function openM(id,el){const m=$(id),w=document.querySelector(".wrap");if(!w.inert)BACK=document.activeElement;document.querySelectorAll(".modal.on").forEach(x=>x.inert=x!==m);
 m.classList.add("on");w.inert=true;(el||m.querySelector("input,button")).focus();}
function closeM(id){const m=$(id);if(!m.classList.contains("on"))return;m.classList.remove("on");m.inert=false;
 const under=[...document.querySelectorAll(".modal.on")].pop();if(under){under.inert=false;return;}
 document.querySelector(".wrap").inert=false;if(BACK&&BACK.isConnected)BACK.focus({preventScroll:true});BACK=null;}
function bar(x){return `<div class="bar" role="progressbar" aria-label="Перекладено" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(Math.min(100,x*100))}"><i class="${x>=.999?"full":""}" style="width:${Math.min(100,x*100)}%"></i></div>`;}
function ago(s){if(s==null)return"давно";s=Math.max(0,Math.round(s));return s<60?s+" с":s<3600?Math.round(s/60)+" хв":s<86400?Math.round(s/3600)+" год":Math.round(s/86400)+" дн";}
const fadeImg=(p,cls,alt="")=>p?`<img class="${cls} fade" alt="${esc(alt)}" decoding="async" src="${img(p)}" onload="this.classList.add('in')">`:`<div class="${cls}"></div>`;
async function busy(btn,fn){if(!btn)return fn();const h=btn.innerHTML;btn.disabled=true;btn.innerHTML=`<span class="spin"></span>${esc(btn.textContent.trim())}`;
 try{return await fn();}finally{btn.disabled=false;btn.innerHTML=h;}}
function pillHTML(p){const a=ACT[p.id];
 if(a&&a.claude&&a.claude.state==="waiting")return `<span class="pill new">ШІ чекає на вас</span>`;
 if(a&&a.live)return `<span class="pill work"><span class="pulse"></span>${esc(a.label||"У роботі")}${a.total?` ${a.done}/${a.total}`:""}</span>`;
 if(a&&a.stage&&a.total&&a.done<a.total)return `<span class="pill new">Пауза · ${esc(a.label)} ${a.done}/${a.total}</span>`;
 return `<span class="pill ${p.status.startsWith("Реліз")?"rel":p.status==="Новий"?"new":""}">${esc(p.status)}</span>`;}
/* the stages: each is a button that opens a panel right below — what is there, one main action, the page about it. A click on a stage never starts the AI: that costs, so it is a button of its own */
let STP=null;  // the open stage
const SESS_OF={recon:"analysis",test_mod:"analysis",glossary:"translate",translate:"translate",edit:"review",proof:"review",gender:"review",release:"release"},TK_OF={edit:"review",proof:"proof",gender:"gender"};
function stpNext(pl){const i=pl.findIndex(s=>s.state!=="done");return i>=0&&!pl.slice(i).some(s=>s.state==="done")?pl[i].key:null;}  // a stage skipped long ago (a later one is done) is not what comes next
function stepsHTML(pl){const nx=stpNext(pl);return `<div class="stagehead"><strong>Етапи проєкту</strong><button class="ghost iconly" aria-label="Закрити етапи" onclick="stageHide(true)">${I.x}</button></div>
 ${workHTML(DET.activity,true)}<ol class="steps" aria-label="Етапи проєкту. Стрілки — перехід між ними" onkeydown="stpKey(event)">${pl.map((s,i)=>{const go=s.key===nx&&s.state==="todo";
  const done=s.state==="done",active=s.state==="active",paused=s.state==="partial";
  const ratio=done?1:Math.min(1,Math.max(0,s.total?s.done/s.total:s.pct||0));
  const progress=s.total?`${s.done} / ${s.total}`:ratio&&!done?pct(ratio):"";
  const state=done?"Готово":paused?"Пауза":active?"У роботі":go?"Далі":"";
  const label=[s.name,state,progress].filter(Boolean).join(", ");
  return `<li class="step ${s.state}${go?" next":""}" ${active?'aria-current="step"':""}>
    <button class="stepb" data-k="${s.key}" aria-label="${esc(label)}" title="${esc(label)}" aria-expanded="${STP===s.key}" aria-controls="stp" onclick="stpOpen('${s.key}')">
      <span class="stepname">${esc(s.name)}</span>
      <span class="stepmeta">${done?I.check:paused?I.pause:go?I.play:""}${esc(progress||state||"Очікує")}</span>
      <span class="steptrack" aria-hidden="true"><i style="width:${ratio*100}%"></i></span>
    </button></li>`;}).join("")}</ol>${stpHTML(pl)}`;}
function stageBar(pl,a={}){
 const waiting=a.claude?.state==="waiting";
 const paused=!a.live&&!waiting&&a.stage&&a.total&&a.done<a.total;
 const current=pl.find(x=>x.state==="active")||pl.find(x=>x.state==="partial")||pl.find(x=>x.key===stpNext(pl))||pl.find(x=>x.state!=="done")||pl.at(-1);
 const name=(a.live||paused||waiting)&&a.label||current?.name||"Етапи";
 const data=(a.live||paused||waiting)&&a.total?a:current;
 const count=data?.total?`${data.done}/${data.total}`:"";
 const ratio=data?.total?data.done/data.total:data?.pct;
 const percent=Number.isFinite(ratio)?Math.round(100*Math.max(0,Math.min(1,ratio))):null;
 const state=waiting?"waiting":paused?"paused":a.live?"working":current?.state==="done"?"done":current?.state==="partial"?"partial":"next";
 const status={waiting:"Очікує дії",paused:"Пауза",working:"У роботі",done:"Готово",partial:"Розпочато",next:"Далі"}[state];
 const title=esc([status,name,count,percent===null?"":percent+"%"].filter(Boolean).join(" · "));
 return `<button class="stagepick ghost ${state}" id="stagepick" aria-label="${title} — усі етапи" aria-controls="stepsbox" aria-expanded="false" onclick="stageToggle()">
   ${paused?I.pause:waiting?ST("clock"):a.live?'<span class="spin"></span>':state==="done"?I.check:""}<span class="stageStatus">${status}</span>
   <span class="stageName">${esc(name)}</span><b>${esc(count)}</b>${percent===null?"":`<span class="stagePercent">${percent}%</span><i aria-hidden="true" style="width:${percent}%"></i>`}${I.down}</button>
   ${paused&&!(TAB==="claude"&&DET.stage?.step)?`<button class="primary resumeStage" title="Продовжити етап" aria-label="Продовжити етап" onclick="stgGo(this)">${I.play}<span>Продовжити</span></button>`:""}`;
}
function stpDraw(){
 const box=$("stepsbox");if(!box)return;
 keep($("stagebar"),stageBar(DET.pipeline,DET.activity||{}));
 const trigger=$("stagepick"),age=DET.activity?.age;
 trigger.title=trigger.getAttribute("aria-label")+(Number.isFinite(age)?"\nОстання активність "+ago(age)+" тому":"");
 trigger.setAttribute("aria-expanded",String(!box.hidden));
 if(!box.hidden)keep(box,stepsHTML(DET.pipeline));
}
function stagePlacement(){
 const box=$("stepsbox");if(!box||box.hidden)return;
 const top=box.parentElement.getBoundingClientRect().bottom;
 box.style.maxHeight=Math.max(100,innerHeight-top-14)+"px";
}
function stageHide(focus=false){
 const box=$("stepsbox");if(!box||box.hidden)return;
 box.hidden=true;STP=null;box.replaceChildren();box._h=null;
 $("stagepick").setAttribute("aria-expanded","false");
 if(focus)$("stagepick").focus({preventScroll:true});
}
function stageToggle(){
 const box=$("stepsbox");if(!box.hidden)return stageHide(true);
 box.hidden=false;stpDraw();stagePlacement();
 (box.querySelector(".active button,.partial button,.next button")||box.querySelector("button.stepb"))?.focus({preventScroll:true});
}
addEventListener("resize",stagePlacement);
document.addEventListener("click",e=>{
 if(e.target.closest("#stp button"))stageHide();
});
document.addEventListener("pointerdown",e=>{if(!e.target.closest("#stepsbox,#stagepick"))stageHide()});
document.addEventListener("focusin",e=>{if(!e.target.closest("#stepsbox,#stagepick"))stageHide()});
document.addEventListener("keydown",e=>{
 if(e.key==="Escape"&&$("stepsbox")?.hidden===false){
  e.stopPropagation();e.preventDefault();stageHide(true);
 }
},true);
function stpOpen(k){STP=STP===k?null:k;stpDraw();$("stp")?.scrollIntoView({block:"nearest"});if(STP&&DET.source_words)trPrices();}
function stpKey(e){const bs=[...document.querySelectorAll(".stepb")],i=bs.indexOf(document.activeElement),d=["ArrowRight","ArrowDown"].includes(e.key)?1:["ArrowLeft","ArrowUp"].includes(e.key)?-1:0;if(d&&bs[i+d]){e.preventDefault();bs[i+d].focus();}}
/* what the session of this stage costs: the same forecast as in «Витрати», only its stages that are not done yet */
function stpCost(k,pl){const v=TRP&&TRP.k===trKey()&&TRP.v,x=v&&v[DET.local.mode];if(!x||!x.stages)return"";const sum=pl.filter(s=>SESS_OF[s.key]===SESS_OF[k]&&s.state!=="done").reduce((a,s)=>a+(x.stages[s.key]||0),0);
 return sum?`<span class="small muted" title="Прогноз, як у «Витратах»: ${esc(agentCost())}">≈ $${Math.round(sum)||"1"}</span>`:"";}
function stpStart(k,pl){const d=DET,id=SESS_OF[k],b=(js,t)=>`<button class="primary" onclick="${js}">${I.term}${t}</button>`;
 if(!stgIdle())return `<span class="small muted">ШІ зараз працює</span><button onclick="setTab('claude')">${I.term}До ШІ</button>`;
 if(d.received)return b("claudeTask(DET.received)","Спершу перевірити отриманий проєкт");
 if(d.role==="translator"&&k!=="translate")return `<span class="small muted">Цей етап роблять редактори або координатор</span>`;
 return stpCost(k,pl)+(d.next&&d.next.stage===id?b("clNext(this)",`Почати сесію «${esc(d.next.name)}»`):d.stage&&d.stage.step&&d.stage.stage===id?b("stgGo(this)","Продовжити етап"):b(`claudeTask(DET.starts.${id}.prompt)`,`Почати сесію «${esc(d.starts[id].name)}»`));}
function stpHTML(pl){const i=pl.findIndex(s=>s.key===STP),s=pl[i];if(!s||!DET)return"";const d=DET,st=d.stats,k=s.key,m=d.mod||{},ov=d.overview&&!d.overview.error?d.overview:{},todo=(ov.counts||{}).todo||0;
 const done=s.state==="done",before=s.state==="todo"&&pl.slice(0,i).find(x=>x.state!=="done"),later=pl.slice(i+1).some(x=>x.state==="done"),b=(js,t,cls="")=>`<button class="${cls}" onclick="${js}">${t}</button>`;
 let t="",go="",page="";const fixed=TK_OF[k]&&st.stages[k],asks=askedTerms(d).length;
 if(k==="recon"){t=d.source_words?`Тексти гри знайдено: ${fmt(d.source_words)} ${plural(d.source_words,"слово","слова","слів")}.`:"Готово.";page=["overview","Огляд"];}
 else if(k==="test_mod"){t="Гра показує український текст із нашого мода.";page=["overview","Огляд"];if(m.can&&m.test)go=b("modGo('test',this)",I.eye+"Зібрати тестовий мод");}
 else if(k==="glossary"){t=`Термінів: ${fmt(ov.terms||0)}, персонажів: ${fmt(ov.chars||0)}.`;page=["gloss","Глосарій"];if(asks)go=b("glOpen('glossary')",`${I.book}ШІ питає про терміни: ${asks}`,"primary");}
 else if(k==="translate"){t=`Перекладено ${fmt(st.tr_lines)} з ${fmt(st.lines)} рядків.`;page=["strings","Прогрес"];if(todo&&ov.editable)go=b("edGoFilter('todo')",I.edit+"Показати неперекладені");}
 else if(k==="release"){const pk=d.release.packages[0];t=pk?`Останній реліз — v${esc(pk.version||"?")}.`:"Релізу ще немає.";page=["release","Реліз"];if(ov.editable)go=modBtn("");}
 else{t=fixed!=null?`Виправлено ${revText(fixed)}${st.lines?` (${Math.round(100*fixed/st.lines)} %)`:""}.`:"Готово.";page=["strings","Прогрес"];if(fixed)go=b(`edPart('${TK_OF[k]}','reviewed')`,I.eye+"Показати виправлені");}
 if(before){t=`Чекає, поки закінчиться «${esc(before.name)}».`;go="";}
 else if(!done){const n=s.total?` Готово частин: ${s.done} з ${s.total}.`:"";
  t=s.state==="active"?`Триває зараз.${n}`:s.state==="partial"?`Призупинено.${n}`:later?"Цього етапу не було, або його файлів немає в проєкті.":k==="release"&&ov.editable?t:"Можна починати.";
  const run=k==="translate"&&todo&&ov.editable&&stgIdle()&&!(d.next&&d.next.stage==="translate")?aiRunHTML(todo):"";
  go+=run||(k==="glossary"&&asks?"":stpStart(k,pl));}
 return `<div class="stp" id="stp" role="group" aria-label="${esc(s.name)}"><div class="t"><b>${esc(s.name)}.</b> ${t}</div>${page[0]===TAB&&!TK_OF[k]&&k!=="translate"?"":b(TK_OF[k]||k==="translate"?`tkShow('${TK_OF[k]||k}')`:`setTab('${page[0]}')`,`${page[1]} →`,"ghost")}${go}</div>`;}
const whenAt=t=>{const d=new Date(t*1000),h=d.toLocaleTimeString("uk-UA",{hour:"2-digit",minute:"2-digit"}),n=Math.round((new Date(d).setHours(0,0,0,0)-new Date().setHours(0,0,0,0))/864e5);return (n===0?"сьогодні":n===1?"завтра":d.toLocaleDateString("uk-UA",{day:"numeric",month:"long"}))+" о "+h;};
const fullHTML=a=>a&&a.full&&(a.chat||TAB==="claude")?`<div class="banner warn">${I.warn}<span>Ліміт підписки Claude вичерпано. Відновиться ${whenAt(a.full)}. Тоді напишіть ШІ «продовжуй»: сесія пам'ятає, де зупинилася.</span><button onclick="agOpen()" title="Працювати далі через ключ Anthropic API">Агент…</button></div>`:"";
const liveHTML=a=>fullHTML(a)+modHTML()+workHTML(a);
