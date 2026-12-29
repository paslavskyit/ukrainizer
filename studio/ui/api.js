async function api(path,body){const r=await fetch(path+(path.includes("?")?"&":"?")+"t="+TOKEN,body?{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},body:JSON.stringify(body)}:{headers:{"X-Token":TOKEN}});
 const j=await r.json();if(body)WROTE++;if(!r.ok)throw new Error(j.error||r.status);if(j&&j.agent&&j.agent.auth)AG=j.agent;return j;}
// what the page cannot start without: a refused connection is tried again (reading only)
async function apiSure(path){for(let n=0;;n++)try{return await api(path);}catch(e){if(!(e instanceof TypeError)||n>3)throw e;await new Promise(r=>setTimeout(r,250*2**n));}}
