'use strict';
let advResult=null, advRevision=0;
function advClear(){advRevision++;advResult=null;$('advExport').disabled=true;$('advResults').replaceChildren();$('advChart').replaceChildren();$('advInfo').textContent='Run the tool for the current corpus and settings.';}
function advControls(){const t=$('advTool').value;$('advNodeFields').hidden=t==='query';$('advPosField').hidden=t==='distribution';$('advOtherFields').hidden=t!=='difference';$('advQueryField').hidden=t!=='query';$('advMinimumField').hidden=['query','distribution'].includes(t);$('advHelp').textContent=t==='distribution'?'Exact processed word frequencies per document, with deviation of proportions (DP). No annotation needed.':'Automatic multilingual UD annotation processes the corpus in batches. Large corpora can take time. First use may download a model. Relation-based logDice uses relation-event marginals; this is not Sketch Engine grammar equivalence.';advClear();}
$('advOtherPos').replaceChildren(...Array.from($('advPos').options,x=>x.cloneNode(true)));
function advRender(r){
  const number=v=>v==null?'—':fmt(v,3), example=e=>e?`${r.documents[e.file_index]?.name||'Document'}: ${e.sentence}`:'—';let headers,rows;
  if(r.tool==='sketch'){headers=['Relation','Lemma','POS','Count','logDice','Example'];rows=r.rows.map(x=>[x.relation,x.lemma,x.pos,x.count,number(x.logdice),example(x)]);}
  else if(r.tool==='difference'){headers=['Relation','Lemma','POS','Count A','Count B','logDice A','logDice B','A / 1,000','B / 1,000','Difference','Example A','Example B'];rows=r.rows.map(x=>[x.relation,x.lemma,x.pos,x.count_a,x.count_b,number(x.logdice_a),number(x.logdice_b),number(x.per1000_a),number(x.per1000_b),number(x.difference_per1000),example(x.example_a),example(x.example_b)]);}
  else if(r.tool==='thesaurus'){headers=['Lemma','POS','Occurrences','Profile cosine','Shared features'];rows=r.rows.map(x=>[x.lemma,x.pos,x.count,number(x.similarity),x.shared_features]);}
  else if(r.tool==='query'){headers=['Document','Left','Match','Right'];rows=r.rows.map(x=>[r.documents[x.file_index].name,x.left,element('mark',x.match),x.right]);}
  else {headers=['Document','Tokens','Occurrences','Per million'];rows=r.rows.map(x=>[x.file,x.tokens,x.count,number(x.per_million)]);}
  $('advResults').replaceChildren(rows.length?ctTable(headers,rows):element('p','No results meet the selected criteria.'));
  $('advInfo').textContent=`${r.total_rows} results${r.total_rows>r.rows.length?` · showing ${r.rows.length}`:''}. `+(r.node?`${r.node}${r.pos?' / '+r.pos:''}: ${count(r.node_count??r.count)} occurrences. `:'')+(r.other?`${r.other} / ${r.other_pos}: ${count(r.other_count)} occurrences. `:'')+(r.tool==='distribution'?`DP: ${number(r.dp)}. Zero means proportional distribution, not necessarily even raw counts. `:'')+(r.tool==='thesaurus'?'Shared grammatical contexts indicate distributional similarity, not synonymy. ':'')+r.limitations;
  if(r.tool==='distribution'&&r.rows.length){const data=r.rows.slice(0,20), max=Math.max(1,...data.map(x=>x.per_million));const svg=chart('advChart',440,30+data.length*24,'Frequency per million, first 20 documents');data.forEach((x,i)=>{const y=12+i*24;draw(svg,'text',{x:130,y:y+10,'text-anchor':'end'},x.file.slice(0,20));draw(svg,'rect',{x:138,y,width:230*x.per_million/max,height:14,fill:'#79c994'});draw(svg,'text',{x:435,y:y+10,'text-anchor':'end'},fmt(x.per_million,1));});draw(svg,'text',{x:138,y:24+data.length*24},'Occurrences per million');}
  if(r.tool==='thesaurus'&&r.rows.length)bars('advChart',r.rows.slice(0,12).map(x=>({word:x.lemma,similarity:x.similarity})),'similarity','Cosine similarity');
  advResult=r;$('advExport').disabled=false;
}
$('advTool').addEventListener('change',advControls);
for(const id of ['advNode','advPos','advOther','advOtherPos','advQuery','advMinimum','corpus','language','mode','fold','stripHeaders'])$(id).addEventListener('input',advClear);
let advJob = null;
$('advRun').addEventListener('click',()=>run(async()=>{
 advClear(); const revision=advRevision; $('advRun').disabled=true; $('advCancel').hidden=false;
 $('advProgress').hidden=false; $('advProgress').removeAttribute('value'); $('advInfo').textContent='Starting analysis…';
 try {
  const {text,...settings}=input();
  const payload={...settings,documents:activeCorpusDocuments(),tool:$('advTool').value,node:$('advNode').value,pos:$('advPos').value,other:$('advOther').value,other_pos:$('advOtherPos').value,query:$('advQuery').value,minimum:Number($('advMinimum').value)};
  const started=await api('/api/advanced/start',payload); advJob=started.id;
  while (true) {
   const job=await api('/api/advanced/status',{id:advJob});
   if (job.status==='completed') {if(revision===advRevision){advRender(job.result);status('Advanced corpus analysis complete.');}break;}
   if (job.status==='error') throw Error(job.error);
   if (job.status==='cancelled') {if(revision===advRevision)$('advInfo').textContent='Analysis cancelled.';break;}
   if (revision===advRevision) {
    if(job.total>0){const pct=Math.min(100,Math.round(job.processed/job.total*100));$('advProgress').value=pct;$('advInfo').textContent=`Analysing corpus… ${pct}% of text processed.`;}
    else {$('advProgress').removeAttribute('value');$('advInfo').textContent=job.status==='queued'?'Waiting for the previous analysis…':'Loading the language model and preparing analysis…';}
   }
   await new Promise(resolve=>setTimeout(resolve,1000));
  }
 } catch(error) {if(revision===advRevision)$('advInfo').textContent=error.message;throw error;}
 finally {advJob=null;$('advRun').disabled=false;$('advCancel').hidden=true;$('advProgress').hidden=true;}
}));
$('advCancel').addEventListener('click',async()=>{
 if(!advJob)return;
 $('advCancel').disabled=true;
 try {await api('/api/advanced/cancel',{id:advJob});$('advInfo').textContent='Stopping after the current batch…';}
 catch(error){$('advInfo').textContent=error.message;}
 finally {$('advCancel').disabled=false;}
});
$('advExport').addEventListener('click',()=>{if(advResult)download('langlab-advanced.json',JSON.stringify(advResult,null,2),'application/json');});
advControls();
