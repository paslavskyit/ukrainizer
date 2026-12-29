function mdBlock(t){const out=[],L=t.split(/\r?\n/);let list=null,tag="ul",from=1,para=[];
 const flushP=()=>{if(para.length)out.push(`<p>${mdInline(para.join(" "))}</p>`);para=[];},flushL=()=>{if(list)out.push(`<${tag}${tag==="ol"&&from!==1?` start="${from}"`:""}>${list.map(x=>`<li${x.n?' class="n"':""}>${mdInline(x.t)}</li>`).join("")}</${tag}>`);list=null;};
 const cells=l=>l.trim().replace(/^\||\|$/g,"").split(/(?<!\\)\|/).map(x=>mdInline(x.trim().replace(/\\\|/g,"|")));
 for(let i=0;i<L.length;i++){const ln=L[i],f=/^\s*(```|~~~)/.exec(ln),m=/^(\s*)(?:[-*•]|(\d+)[.)]) (.*)$/.exec(ln);
  if(f){flushP();flushL();const b=[];while(++i<L.length&&!L[i].trim().startsWith(f[1]))b.push(L[i]);out.push(`<pre>${esc(b.join("\n"))}</pre>`);}
  else if(/^\s*\|/.test(ln)&&/^\s*\|?\s*:?-+[\s:|-]*$/.test(L[i+1]||"")){flushP();flushL();const h=cells(ln),r=[];i++;while(/^\s*\|/.test(L[i+1]||""))r.push(cells(L[++i]));
   out.push(`<div class="mdt" tabindex="0"><table><thead><tr>${h.map(x=>`<th>${x}</th>`).join("")}</tr></thead><tbody>${r.map(x=>`<tr>${x.map(y=>`<td>${y}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);}
  else if(m){flushP();const k=m[2]?"ol":"ul",n=list&&m[1].length>1;if(list&&tag!==k&&!n)flushL();if(!list){list=[];tag=k;from=+(m[2]||1);}list.push({t:n&&m[2]?m[2]+". "+m[3]:m[3],n});}
  else if(!ln.trim()){flushP();if(!/^\s*(?:[-*•]|\d+[.)]) /.test(L[i+1]||""))flushL();}
  else if(/^\s*(?:-{3,}|\*{3,})\s*$/.test(ln)){flushP();flushL();out.push("<hr>");}
  else if(list&&/^\s+\S/.test(ln))list[list.length-1].t+=" "+ln.trim();  // a list item that goes on in the next line
  else if(/^#{1,6} /.test(ln)){flushP();flushL();out.push(`<h4>${mdInline(ln.replace(/^#+ /,""))}</h4>`);}
  else if(/^> ?/.test(ln)){flushP();flushL();out.push(`<blockquote>${mdInline(ln.replace(/^> ?/,""))}</blockquote>`);}
  else{flushL();para.push(ln.trim());}}
 flushP();flushL();return out.join("");}
function mdChangelog(t,open=3){let n=0;
 return t.split(/^(?=## )/m).map(p=>{const m=p.match(/^## (\S+)(?:\s+[—–-]\s+([^\n]*))?\n?([\s\S]*)$/);if(!m)return"";  // the file's own title and note are for its editors
  const d=(m[2]||"").trim(),day=/^\d{4}-\d\d-\d\d$/.test(d)?new Date(d+"T12:00").toLocaleDateString("uk-UA",{day:"numeric",month:"long",year:"numeric"}):d;
  return `<details class="md-ver" ${n++<open?"open":""}><summary><b>v${esc(m[1])}</b>${day?`<span class="muted small">${esc(day)}</span>`:""}</summary><div class="md">${mdBlock(m[3])}</div></details>`;}).join("");}
function showMd(title,text,tail=""){$("t-title").textContent=title;T_RAW=text;$("t-body").innerHTML=mdChangelog(text)+tail;openM("m-text");}
function diffHL(a,b){/* highlight the changed middle part (expanded to whole words) of two versions of a line */
 if(a==null||b==null)return[a==null?null:esc(a),b==null?null:esc(b)];
 let i=0;while(i<a.length&&i<b.length&&a[i]===b[i])i++;
 let j=0;while(j<a.length-i&&j<b.length-i&&a[a.length-1-j]===b[b.length-1-j])j++;
 while(i>0&&!/\s/.test(a[i-1]))i--;while(j>0&&!/\s/.test(a[a.length-j]))j--;
 const w=(s,c)=>esc(s.slice(0,i))+(s.length-j>i?`<span class="${c}">${esc(s.slice(i,s.length-j))}</span>`:"")+esc(s.slice(s.length-j));
 return[w(a,"dold"),w(b,"dnew")];}
async function hfGo(btn,major){const id=CUR;try{const r=await busy(btn,()=>api("/api/hotfix",{id,major:!!major}));claudeTask(r.prompt,id);}catch(e){toast(e.message);}}
function edGoKey(k){ED.p="";ED.q=k;ED.f="all";ED.g="";ED.sel=k;TAB="editor";renderMain(true);}
async function viewText(f,label,btn){const r=await busy(btn,()=>api(`/api/text?id=${encodeURIComponent(CUR)}&file=${f}`));$("t-title").textContent=label;setText(r.text);openM("m-text");}
function big(p){$("img-box").innerHTML=`<img src="${img(p)}" alt="Обкладинка">`;openM("m-img");}
