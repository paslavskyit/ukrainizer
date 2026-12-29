const TOKEN="__TOKEN__";
const SVG=d=>`<svg class="ic" aria-hidden="true" viewBox="0 0 24 24">${d}</svg>`;
const I={heart:SVG('<path d="M12 20s-7.5-4.6-9.3-9.2C1.5 7.5 3.6 4.5 6.8 4.5c2.200 0 4 1.200 5.200 3.100 1.200-1.900 3-3.100 5.200-3.100 3.200 0 5.300 3 4.100 6.300C19.500 15.400 12 20 12 20z"/>'),focus:SVG('<path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15"/><circle cx="12" cy="12" r="2.2"/>'),gpu:SVG('<rect x="3" y="6" width="18" height="11" rx="2"/><circle cx="9" cy="11.5" r="2.6"/><path d="M15 9.5h3M15 13.5h3M6 17v3M10 17v3"/>'),spark:SVG('<path d="M12 3v18M3 12h18M5.6 5.6l12.8 12.8M18.4 5.6L5.6 18.4"/>'),plus:SVG('<path d="M12 5v14M5 12h14"/>'),folder:SVG('<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>'),term:SVG('<path d="M5 8l4 4-4 4M11 17h8"/>'),refresh:SVG('<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4v5h-5"/>'),gear:SVG('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),eye:SVG('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),calc:SVG('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01"/>'),search:SVG('<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>'),
 copy:SVG('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>'),up:SVG('<path d="M6 15l6-6 6 6"/>'),down:SVG('<path d="M6 9l6 6 6-6"/>'),
 pause:SVG('<path d="M8.5 5v14M15.5 5v14"/>'),clock:SVG('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),x:SVG('<path d="M6 6l12 12M18 6L6 18"/>'),ring:SVG('<circle cx="12" cy="12" r="8"/>'),
 play:SVG('<path d="M7 5v14l11-7z"/>'),stop:SVG('<rect x="6" y="6" width="12" height="12" rx="2"/>'),ext:SVG('<path d="M14 4h6v6M20 4l-9 9M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>'),trash:SVG('<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13M10 11v6M14 11v6"/>'),check:SVG('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),warn:SVG('<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17h.01"/>'),info:SVG('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
 file:SVG('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>'),book:SVG('<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3"/>'),edit:SVG('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>')};
const ST=k=>I[k].replace('class="ic"','class="ic st"');  // a state mark inside text
const css=v=>getComputedStyle(document.documentElement).getPropertyValue("--"+v).trim();
const APP="ЇҐЄ Studio";
let PF=__PREFS__;  // Studio's settings (studio.py PREFS)
const ACRYLIC=!!(window.chrome&&chrome.webview),SHELLV=+(/StudioShell\/(\d+)/.exec(navigator.userAgent)||[])[1]||0;  // inside studio/shell; what that window understands
const reducedGlass=matchMedia("(prefers-reduced-transparency:reduce)");
function applyTint(){
 const root=document.documentElement;
 root.classList.toggle("solid-glass",reducedGlass.matches);
 const active=root.classList.contains("acrylic")&&!reducedGlass.matches;
 document.querySelector("aside").style.backgroundColor=active?"rgba(8,9,12,"+((PF.glass_tint??68)/100)+")":"";
}
reducedGlass.addEventListener("change",applyTint);
const GLASS=()=>ACRYLIC&&PF.glass;document.documentElement.classList.toggle("acrylic",GLASS());applyTint();document.documentElement.classList.toggle("still",!PF.motion);document.documentElement.classList.toggle("noside",!PF.side);
/* Edge --app window (no StudioShell): an Edge that already runs in the background ignores --window-size, so the page gives
   its own window the default size (WINDOW in studio.py) once per window; reloads and later resizing by hand are left alone */
if(!ACRYLIC&&!sessionStorage.sized){sessionStorage.sized=1;const W=[__WINDOW__],w=Math.min(W[0],Math.round(screen.availWidth*.95)),h=Math.min(W[1],Math.round(screen.availHeight*.95));
 if(Math.abs(outerWidth-w)>8||Math.abs(outerHeight-h)>8)try{resizeTo(w,h);moveTo(screen.availLeft+Math.round((screen.availWidth-w)/2),screen.availTop+Math.round((screen.availHeight-h)/3));}catch(e){}}
let PROJECTS=[],CUR=null,DET=null,TAB="overview",PREV="overview",GAMES=[],SEL=null,ACT={},LAST_SIG="";  // PREV: the tab Ctrl+` returns to from Claude
const $=id=>document.getElementById(id),fmt=n=>(+n||0).toLocaleString("uk-UA"),pct=x=>Math.round((x||0)*100)+"%";
const shortEng=e=>String(e||"").split(" (")[0];
const esc=s=>String(s??"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
const img=p=>p?`/img?p=${encodeURIComponent(p)}&t=${TOKEN}`:"";
let WROTE=0;  // changes made by this page, see refreshDetails
