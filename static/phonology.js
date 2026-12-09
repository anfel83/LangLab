// LangLab automatic IPA replacement v3
(() => {
  function initIntegratedIPA() {
  'use strict';
  const q = id => document.getElementById(id);
  const root=q('llIpaConverter'); if(!root) return;
  const lang=q('llIpaLanguage'), text=q('llIpaText'), status=q('llIpaStatus'), result=q('llIpaResult'), run=q('llIpaRun'), save=q('llIpaSave');
  let current=null, revision=0, voiceSummary='';
  function syncVoice(){
    clear();
    const active=(q('language')?.value||'').trim().toLowerCase().replaceAll('_','-');
    const choices=[...lang.options].filter(o=>o.value);
    const found=choices.find(o=>o.value===active);
    const variants=choices.filter(o=>o.value.startsWith(active+'-'));
    lang.value=found?found.value:variants.length===1?variants[0].value:'';
    run.disabled=!lang.value||lang.disabled;
    status.textContent=lang.value?voiceSummary+' · Selected '+lang.value:voiceSummary+' · No unique matching voice for '+(active||'unknown')+'. Choose a language or accent explicitly.';
  }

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
      lang.replaceChildren(new Option('Choose language or accent',''),...p.languages.map(v=>new Option(`${v.name} (${v.code})`,v.code)));
      voiceSummary=`${p.languages.length} installed language/accent codes · ${p.version}${p.legacy?' · legacy engine; install eSpeak NG for wider coverage':''}`;
      lang.disabled=false; syncVoice();
    } catch(e){status.textContent=e.message;}
  }
  text.addEventListener('input',clear);lang.addEventListener('change',()=>{clear();run.disabled=!lang.value;status.textContent=lang.value?voiceSummary:'Choose a language or accent.';});
  q('language')?.addEventListener('input',()=>{if(text.value.trim()){clear();lang.value='';run.disabled=true;status.textContent='Active corpus language changed. Choose the language of your IPA text explicitly.';}else syncVoice();});
  q('llIpaForm').addEventListener('submit',async e=>{
    e.preventDefault();if(!lang.value){status.textContent="Choose a language or accent first.";return;}clear();const id=revision;run.disabled=true;status.textContent='Transcribing…';
    try {
      const p=await api('/api/phonology',{operation:'ipa_transcribe',text:text.value,language:lang.value});
      if(id!==revision)return;
      if(typeof p.ipa!=='string')throw Error('IPA operation unavailable. Restart the updated LangLab server.');
      current=p;q('llIpaWord').textContent=p.text;q('llIpaOutput').textContent=p.ipa;q('llIpaMeta').textContent=`${p.language} · ${p.version}`;
      q('llIpaWarnings').textContent=p.warnings.join(' ');result.hidden=false;save.disabled=false;status.textContent='Transcription complete.';
    }catch(e){if(id===revision)status.textContent=e.message;}
    finally{run.disabled=!lang.value;}
  });
  save.addEventListener('click',()=>{if(!current)return;const u=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='langlab-ipa.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
  q('llIpaReload').addEventListener('click',()=>{clear();load();});
  load();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',initIntegratedIPA,{once:true}); else initIntegratedIPA();
})();
