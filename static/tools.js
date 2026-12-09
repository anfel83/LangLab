'use strict';
const udTags = ['ADJ','ADP','ADV','AUX','CCONJ','DET','INTJ','NOUN','NUM','PART','PRON','PROPN','PUNCT','SCONJ','SYM','VERB','X'];
function udCell(value) { return element('td', value == null || value === '' ? '—' : typeof value === 'object' ? Object.entries(value).map(([k,v])=>`${k}=${v}`).join('|') : value); }
function drawUdTrees(trees) {
 const target=$('udTrees');target.replaceChildren();let index=0;
 const navigation=element('div',null,'actions'),previous=element('button','Previous sentence'),next=element('button','Next sentence'),label=element('span');navigation.append(previous,label,next);
 const diagram=element('div',null,'scroll'),inspector=element('div');target.append(navigation,diagram,inspector);
 function render(){
  const tree=trees[index],words=tree.words.filter(word=>Number.isInteger(word.id));label.textContent=`Sentence ${index+1} of ${trees.length}`;previous.disabled=index===0;next.disabled=index===trees.length-1;
  const width=Math.max(520,words.length*120+70),height=200,svg=svgEl('svg',{viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':`Dependency tree, sentence ${index+1}`});svg.classList.add('dependency-tree');diagram.replaceChildren(svg);
  const x=id=>55+(id-1)*Math.max(100,(width-110)/Math.max(1,words.length-1));
  for(const word of words){const b=x(word.id),a=word.head?x(word.head):b,top=word.head?Math.max(18,76-Math.abs(word.id-word.head)*12):12;draw(svg,'path',{d:word.head?`M ${a} 112 Q ${a} ${top} ${(a+b)/2} ${top} Q ${b} ${top} ${b} 112`:`M ${b} 25 L ${b} 112`,fill:'none',stroke:'#c8d9cb','stroke-width':1.5});draw(svg,'path',{d:`M ${b-4} 106 L ${b} 113 L ${b+4} 106`,fill:'none',stroke:'#c8d9cb'});draw(svg,'text',{x:word.head?(a+b)/2:b+5,y:Math.max(12,top-4),'text-anchor':word.head?'middle':'start',fill:'#e5f1e7'},word.deprel||'');}
  for(const word of words){const xx=x(word.id),g=draw(svg,'g',{tabindex:0,role:'button','aria-label':`${word.form}, ${word.upos||'unknown'}`});draw(g,'text',{x:xx,y:130,'text-anchor':'middle',fill:'#f2f7f2'},word.form);draw(g,'text',{x:xx,y:151,'text-anchor':'middle',fill:'#a2e3b2'},word.upos||'—');draw(g,'text',{x:xx,y:171,'text-anchor':'middle',fill:'#c8d9cb'},word.lemma||'—');
   function select(){inspector.replaceChildren(element('h3',`Selected word: ${word.form}`));const table=element('table'),body=element('tbody');const features=typeof word.feats==='string'?Object.fromEntries(word.feats.split('|').filter(x=>x.includes('=')).map(x=>x.split('='))):word.feats||{};for(const [key,value] of [['Lemma',word.lemma],['UPOS',word.upos],['XPOS',word.xpos],...Object.entries(features),['Dependency',word.deprel],['Head',word.head?words.find(row=>row.id===word.head)?.form:'ROOT']]){const tr=element('tr');tr.append(element('th',key),udCell(value));body.append(tr);}table.append(body);inspector.append(table);}
   g.addEventListener('click',select);g.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();select();}});
  }
  inspector.replaceChildren(element('p','Select a word to inspect its grammatical information.'));
 }
 previous.addEventListener('click',()=>{index--;render()});next.addEventListener('click',()=>{index++;render()});if(trees.length)render();
}
let udMorphologyResult = null;
function clearUdMorphology() {
 udMorphologyResult = null; $('udMorphologySummary').textContent = 'Analyse text or import a CoNLL-U file.'; $('udMorphologyResults').replaceChildren(); $('udMorphologyExport').disabled = true;
}
function showUd(result){
 drawUdTrees(result.trees||[]);$('udRows').replaceChildren();const count=result.words?.length??result.trees.reduce((n,t)=>n+t.words.length,0);$('udInfo').textContent=`${result.language||result.source||'Corpus'} · ${result.sentences} ${result.sentences===1?'sentence':'sentences'} · ${count} ${count===1?'word':'words'}`;
 const paradigms=new Map(),featureCounts=new Map();let total=0;
 for(const tree of result.trees||[])for(const word of tree.words){
  if(!word.lemma||!word.upos||['PUNCT','SYM'].includes(word.upos))continue;
  total++;const key=JSON.stringify([word.lemma,word.upos]);if(!paradigms.has(key))paradigms.set(key,{lemma:word.lemma,upos:word.upos,count:0,forms:new Map()});
  const item=paradigms.get(key);item.count++;item.forms.set(word.form,(item.forms.get(word.form)||0)+1);
  const feats=typeof word.feats==='string'?Object.fromEntries(word.feats.split('|').filter(x=>x.includes('=')).map(x=>x.split('='))):word.feats||{};
  for(const [name,value] of Object.entries(feats)){const feature=`${name}=${value}`;featureCounts.set(feature,(featureCounts.get(feature)||0)+1);}
 }
 const rows=[...paradigms.values()].map(item=>({lemma:item.lemma,upos:item.upos,count:item.count,forms:[...item.forms].sort((a,b)=>b[1]-a[1]).map(([form,count])=>({form,count}))})).sort((a,b)=>b.count-a.count||a.lemma.localeCompare(b.lemma));
 const features=[...featureCounts].map(([feature,count])=>({feature,count})).sort((a,b)=>b.count-a.count||a.feature.localeCompare(b.feature));
 udMorphologyResult={source:result.method||result.source||'UD annotations',language:result.language||null,eligible_words:total,paradigms:rows,features};
 $('udMorphologySummary').textContent=`${total} annotated words · ${rows.length} observed lemma/POS groups. Forms and features describe this text.`;
 $('udMorphologyResults').replaceChildren(ctTable(['Lemma','UPOS','Occurrences','Observed forms'],rows.slice(0,200).map(item=>[item.lemma,item.upos,item.count,item.forms.map(form=>`${form.form} (${form.count})`).join(', ')])));
 $('udMorphologyExport').disabled=false;
}
$('udMorphologyExport').addEventListener('click',()=>{if(udMorphologyResult)download('langlab-morphology.json',JSON.stringify(udMorphologyResult,null,2),'application/json');});
clearUdMorphology();
function llSyncUdLanguage(){
 const select=$('udLanguage'),code=$('language').value.trim().toLowerCase().replaceAll('_','-');
 const found=!!code&&[...select.options].some(o=>o.value===code);
 select.value=found?code:'';
 select.dispatchEvent(new Event('input'));
 $('udInfo').textContent=found?'Language selected from active corpus: '+code:'No matching Stanza language for '+(code||'unknown')+'. Choose a supported language explicitly or import annotated CoNLL-U.';
}
$('udFromCorpus').addEventListener('click',()=>{$('udText').value=$('corpus').value.slice(0,2000);llSyncUdLanguage();});
$('language').addEventListener('input',()=>{if($('udText').value.trim()){$('udLanguage').value='';$('udLanguage').dispatchEvent(new Event('input'));$('udInfo').textContent='Active corpus language changed. Choose the language of your passage or use the current corpus again.';}else llSyncUdLanguage();});

$('runUd').addEventListener('click',()=>{
 if(!$('udLanguage').value){$('udInfo').textContent='Choose a supported language for this passage; no English fallback.';return;}
 if(busy){$('udInfo').textContent='Another analysis is running. Please wait for it to finish.';return;}
 return run(async()=>{ $('udInfo').textContent='Analysing dependencies. The first use of a language may download a model and take several minutes.'; $('runUd').disabled=true; try { const request={text:$('udText').value,language:$('udLanguage').value,strip_headers:$('stripHeaders').checked};const result=await api('/api/ud',request);if(request.text!==$('udText').value||request.language!==$('udLanguage').value||request.strip_headers!==$('stripHeaders').checked)return;showUd(result);status('Dependency analysis complete.'); } catch(error) { $('udInfo').textContent=error.message; throw error; } finally { $('runUd').disabled=false; } });
});
$('conlluFile').addEventListener('change',()=>run(async()=>{const file=$('conlluFile').files[0];if(!file)return;if(file.size>2_000_000)throw Error('Choose a CoNLL-U file under 2 MB.');const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());const result=await api('/api/ud/conllu',{text});showUd(result);status('Annotated CoNLL-U loaded.');}));
fetch('/api/ud/languages').then(async r=>{const data=await r.json();if(!r.ok||!Array.isArray(data.languages))throw Error(data.error||'Stanza catalogue unavailable.');return data;}).then(data=>{$('udLanguage').replaceChildren(new Option('Choose language',''),...data.languages.map(row=>new Option(`${row.name} (${row.code})`,row.code)));llSyncUdLanguage();}).catch(error=>{$('udLanguage').replaceChildren(new Option('Language catalogue unavailable',''));$('udInfo').textContent=error.message;});
for(const id of ['udText','udLanguage'])$(id).addEventListener('input',()=>{$('udRows').replaceChildren();$('udTrees').replaceChildren();clearUdMorphology();$('udInfo').textContent='Text or language changed. Analyse again.';});
$('exportCorpusJson').addEventListener('click',()=>{if(!$('corpus').value.trim()){status('Load a corpus before exporting.',true);return}download('langlab-corpus.json',JSON.stringify({langlab_corpus_version:1,...input()},null,2),'application/json;charset=utf-8');status('Corpus JSON downloaded; it includes your text.')});
$('importJson').addEventListener('change',()=>run(async()=>{const f=$('importJson').files[0];$('importJson').value='';if(!f)return;if(f.size>8000000)throw Error('JSON file exceeds the 8 MB input limit.');let data;try{data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer()))}catch{throw Error('Invalid JSON or UTF-8. Choose a valid corpus JSON file.')}let text=typeof data==='string'?data:data?.text;if(!text&&Array.isArray(data?.documents))text=data.documents.map(d=>typeof d==='string'?d:d?.text).filter(t=>typeof t==='string').join('\n\n');if(typeof text!=='string'||!text.trim())throw Error('This JSON has no corpus text. Analysis JSON contains results only.');if(text.length>2000000)throw Error('Corpus exceeds the 2 million character input limit.');if(!allowDocumentSwitch())return;if($('corpus').value.trim()&&$('corpus').value!==text&&!window.confirm('Replace the current working text? Save any changes you want to keep first.'))return;closeEditor();$('learnerFiles').value='';$('corpus').value=text;$('corpus').dispatchEvent(new Event('input'));workingCorpusName=f.name;temporaryCorpusDocuments=[{name:f.name,text}];$('savedCorpora').selectedIndex=-1;lastOpenedCorpusChoice='';if(typeof data.language==='string'&&data.language.trim())setCorpusLanguage(data.language.trim(),`Language from imported corpus: ${displayLanguage(data.language.trim())}.`);else applyLanguageDetection(text);selectCurrentScientificCorpus();refreshActiveCorpus();if(['unicode','segmented'].includes(data.mode))$('mode').value=data.mode;if(typeof data.fold==='boolean')$('fold').checked=data.fold;if(typeof data.strip_headers==='boolean')$('stripHeaders').checked=data.strip_headers;invalidate();status('Corpus JSON loaded. Analyse it to refresh results.')}));
