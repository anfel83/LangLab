'use strict';
const $=id=>document.getElementById(id), ns='http://www.w3.org/2000/svg';
let report=null, model=null, comparison=null, page=0, busy=false;
const fmt=(n,d=3)=>n==null?'—':Number(n).toFixed(d), count=n=>Number(n).toLocaleString('en-GB');
function status(s,error=false){$('status').textContent=s;$('status').classList.toggle('error',error)}
function element(name,text,cls){const e=document.createElement(name);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
function svgEl(name,attrs={},text){const e=document.createElementNS(ns,name);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(text!=null)e.textContent=text;return e}
function chart(id,w,h,label){const s=svgEl('svg',{viewBox:`0 0 ${w} ${h}`,role:'img','aria-label':label});$(id).replaceChildren(s);return s}
function draw(s,name,attrs,text){const e=svgEl(name,attrs,text);s.append(e);return e}
function placeholder(id,t){$(id).replaceChildren(element('p',t))}
function metrics(id,items){$(id).replaceChildren(...items.map(([l,v])=>{const b=element('div');b.append(element('small',l),element('strong',v));return b}))}
let languageTextSnapshot=null, automaticLanguageCode='und';
function synchronizeCorpusLanguage(){
 if(typeof wholeCorpus!=='undefined'&&wholeCorpus)return;
 if($('manualLanguage').checked)return;
 const text=$('corpus').value;
 if(text!==languageTextSnapshot)applyLanguageDetection(text);
 else if($('language').value!==automaticLanguageCode){$('language').value=automaticLanguageCode;$('language').dispatchEvent(new Event('input'));}
}
function input(){synchronizeCorpusLanguage();return {...(typeof wholeCorpus!=='undefined'&&wholeCorpus?{corpus_group:wholeCorpus.id}:{}),text:$('corpus').value,language:$('language').value,mode:$('mode').value,fold:$('fold').checked,strip_headers:$('stripHeaders').checked}}
function setCorpusLanguage(code, message){
 languageTextSnapshot=$('corpus').value;automaticLanguageCode=code||'und';
 $('manualLanguage').checked=false;$('language').readOnly=true;
 $('language').value=automaticLanguageCode;$('languageDetection').textContent=message;
 $('language').dispatchEvent(new Event('input'));
}
function applyLanguageDetection(text, fallback=''){
 const result=detectCorpusLanguage(text);
 if(fallback&&fallback!=='und')setCorpusLanguage(fallback,`Using declared corpus language: ${displayLanguage(fallback)} (${fallback}). ${result.code!=='und'&&result.code!==fallback?'Automatic estimate differs; verify the corpus label.':'Automatic estimate does not override the declared language.'}`);
 else setCorpusLanguage(result.code,result.code==='und'?result.reason:`Detected ${displayLanguage(result.code)} (${result.code}). ${result.reason}`);
}
function refreshActiveCorpus(){
 const target=$('activeCorpusStatus');if(!target)return;
 const text=$('corpus').value;
 if(typeof wholeCorpus!=='undefined'&&wholeCorpus){target.textContent=`Active corpus: ${wholeCorpus.name} · ${count(wholeCorpus.document_count)} documents · ${count(wholeCorpus.character_count)} characters · ${displayLanguage(wholeCorpus.language)}. Whole-corpus frequencies, concordance, collocates, Word2Vec and grammatical sketches use all stored documents. Some other tools require a storage part.`;const preview=$('activeCorpusPreview');if(preview)preview.textContent=wholeCorpus.preview;return;}
 if(typeof openedParallel!=='undefined'&&openedParallel&&openedParallel.corpus.kind==='parallel'){
  const docs=openedParallel.documents;target.textContent=`Active parallel corpus: ${openedParallel.corpus.name} · ${docs.length} documents. Use Parallel corpora to align and search.`;
  const preview=$('activeCorpusPreview');if(preview)preview.textContent=docs.slice(0,2).map(d=>`${d.name} (${displayLanguage(d.language)}):\n${d.text.slice(0,300)}`).join('\n\n');return;
 }
 let name=typeof workingCorpusName==='string'&&workingCorpusName?workingCorpusName:'Working text';
 if(typeof editingCorpus!=='undefined'&&editingCorpus&&editingCorpus.corpus.kind==='single'&&editingCorpus.documents.map(d=>d.text).join('\n\n')!==text)name='Working text (modified)';
 target.textContent=text.trim()?`Active corpus: ${name} · language: ${displayLanguage($('language').value||'und')}. Corpus tools use this text; some areas let you choose a different corpus or provide separate input.`:'No active corpus. Open or import text in Corpus library.';
 const preview=$('activeCorpusPreview');if(preview)preview.textContent=text.trim()?text.slice(0,600)+(text.length>600?'…':''):'No corpus text is open.';
}
$('manualLanguage').addEventListener('change',()=>{
 const manual=$('manualLanguage').checked;$('language').readOnly=!manual;
 if(manual){languageTextSnapshot=$('corpus').value;$('languageDetection').textContent='Language set manually.';$('language').focus();}
 else applyLanguageDetection($('corpus').value);
});
$('language').addEventListener('input',event=>{if(event.isTrusted&&$('manualLanguage').checked){languageTextSnapshot=$('corpus').value;$('languageDetection').textContent='Language set manually.';}});
let languageDetectTimer;
$('corpus').addEventListener('input',event=>{
 if(!event.isTrusted)return;
 clearTimeout(languageDetectTimer);const text=$('corpus').value;
 languageDetectTimer=setTimeout(()=>{if($('corpus').value===text)synchronizeCorpusLanguage();},500);
});
// Browsers and other app flows can restore or set a textarea without firing input.
window.setInterval(synchronizeCorpusLanguage,1000);
function selectCurrentScientificCorpus(){const el=$('scientificCorpus');if(el&&[...el.options].some(o=>o.value==='current')){el.value='current';el.dispatchEvent(new Event('change'));}}

function params(){const p={algorithm:$('algorithm').value};for(const k of ['dimensions','window','min_count','epochs','seed','runs']){if($(k).value==='')throw Error('Fill all training parameters.');p[k]=Number($(k).value)}return p}
async function api(url,data){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const p=await r.json();if(!r.ok)throw Error(p.error||`HTTP ${r.status}`);return p}
function llEnglishGlove(language){
    const code=String(language||'').trim().toLowerCase().replaceAll('_','-');
    return code==='en'||code==='english'||code.startsWith('en-');
}
function llSemanticMapSource(){
    return model?.parameters?.source==='gensim-data'?'English GloVe · external vocabulary':`Corpus Word2Vec · ${model?.provenance?.language||$('language').value}`;
}
function toggle(){const english=llEnglishGlove($('language').value);$('pretrainedModel').disabled=busy||!english;$('loadPretrained').disabled=busy||!english;$('loadPretrained').textContent=english?'Download / load English GloVe':'English GloVe unavailable — train Word2Vec';for(const id of ['analyse','train','runScientific','openCorpus','logout'])$(id).disabled=busy;for(const id of ['corpus','upload','language','mode','fold','stripHeaders','algorithm','dimensions','window','min_count','epochs','seed','runs','a','b'])$(id).disabled=busy;$('compare').disabled=busy||!model;$('export').disabled=busy||!report;$('csv').disabled=busy||!report}
async function run(fn){if(busy)return;busy=true;toggle();try{await fn()}catch(e){status(e.message,true)}finally{busy=false;toggle()}}
function provenance(){if(!report){$('provenanceSummary').textContent='No analysis yet. Load a corpus and select Analyse corpus.';$('provenance').textContent='No analysis yet.';return} const p=report.provenance, m=model?.parameters; $('provenanceSummary').textContent=`Language: ${p.language}. Tokenisation: ${p.tokenisation}. Case folded: ${p.casefold?'yes':'no'}. Corpus identifiers removed: ${p.headers_removed}. `+(m?`Word model: ${m.model_name||'Word2Vec ('+m.algorithm+')'}.`:'No word model loaded.');$('provenance').textContent=JSON.stringify({corpus:p,training:m||null},null,2)}
function warnings(arr){$('warnings').replaceChildren(...arr.map(t=>element('p',t)))}
function clearModel(){model=null;comparison=null;$('modelInfo').textContent='Train Word2Vec or load a pretrained model first.';$('projectionInfo').textContent='Train to project the most frequent model vectors onto two principal components.';placeholder('projection','No trained model');clearComparison();toggle();provenance()}
function clearComparison(){
    const hadMap = !!comparison?.semantic_map;
    comparison = null;
    if(hadMap && model?.projection) projection(model.projection);
    metrics('scores', [['Cosine similarity','—'],['Cosine distance','—'],['Euclidean distance','—']]);
    $('semanticEvidence').textContent = '';
    $('semanticExamples').replaceChildren();
    $('semanticCalculation').textContent = '';
    $('semanticDetails').hidden = true;
    $('semanticDetails').open = false;
    placeholder('neighbors','Compare two words to see neighbours.');
    placeholder('stability','Compare to see scores across seeds.');
    $('uncertainty').textContent = '';
}
function invalidate(){if(typeof advClear==='function')advClear();if(typeof clearScientific==='function'){clearScientific();queueScientificWords()}$('ngramRows').replaceChildren();$('ngramInfo').textContent='Showing up to 200 most frequent sequences.';report=null;clearModel();warnings([]);metrics('metrics',[['Tokens','—'],['Types','—'],['Entropy · bits','—'],['Type/token ratio','—']]);$('source').textContent='No analysis for current input';placeholder('frequency','Analyse the current corpus.');placeholder('zipf','Analyse the current corpus.');$('fit').textContent='Descriptive least-squares fit, not a formal Zipf goodness-of-fit test.';$('zipfComment').textContent='Analyse a corpus to see comments about its words.';table();status('Corpus changed. Analyse or train again.');toggle()}
function bars(id,rows,field,kind){const w=440,h=Math.max(110,rows.length*22+28),left=130,right=64,s=chart(id,w,h,kind),min=kind==='Cosine similarity'?-1:0,max=kind==='Cosine similarity'?1:Math.max(...rows.map(r=>r[field]),1),scale=x=>left+(x-min)/(max-min)*(w-left-right);if(min<0)draw(s,'line',{x1:scale(0),x2:scale(0),y1:0,y2:h-20,stroke:'#778b7b'});rows.forEach((r,i)=>{const y=i*22+5,v=r[field],x=scale(v),z=scale(0);const t=draw(s,'text',{x:left-7,y:y+12,'text-anchor':'end',class:'word'},r.word.length>18?r.word.slice(0,17)+'…':r.word);t.append(svgEl('title',{},r.word));draw(s,'rect',{x:Math.min(x,z),y,width:Math.max(.5,Math.abs(x-z)),height:14,rx:2,fill:v<0?'#dca878':'#79c994'});draw(s,'text',{x:w-5,y:y+12,'text-anchor':'end'},kind==='Cosine similarity'?fmt(v):count(v))});draw(s,'text',{x:left,y:h-4},kind==='Cosine similarity'?'−1                    0                    +1':'0');}
function zipf(){const rows=report.rows;const top=rows[0];$('zipfComment').textContent=`Most frequent: “${top.word}” occurs ${count(top.count)} ${top.count===1?'time':'times'}. This text has ${count(report.types)} distinct word forms; ${count(report.hapax)} occur only once. Counts reflect the selected text and tokenisation.`;const w=440,h=275,l=54,r=14,t=14,b=42,s=chart('zipf',w,h,'Log rank versus log frequency');const xmax=Math.max(.1,Math.log10(rows.length)),ymax=Math.max(.1,Math.log10(rows[0].count)),x=v=>l+v/xmax*(w-l-r),y=v=>h-b-v/ymax*(h-b-t);for(let i=0;i<=4;i++){const xx=i*xmax/4,yy=i*ymax/4;draw(s,'line',{x1:x(xx),x2:x(xx),y1:t,y2:h-b,stroke:'#34433a'});draw(s,'line',{x1:l,x2:w-r,y1:y(yy),y2:y(yy),stroke:'#34433a'});draw(s,'text',{x:x(xx),y:h-b+16,'text-anchor':'middle'},fmt(xx,1));draw(s,'text',{x:l-6,y:y(yy)+4,'text-anchor':'end'},fmt(yy,1))}draw(s,'text',{x:w/2,y:h-4,'text-anchor':'middle'},'log₁₀(rank)');draw(s,'text',{x:12,y:h/2,transform:`rotate(-90 12 ${h/2})`,'text-anchor':'middle'},'log₁₀(count)');const step=Math.max(1,Math.ceil(rows.length/1000));rows.filter((_,i)=>i%step===0||i===rows.length-1).forEach(d=>draw(s,'circle',{cx:x(Math.log10(d.rank)),cy:y(Math.log10(d.count)),r:2,fill:'#96e5ad',opacity:.8}));if(report.fit){const f=report.fit;const clip=draw(s,'clipPath',{id:'zipfclip'});draw(clip,'rect',{x:l,y:t,width:w-l-r,height:h-b-t});draw(s,'line',{x1:x(0),x2:x(Math.log10(rows.length)),y1:y(f.intercept),y2:y(f.intercept+f.slope*Math.log10(rows.length)),stroke:'#f2c07c','stroke-width':2,'stroke-dasharray':'5 3','clip-path':'url(#zipfclip)'});$('fit').textContent=`OLS slope ${fmt(f.slope)} · R² ${fmt(f.r2)} · RMSE ${fmt(f.rmse)} log₁₀ units. Descriptive only.`}else $('fit').textContent='Fit unavailable: requires ≥3 types and non-constant counts.'}
function table(){let rows=report?.rows||[],q=$('filter').value.toLowerCase();rows=rows.filter(r=>r.word.toLowerCase().includes(q));const pages=Math.max(1,Math.ceil(rows.length/50));page=Math.max(0,Math.min(page,pages-1));const tr=rows.slice(page*50,page*50+50).map(r=>{const e=element('tr');for(const v of [r.rank,r.word,count(r.count),fmt(r.ppm,1)])e.append(element('td',v));return e});if(!tr.length){const e=element('tr'),d=element('td',report?'No matching words':'No corpus loaded');d.colSpan=4;e.append(d);tr.push(e)}$('frequencyRows').replaceChildren(...tr);$('page').textContent=report?`${count(rows.length)} types · ${page+1}/${pages}`:'—';$('prev').disabled=page===0;$('next').disabled=page+1>=pages}
function showReport(r){report=r;page=0;metrics('metrics',[['Tokens',count(r.tokens)],['Types',count(r.types)],['Entropy · bits',fmt(r.entropy)],['Type/token ratio',fmt(r.ttr)],['Hapax types',count(r.hapax)]]);$('source').textContent=`${r.provenance.scope==='all stored documents'?count(r.provenance.documents)+' documents · whole corpus · ':''}${r.provenance.language} · ${count(r.sentences)} segments · ${r.provenance.tokenisation_detail||r.provenance.tokenisation}`;bars('frequency',r.rows.slice(0,15),'count','Count');zipf();table();warnings(r.warnings);provenance();toggle()}
function projection(p) {
 const w=680,h=410,pad=65,svg=chart('projection',w,h,'PCA projection of word embeddings');
 const points=p.points, xs=points.map(v=>v.x), ys=points.map(v=>v.y), minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys), span=Math.max(maxX-minX,maxY-minY,1e-10), scale=Math.min(w-pad*2,h-pad*2)/span;
 let zoom=1,dx=0,dy=0,drag=null;
 const layer=draw(svg,'g',{}), nodes=[];
 for(const point of points){
  const group=draw(layer,'g',{tabindex:0,role:'button','aria-label':point.word});
  draw(group,'circle',{r:5,fill:point.queried?'#f4c783':'#96e5ad'});
  if(points.length<=150 || point.queried) draw(group,'text',{x:8,y:-6,fill:'#ecf5ed'},point.similarity==null?point.word:`${point.word} · ${fmt(point.similarity,3)}`);
  group.addEventListener('click',()=>{$('a').value=point.word;clearComparison();status(`Selected ${point.word} as word A.`)});
  nodes.push({group,point});
 }
 function redraw(){for(const {group,point} of nodes){const x=w/2+(point.x-(minX+maxX)/2)*scale*zoom+dx, y=h/2-(point.y-(minY+maxY)/2)*scale*zoom+dy;group.setAttribute('transform',`translate(${x} ${y})`);}}
 svg.addEventListener('wheel',event=>{event.preventDefault();zoom=Math.max(.5,Math.min(10,zoom*(event.deltaY<0?1.2:1/1.2)));redraw();},{passive:false});
 svg.addEventListener('pointerdown',event=>{drag={x:event.clientX,y:event.clientY,dx,dy};svg.setPointerCapture(event.pointerId)});
 svg.addEventListener('pointermove',event=>{if(!drag)return;const rect=svg.getBoundingClientRect();dx=drag.dx+(event.clientX-drag.x)*w/rect.width;dy=drag.dy+(event.clientY-drag.y)*h/rect.height;redraw();});
 svg.addEventListener('pointerup',()=>{drag=null});svg.addEventListener('pointercancel',()=>{drag=null});redraw();
 $('projectionInfo').textContent=points.some(point=>point.similarity!=null)?'Cosine scores are calculated from original vectors relative to word A. The map shows a two-dimensional PCA projection.':`${points.length} model words · PCA projection`;
 $('projectionInfo').textContent=llSemanticMapSource()+' · '+$('projectionInfo').textContent;

 if(Number.isFinite(p.explained_variance)) $('projectionInfo').textContent += ` · ${(100*p.explained_variance).toFixed(1)}% variance retained`;
}
function showComparison(c){
    comparison = c;
    showSemanticExamples(c);
    metrics('scores',[['Cosine similarity',fmt(c.similarity,4)],['Cosine distance',fmt(c.distance,4)],['Euclidean distance',fmt(c.euclidean,4)]]);
    const pretrained = model.parameters.source === 'gensim-data';
    const displayed = c.calculation;
    const context = c.training_context_occurrences;
    if (pretrained) {
        $('semanticEvidence').textContent = `Compared using pretrained English GloVe. In your text, “${c.a}” appears ${count(c.count_a)} times and “${c.b}” appears ${count(c.count_b)} times.`;
    } else {
        const sample = report?.tokens < 10000 ? ' Similarities from small texts can be misleading.' : '';
        const span = c.runs.length > 1 ? ` Cosine scores across runs: ${fmt(c.minimum,4)} to ${fmt(c.maximum,4)}.` : '';
        $('semanticEvidence').textContent = `Trained on your text. Occurrences with nearby training words: “${c.a}” ${count(context.a)}, “${c.b}” ${count(context.b)}.${span}${sample}`;
    }
    $('semanticDetails').hidden = false;
    const seed = pretrained ? 'Pretrained vectors' : `Training seed ${displayed.seed}`;
    const operand = value => Number(value.toPrecision(10));
    $('semanticCalculation').textContent =
        `${seed}, ${displayed.dimensions} dimensions. Cosine = dot product ÷ (length of A × length of B) = ${operand(displayed.dot_product)} ÷ (${operand(displayed.norm_a)} × ${operand(displayed.norm_b)}) = ${fmt(c.similarity,8)}. Cosine distance is 1 minus that score. Euclidean distance measures the straight-line distance between the original vectors.`;
    bars('neighbors', c.neighbors, 'similarity', 'Cosine similarity');
    if (c.semantic_map) projection(c.semantic_map);
    if (pretrained) {
        placeholder('stability', 'One pretrained set of vectors is used for this comparison.');
        $('uncertainty').textContent = '';
        return;
    }
    const plot = chart('stability', 440, 180, 'Cosine similarity by training seed');
    const x = i => 48 + (i + .5) / c.runs.length * 367;
    const y = value => 14 + (1 - value) / 2 * 126;
    for (const value of [-1, -.5, 0, .5, 1]) {
        draw(plot,'line',{x1:48,x2:415,y1:y(value),y2:y(value),stroke:'#42574a'});
        draw(plot,'text',{x:41,y:y(value)+4,'text-anchor':'end'},value);
    }
    c.runs.forEach((value,i) => {
        draw(plot,'circle',{cx:x(i),cy:y(value),r:5,fill:'#96e5ad'});
        draw(plot,'text',{x:x(i),y:158,'text-anchor':'middle'},String(model.parameters.seeds[i]));
        draw(plot,'text',{x:x(i),y:Math.max(10,y(value)-9),'text-anchor':'middle'},fmt(value,2));
    });
    draw(plot,'text',{x:220,y:176,'text-anchor':'middle'},'Seed');
    $('uncertainty').textContent = c.runs.length > 1
        ? `Mean ${fmt(c.mean,4)} · sample SD ${fmt(c.sd,4)}. This measures variation between seeds.`
        : 'One training run. Seed variation needs at least two runs.';
}
async function showSemanticExamples(result){
    const container=$('semanticExamples');
    container.textContent='Finding example sentences in the current text…';
    try {
        const words=[...new Set([result.a,result.b])];
        const results=await Promise.all(words.map(query=>api('/api/search',{...input(),query,search_mode:'literal',case_sensitive:!$('fold').checked,whole_word:true})));
        if(comparison!==result)return;
        container.replaceChildren();
        words.forEach((word,i)=>{
            container.append(element('strong',`Examples for “${word}” in the current text`));
            const passages=results[i].passages.slice(0,3);
            if(!passages.length)container.append(element('p','No example found in the current text.'));
            for(const passage of passages){const p=element('p');for(const part of passage.parts)p.append(part.matched?element('mark',part.text):document.createTextNode(part.text));container.append(p)}
        });
    } catch (_) {if(comparison===result)container.textContent='Example sentences could not be loaded.';}
}
async function loadSample(lang){return run(async()=>{status('Loading sample…');const r=await fetch(`/samples/${lang}`);if(!r.ok)throw Error('Sample unavailable');$('corpus').value=await r.text();const sampleLanguage=lang==='alice'?'en':lang;setCorpusLanguage(sampleLanguage,`Sample language: ${displayLanguage(sampleLanguage)} (${sampleLanguage}).`);$('mode').value=lang==='zh'?'segmented':'unicode';$('fold').checked=true;[$('a').value,$('b').value]=({en:['dog','wolf'],fr:['chien','loup'],de:['hund','wolf'],zh:['狗','狼'],alice:['alice','rabbit']})[lang];invalidate();refreshActiveCorpus();status('Analysing sample…');showReport(await api('/api/analyse',input()));status('Sample analysed. Train a model to explore semantics.')})}
for(const id of ['corpus','language','mode','fold','stripHeaders'])$(id).addEventListener('input',invalidate);for(const id of ['a','b'])$(id).addEventListener('input',clearComparison);for(const id of ['algorithm','dimensions','window','min_count','epochs','seed','runs'])$(id).addEventListener('input',()=>{clearModel();status('Training parameters changed. Train again.')});$('upload').addEventListener('change',()=>run(async()=>{const f=$('upload').files[0];if(!f)return;if(f.size>8000000)throw Error('File exceeds 8 MB input limit.');const text=decodeCorpusText(await f.arrayBuffer()).text;if(!text.trim())throw Error('The selected file is empty.');if(text.length>2000000)throw Error('The file exceeds the 2 million character corpus limit.');if(!allowDocumentSwitch())return;if($('corpus').value.trim()&&$('corpus').value!==text&&!window.confirm('Replace the current working text? Save any changes you want to keep first.'))return;closeEditor();$('learnerFiles').value='';$('corpus').value=text;$('corpus').dispatchEvent(new Event('input'));workingCorpusName=f.name;temporaryCorpusDocuments=[{name:f.name,text}];$('savedCorpora').selectedIndex=-1;lastOpenedCorpusChoice='';applyLanguageDetection(text);selectCurrentScientificCorpus();refreshActiveCorpus();status(`Opened ${f.name}. Select Analyse corpus to update results.`)}));$('analyse').addEventListener('click',()=>run(async()=>{status('Analysing corpus…');showReport(await api('/api/analyse',input()));status('Corpus analysis complete.')}));$('train').addEventListener('click',()=>run(async()=>{clearModel();const p=params();const data=input();status('Analysing corpus…');showReport(await api('/api/analyse',data));status('Training Word2Vec. This may take a moment…');model=await api('/api/train',{...data,params:p});$('modelInfo').textContent=`Corpus Word2Vec · ${data.language} · ${model.vocabulary} retained types · ${model.excluded_types} excluded · ${p.algorithm} · ${p.dimensions} dimensions · ${p.runs} runs`;projection(model.projection);warnings(model.warnings);provenance();status('Model trained. Compare words from its vocabulary.')}));$('compare').addEventListener('click',()=>run(async()=>{clearComparison();status('Comparing vectors…');const c=await api('/api/compare',{model_id:model.model_id,a:$('a').value,b:$('b').value});showComparison(c);status(`Compared ${c.a} and ${c.b}.`)}));$('filter').addEventListener('input',()=>{page=0;table()});$('prev').addEventListener('click',()=>{page--;table()});$('next').addEventListener('click',()=>{page++;table()});
function download(name,text,type){const u=URL.createObjectURL(new Blob([text],{type})),a=element('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
$('export').addEventListener('click',()=>{if(report){const m=model?{...model}:null;if(m)delete m.model_id;download('langlab-analysis.json',JSON.stringify({schema_version:1,analysis:report,model:m,comparison},null,2),'application/json')}});$('csv').addEventListener('click',()=>{if(report){const esc=s=>'"'+String(s).replaceAll('"','""')+'"';download('langlab-frequencies.csv','rank,word,count,per_million\n'+report.rows.map(r=>[r.rank,esc(/^[=+\-@\t\r]/.test(r.word)?"'"+r.word:r.word),r.count,r.ppm].join(',')).join('\n'),'text/csv;charset=utf-8')}});$('savedCorpora').value='sample:en';loadSample('en');

$('showNgrams').addEventListener('click',()=>run(async()=>{status('Counting n-grams…');const r=await api('/api/ngrams',{...input(),n:Number($('ngramSize').value)});$('ngramRows').replaceChildren(...r.rows.map(row=>{const tr=element('tr');tr.append(element('td',row.text),element('td',count(row.count)));return tr}));$('ngramInfo').textContent=`${count(r.total)} total · ${count(r.unique)} unique · showing up to 200`;status('N-gram counts ready.')}));
$('loadPretrained').addEventListener('click',()=>run(async()=>{clearModel();const data=input();if(!llEnglishGlove(data.language))throw Error('English GloVe is unavailable for this corpus. Train Word2Vec on the active text.');status('Loading pretrained model; first download may take several minutes…');showReport(await api('/api/analyse',data));model=await api('/api/pretrained',{...data,model_name:$('pretrainedModel').value});$('modelInfo').textContent=`Pretrained ${model.parameters.model_name} · ${count(model.vocabulary)} words · ${model.parameters.dimensions} dimensions`;projection(model.projection);warnings(model.warnings);provenance();status('Pretrained model loaded. Compare words from its vocabulary.')}));
