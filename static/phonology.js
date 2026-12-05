// LangLab automatic IPA replacement v3
(() => {
  function initIntegratedIPA() {
  'use strict';
  const q = id => document.getElementById(id);
  const root=q('llIpaConverter'); if(!root) return;
  const lang=q('llIpaLanguage'), text=q('llIpaText'), status=q('llIpaStatus'), result=q('llIpaResult'), run=q('llIpaRun'), save=q('llIpaSave');
  let current=null, revision=0;
  async function api(path, body) {
    const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const p=await r.json(); if(r.status===404) throw Error('IPA operation unavailable. Restart the updated LangLab server.'); if(!r.ok) throw Error(p.error||`HTTP ${r.status}`); return p;
  }
  function clear(){revision++;current=null;result.hidden=true;save.disabled=true;}
  async function load(){
    run.disabled=true; lang.disabled=true; status.textContent='Loading installed pronunciation languages…';
    try {
      const p=await api('/api/phonology',{operation:'ipa_languages'});
      if(!Array.isArray(p.languages))throw Error('IPA operation unavailable. Restart the updated LangLab server.');
      lang.replaceChildren(...p.languages.map(v=>new Option(`${v.name} (${v.code})`,v.code)));
      const active=q('language')?.value;
      if(p.languages.some(v=>v.code===active)) lang.value=active;
      else if(p.languages.some(v=>v.code==='en-gb'))lang.value='en-gb';
      else if(p.languages.some(v=>v.code==='en'))lang.value='en';
      status.textContent=`${p.languages.length} installed language/accent codes · ${p.version}${p.legacy?' · legacy engine; install eSpeak NG for wider coverage':''}`;
      lang.disabled=false;run.disabled=false;
    } catch(e){status.textContent=e.message;}
  }
  text.addEventListener('input',clear);lang.addEventListener('change',clear);
  q('llIpaForm').addEventListener('submit',async e=>{
    e.preventDefault();clear();const id=revision;run.disabled=true;status.textContent='Transcribing…';
    try {
      const p=await api('/api/phonology',{operation:'ipa_transcribe',text:text.value,language:lang.value});
      if(id!==revision)return;
      if(typeof p.ipa!=='string')throw Error('IPA operation unavailable. Restart the updated LangLab server.');
      current=p;q('llIpaWord').textContent=p.text;q('llIpaOutput').textContent=p.ipa;q('llIpaMeta').textContent=`${p.language} · ${p.version}`;
      q('llIpaWarnings').textContent=p.warnings.join(' ');result.hidden=false;save.disabled=false;status.textContent='Transcription complete.';
    }catch(e){if(id===revision)status.textContent=e.message;}
    finally{run.disabled=false;}
  });
  save.addEventListener('click',()=>{if(!current)return;const u=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='langlab-ipa.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
  q('llIpaReload').addEventListener('click',()=>{clear();load();});
  load();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',initIntegratedIPA,{once:true}); else initIntegratedIPA();
})();
