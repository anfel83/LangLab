'use strict';
let ctCsv=null,ctDocuments=[],ctOffset=0,ctAnnotations=new Map(),ctColumns=["Label","Annotation note"],ctPinned=null,ctTableId=null,ctTotal=0;
function ctControls(){const tool=$('ctTool').value;$('ctQueryFields').hidden=tool==='keywords';$('ctSearchOptions').hidden=!['concordance','sentences'].includes(tool);$('ctContextField').hidden=tool!=='concordance';$('ctRun').textContent=['sentences','concordance'].includes(tool)?'Search corpus':'Run corpus tool';$('ctWindowField').hidden=tool!=='collocates';$('ctSizeField').hidden=tool!=='clusters';$('ctMinFrequencyField').hidden=!['collocates','clusters'].includes(tool);$('ctReferenceField').hidden=tool!=='keywords'}
$('ctTool').addEventListener('change',ctControls);
let temporaryCorpusDocuments=null;
$('corpus').addEventListener('input',()=>{temporaryCorpusDocuments=null;});
function activeCorpusDocuments(){const text=$('corpus').value;if(temporaryCorpusDocuments&&temporaryCorpusDocuments.map(d=>d.text).join('\n\n')===text)return temporaryCorpusDocuments.map(d=>({...d}));if(editingCorpus?.corpus.kind==='single'&&editingCorpus.documents.map(d=>d.text).join('\n\n')===text)return editingCorpus.documents.map(d=>({name:d.name,text:d.text}));return [{name:'Current text',text}]}
function ctTable(headers,rows){const table=element('table'),thead=element('thead'),header=element('tr');for(const h of headers)header.append(element('th',h));thead.append(header);const body=element('tbody');for(const cells of rows){const tr=element('tr');for(const cell of cells){const td=element('td');if(cell instanceof Node)td.append(cell);else td.textContent=String(cell);tr.append(td)}body.append(tr)}table.append(thead,body);return table}
function ctShowFile(index){const d=ctDocuments[index];if(!d)return;$('ctFileName').textContent=`File view · ${d.name}`;$('ctFileText').textContent=d.text;$('ctFilePanel').hidden=false;$('ctFilePanel').scrollIntoView({behavior:'smooth',block:'nearest'})}
function ctDrawPlot(plots){const box=$('ctPlot');box.replaceChildren();if(!plots.length)return;const title=element('p','Concordance plot · each mark shows a match position within its file.');box.append(title);const svg=svgEl('svg',{viewBox:`0 0 640 ${Math.max(45,plots.length*26+10)}`,role:'img','aria-label':'Match positions by file',class:'concordance-plot'});plots.forEach((f,i)=>{const y=i*26+18;draw(svg,'text',{x:0,y:y+4},`${f.name.slice(0,20)} (${f.total})`);draw(svg,'line',{x1:210,y1:y,x2:620,y2:y,stroke:'#778b7b','stroke-width':2});for(const x of f.positions)draw(svg,'line',{x1:210+x*410,y1:y-8,x2:210+x*410,y2:y+8,stroke:'#9ce3ae','stroke-width':2})});box.append(svg);if(plots.some(f=>f.truncated))box.append(element('p','Plot shows the first 200 matches per file.','fine'))}
function runCorpusTool(){return run(async()=>{ctCsv=null;$('ctExport').disabled=true;$('ctResults').replaceChildren();$('ctPlot').replaceChildren();$('ctFilePanel').hidden=true;$('ctPager').hidden=true;ctDocuments=activeCorpusDocuments();const tool=$('ctTool').value;const payload={...input(),text:'',tool,documents:ctDocuments,page_start:ctOffset,query:$('ctQuery').value,search_mode:$('ctMode').value,context_chars:Number($('ctContext').value),case_sensitive:$('ctCase').checked,whole_word:$('ctWhole').checked,node:$('ctQuery').value,window_left:Number($('ctWindow').value),window_right:Number($('ctWindowRight').value),size:Number($('ctSize').value),cluster_position:$('ctClusterPosition').value,min_frequency:Number($('ctMinFrequency').value),collocate_sort:$('ctAssociationSort').value,direction:$('ctDirection').value,statistic:$('ctStatistic').value,min_target:Number($('ctMinTarget').value)};if(tool==='keywords'){const fs=[...$('ctReference').files];if(!fs.length)throw Error('Choose one or more reference .txt files.');let texts=[];for(const f of fs){if(f.size>8000000)throw Error('A reference file is too large.');texts.push(new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer()))}payload.reference=texts.join('\n\n')}if(tool==='sentences'){status('Searching corpus…');const data=await api('/api/search',{...input(),query:payload.query,search_mode:payload.search_mode,case_sensitive:payload.case_sensitive,whole_word:payload.whole_word});const rows=data.passages.map(r=>{const p=element('p',null,'search-result');for(const part of r.parts)p.append(part.matched?element('mark',part.text):document.createTextNode(part.text));return p});$('ctResults').replaceChildren(...rows);$('ctInfo').textContent=`${count(data.total)} occurrences${data.truncated?' · showing first 200':''}${data.sentence_truncated?' · last sentence shortened':''}`;ctCsv=[['Sentence'],...data.passages.map(r=>[r.parts.map(part=>part.text).join('')])];$('ctExport').disabled=ctCsv.length<2;status('Corpus search complete.');return}status('Running corpus tool…');const actualPayload=tool==='concordance'&&ctPinned?{...ctPinned,page_start:ctOffset}:payload;if(tool==='concordance'){ctPinned={...actualPayload,page_start:0};ctDocuments=actualPayload.documents;}const data=await api('/api/corpus-tools',actualPayload);let headers,rows;
if(tool==='concordance'){ctTotal=data.total;headers=['File','Left context','Hit','Right context',...ctColumns];ctCsv=[headers];rows=data.rows.map(r=>{const open=element('button',r.file);open.addEventListener('click',async()=>{if(r.document_id&&actualPayload.corpus_group){try{const d=await callLib('/api/library/whole/document',{corpus_group:actualPayload.corpus_group,document_id:r.document_id});$('ctFileName').textContent=`File view · ${d.name}`;$('ctFileText').textContent=d.text;$('ctFilePanel').hidden=false;}catch(e){status(e.message,true)}}else ctShowFile(r.file_index)});const key=JSON.stringify([r.file_index,r.offset,r.match]),annotation=ctAnnotations.get(key)||{};const record=[r.file,r.left,r.match,r.right,...ctColumns.map(name=>annotation[name]||'')];ctCsv.push(record);const cells=ctColumns.map((name,i)=>{const box=element('textarea');box.rows=2;box.maxLength=3000;box.value=annotation[name]||'';box.setAttribute('aria-label',`${name} for ${r.match} in ${r.file}`);box.addEventListener('input',()=>{annotation[name]=box.value;record[4+i]=box.value;if(Object.values(annotation).some(Boolean))ctAnnotations.set(key,annotation);else ctAnnotations.delete(key)});return box});return [open,r.left,element('mark',r.match),r.right,...cells]});ctDrawPlot(data.plots);$('ctInfo').textContent=`${count(data.total)} matches in ${data.document_count??ctDocuments.length} file(s). ${data.plots_limited?'Plot limited to first 100 matching files. ':''}All hits are available across pages. Save your table after editing.`;$('ctPager').hidden=false;$('ctPrev').disabled=ctOffset===0;$('ctNext').disabled=!data.truncated;$('ctPage').textContent=data.total?`${count(ctOffset+1)}–${count(ctOffset+data.rows.length)} of ${count(data.total)}`:'No matches';ctUpdateColumns()}
else if(tool==='keywords'){headers=['Word','Target count','Reference count','Target / million','Reference / million',data.statistic==='chi_squared'?'Signed chi-squared':'Signed log-likelihood'];rows=data.rows.map(r=>[r.word,r.target,r.reference,fmt(r.target_per_million,1),fmt(r.reference_per_million,1),fmt(r.score,2)]);ctCsv=[headers,...rows];$('ctInfo').textContent=`${count(data.target_tokens)} target and ${count(data.reference_tokens)} reference tokens. Positive scores indicate relative overuse; no multiple-testing adjustment. Showing up to 200.`}
else {headers=tool==='clusters'?['Cluster','Frequency','Files']:['Collocate','Frequency','Left','Right','Files','Node tokens','Collocate tokens','Token ratio','Token logDice','Node slots','Collocate slots','All slots','Event Dice','Event logDice','Event PMI','Repeated marginal warning'];rows=data.rows.map(r=>tool==='clusters'?[r.text,r.count,r.files]:[r.text,r.count,r.left,r.right,r.files,r.node_frequency,r.collocate_frequency,r.dice,r.logdice,r.node_events,r.collocate_events,r.events,r.event_dice,r.event_logdice,r.pmi,r.overlapping_marginals]);ctCsv=[headers,...rows];$('ctInfo').textContent=`${count(data.occurrences)} occurrences of ${data.node} · ${count(data.total_types)} distinct ${tool}. Within sentence boundaries; showing up to 200.`+(tool==='collocates'?' '+data.association_method:'')}
$('ctResults').replaceChildren(ctTable(headers,rows));$('ctExport').disabled=ctCsv.length<2;status('Corpus tool complete.')})}
$('ctRun').addEventListener('click',()=>{if(ctAnnotations.size&&!window.confirm('Start a new search? Save your current table first if you want to keep its annotations.'))return;ctOffset=0;ctPinned=null;ctTableId=null;ctAnnotations.clear();runCorpusTool()});
$('ctPrev').addEventListener('click',()=>{ctOffset=Math.max(0,ctOffset-200);runCorpusTool()});
$('ctNext').addEventListener('click',()=>{ctOffset+=200;runCorpusTool()});
function ctCsvEscape(value){const text=String(value),number=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text),safe=/^[=+\-@\t\r]/.test(text)&&!number?"'"+text:text;return '"'+safe.replace(/"/g,'""')+'"';}
$('ctExport').addEventListener('click',()=>{if(!ctCsv)return;download('langlab-corpus-tool.csv',ctCsv.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8')});
for(const id of ['corpus','language','mode','fold','stripHeaders'])$(id).addEventListener('input',()=>{ctCsv=null;$('ctExport').disabled=true;$('ctResults').replaceChildren();$('ctPlot').replaceChildren();$('ctFilePanel').hidden=true;$('ctPager').hidden=true;$('ctInfo').textContent='Corpus changed. The previous results table remains available to save; run a new search for this text.'});
ctControls();
$('logout').addEventListener('click',()=>{ctAnnotations.clear();ctPinned=null;ctTableId=null;ctDocuments=[];ctCsv=null;$('ctSavedTables').replaceChildren();$('ctColumnSummary').replaceChildren();$('ctExport').disabled=true;$('ctResults').replaceChildren();});

for(const id of ['ctTool','ctQuery','ctMode','ctContext','ctCase','ctWhole','ctWindow','ctWindowRight','ctAssociationSort','ctSize','ctClusterPosition','ctMinFrequency','ctReference','ctDirection','ctStatistic','ctMinTarget'])$(id).addEventListener('change',()=>{ctCsv=null;$('ctExport').disabled=true;$('ctResults').replaceChildren();$('ctPlot').replaceChildren();$('ctFilePanel').hidden=true;$('ctPager').hidden=true;ctOffset=0;$('ctInfo').textContent='Options changed. Run the tool again.'});

function ctUpdateColumns(){const select=$('ctAnalysisColumn'),previous=select.value;select.replaceChildren(...ctColumns.map(name=>new Option(name,name)));if(ctColumns.includes(previous))select.value=previous;}
async function ctRefreshSaved(){
 const select=$('ctSavedTables');select.replaceChildren();if(!account){$('ctTableStatus').textContent='Sign in to save or open tables.';return;}
 const result=await callLib('/api/library/concordances/list');select.replaceChildren(...result.tables.map(t=>new Option(t.name,String(t.id))));
}
$('ctTableTools').querySelector('details').addEventListener('toggle',event=>{if(event.target.open)ctRefreshSaved().catch(error=>{$('ctTableStatus').textContent=error.message;});});
$('ctAddColumn').addEventListener('click',()=>{
 const name=$('ctColumnName').value.trim();if(!name||name.length>80||ctColumns.includes(name)||['File','Left context','Hit','Right context','__proto__','constructor','prototype'].includes(name)){$('ctTableStatus').textContent='Enter a new, unique column name.';return;}
 ctColumns.push(name);$('ctColumnName').value='';ctUpdateColumns();if(ctPinned)runCorpusTool();
});
$('ctSaveTable').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before saving a table.');if(!ctPinned)throw Error('Run a concordance search first.');
 const data={version:1,payload:ctPinned,columns:ctColumns,annotations:Object.fromEntries(ctAnnotations)};
 const result=await callLib('/api/library/concordances/save',{id:ctTableId,name:$('ctTableName').value,data});ctTableId=result.id;await ctRefreshSaved();$('ctSavedTables').value=String(result.id);$('ctTableStatus').textContent='Table saved. Save again after making changes.';
},message=>{$('ctTableStatus').textContent=message;}));
$('ctLoadTable').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before opening a table.');if(!$('ctSavedTables').value)throw Error('Choose a saved table.');
 if(ctAnnotations.size&&!window.confirm('Replace the current results table? Save any changes you want to keep first.'))return;
 const saved=await callLib('/api/library/concordances/get',{id:Number($('ctSavedTables').value)}),data=saved.data;
 ctTableId=saved.id;ctPinned=data.payload;ctColumns=data.columns;ctAnnotations=new Map(Object.entries(data.annotations));ctOffset=0;
 $('ctTool').value='concordance';ctControls();$('ctQuery').value=ctPinned.query;$('ctMode').value=ctPinned.search_mode;$('ctContext').value=ctPinned.context_chars;$('ctCase').checked=ctPinned.case_sensitive;$('ctWhole').checked=ctPinned.whole_word;$('ctTableName').value=saved.name;ctUpdateColumns();
 $('ctTableStatus').textContent='Opened saved search and annotations. The table uses the saved text snapshot.';await runCorpusTool();
},message=>{$('ctTableStatus').textContent=message;}));
$('ctAnalyseColumn').addEventListener('click',()=>{
 if(!ctPinned){$('ctTableStatus').textContent='Run or open a concordance first.';return;}
 const name=$('ctAnalysisColumn').value,values=[...ctAnnotations.values()].map(item=>(item[name]||'').trim()).filter(Boolean),counts=new Map();
 for(const value of values)counts.set(value,(counts.get(value)||0)+1);
 const rows=[...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([value,n])=>[value,count(n)]);
 const container=$('ctColumnSummary');container.replaceChildren(element('p',`${count(values.length)} filled; ${count(Math.max(0,ctTotal-values.length))} blank. Counts describe the saved and current annotations, not statistical inference.`));
 if(rows.length)container.append(ctTable(['Value','Count'],rows));
 const numbers=values.filter(value=>/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value)).map(Number).filter(Number.isFinite);
 if(numbers.length){const mean=numbers.reduce((a,b)=>a+b,0)/numbers.length,range=numbers.reduce((r,n)=>[Math.min(r[0],n),Math.max(r[1],n)],[Infinity,-Infinity]);container.append(element('p',`Numeric values: ${count(numbers.length)} · mean ${fmt(mean,3)} · minimum ${fmt(range[0],3)} · maximum ${fmt(range[1],3)}. Non-numeric cells: ${count(values.length-numbers.length)}.`));}
});
async function exportConcordance(format){
 if(!ctPinned)throw Error('Run or open a concordance first.');
 const payload={...ctPinned},annotations=new Map([...ctAnnotations].map(([key,value])=>[key,{...value}])),columns=[...ctColumns],records=[['File','Left context','Hit','Right context',...columns]];
 let offset=0;
 while(true){$('ctTableStatus').textContent=`Preparing export: ${count(offset)} hits…`;const page=await api('/api/corpus-tools',{...payload,page_start:offset});
  for(const row of page.rows){const key=JSON.stringify([row.file_index,row.offset,row.match]),annotation=annotations.get(key)||{};records.push([row.file,row.left,row.match,row.right,...columns.map(name=>annotation[name]||'')]);}
  offset+=page.rows.length;if(!page.truncated)break;if(!page.rows.length)throw Error('Could not complete the export.');
 }
 if(format==='xlsx') await exportWorkbook('langlab-concordance.xlsx', records, [['Analysis','Concordance'],['Exported',new Date().toISOString()],['Query',payload.query],['Search mode',payload.search_mode],['Context characters',payload.context_chars],['Case sensitive',String(payload.case_sensitive)],['Whole word',String(payload.whole_word)],['Documents',payload.documents.length],['Matches',offset]]);
 else download('langlab-concordance.csv',records.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8');$('ctTableStatus').textContent=`Exported ${count(offset)} hits.`;
}
$('ctExportAll').addEventListener('click',()=>run(()=>exportConcordance('csv')));
$('ctExportXlsx').addEventListener('click',()=>run(()=>exportConcordance('xlsx')));
ctUpdateColumns();

async function readLearnerFiles(){
 const files=[...$('learnerFiles').files];if(!files.length)throw Error('Choose one or more text files first.');
 if(files.length>1000)throw Error('Choose at most 1,000 files.');
 if(files.reduce((sum,file)=>sum+file.size,0)>8000000)throw Error('The selected files exceed 8 MB in total.');
 const names=new Set(),docs=[];for(const file of files){if(names.has(file.name))throw Error(`File names must be unique: ${file.name}`);names.add(file.name);let text;try{text=decodeCorpusText(await file.arrayBuffer(),$('learnerEncoding').value).text;}catch(error){throw Error(`${file.name}: ${error.message}`);}docs.push({name:file.name,text});}return docs;
}
$('learnerOpenCorpus').addEventListener('click',()=>run(async()=>{
 const revision=learnerRevision,docs=await readLearnerFiles(),text=docs.map(d=>d.text).join('\n\n');
 if(revision!==learnerRevision)throw Error('File selection changed. Try again.');
 if(!text.trim())throw Error('The selected files contain no text.');
 if(text.length>2000000)throw Error('The selected files exceed the 2 million character corpus limit.');
 if(!allowDocumentSwitch())return;
 if($('corpus').value.trim()&&$('corpus').value!==text&&!window.confirm('Replace the current working text with the selected files? Save any changes you want to keep first.'))return;
 const detected=detectCorpusLanguage(text);const result=await api('/api/analyse',{...input(),text,language:detected.code});
 closeEditor();$('corpus').value=text;$('corpus').dispatchEvent(new Event('input'));workingCorpusName=docs.length===1?docs[0].name:`${docs.length} selected files`;temporaryCorpusDocuments=docs;$('savedCorpora').selectedIndex=-1;lastOpenedCorpusChoice='';applyLanguageDetection(text);selectCurrentScientificCorpus();refreshActiveCorpus();showReport(result);
 $('workbenchTool').value='Corpus results';$('workbenchTool').dispatchEvent(new Event('change'));
 status(`Opened and analysed ${docs.length} file(s). This working corpus is not saved.`);
}));
let learnerResult=null,learnerRevision=0;
function clearLearner(){learnerRevision++;learnerResult=null;$('learnerExport').disabled=true;$('learnerResults').replaceChildren();$('learnerInfo').textContent='Run the analysis for the current corpus and settings.';}
for(const id of ['corpus','language','mode','fold','stripHeaders','learnerWord','learnerFiles','learnerEncoding'])$(id).addEventListener('input',clearLearner);
$('learnerRun').addEventListener('click',()=>run(async()=>{
 clearLearner();const revision=learnerRevision;$('learnerInfo').textContent='Analysing documents…';
 try{
  const files=[...$('learnerFiles').files];const docs=files.length?await readLearnerFiles():activeCorpusDocuments();
  if(revision!==learnerRevision)return;
  const sourceLanguage=files.length?detectCorpusLanguage(docs.map(doc=>doc.text).join('\n\n')).code:$('language').value;
  const result=await api('/api/learner',{...input(),text:'',language:sourceLanguage,documents:docs,word:$('learnerWord').value});
  if(revision!==learnerRevision)return;
  const headers=['File','Tokens','Word types','Type–token ratio'];
  if(result.word)headers.push(`“${result.word}” count`,'Per 1,000 tokens');
  const rows=result.rows.map(row=>{const cells=[row.file,count(row.tokens),count(row.types),fmt(row.ttr,4)];if(result.word)cells.push(count(row.word_count),fmt(row.per_thousand,2));return cells});
  $('learnerResults').replaceChildren(ctTable(headers,rows));
  $('learnerInfo').textContent=`${count(result.rows.length)} documents · language: ${displayLanguage(result.language)} · ${result.tokenisation} tokenisation${result.skipped.length?` · ${count(result.skipped.length)} empty documents skipped`:''}.`;
  learnerResult=result;$('learnerExport').disabled=false;status('Learner corpus analysis complete.');
 }catch(error){if(revision===learnerRevision)$('learnerInfo').textContent=error.message;throw error;}
}));
$('learnerExport').addEventListener('click',()=>{
 if(!learnerResult)return;
 const rows=[['File','Tokens','Word types','Type-token ratio','Word','Word count','Per 1000 tokens','Document SHA-256','Language','Tokenisation','Casefold','Ignore corpus headers'],...learnerResult.rows.map(row=>[row.file,row.tokens,row.types,row.ttr,learnerResult.word,row.word_count==null?'':row.word_count,row.per_thousand==null?'':row.per_thousand,row.sha256,learnerResult.language,learnerResult.tokenisation,learnerResult.casefold,learnerResult.ignore_corpus_headers])];
 download('langlab-learner-documents.csv',rows.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8');
});
$('logout').addEventListener('click',clearLearner);

async function exportWorkbook(filename, rows, methods){
 const response=await fetch('/api/export-xlsx',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sheets:[{name:'Results',rows},{name:'Methods',rows:methods}]})});
 if(!response.ok){const error=await response.json();throw Error(error.error||'Excel export failed.');}
 const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$('learnerXlsx').addEventListener('click',()=>run(async()=>{
 if(!learnerResult)throw Error('Run learner corpus analysis first.');
 const r=learnerResult, rows=[['File','Tokens','Word types','Type-token ratio','Word','Word count','Per 1000 tokens','Document SHA-256'],...r.rows.map(x=>[x.file,x.tokens,x.types,x.ttr,r.word,x.word_count,x.per_thousand,x.sha256])];
 await exportWorkbook('langlab-learner-documents.xlsx',rows,[['Analysis','Learner corpus documents'],['Exported',new Date().toISOString()],['Language',r.language],['Tokenisation',r.tokenisation],['Casefold',String(r.casefold)],['Ignore corpus headers',String(r.ignore_corpus_headers)],['Word',r.word],['Empty documents skipped',r.skipped.length]]);
 $('learnerInfo').textContent='Excel workbook exported. It contains document results and analysis settings.';
}));

let learnerGroupResult=null,learnerGroupRevision=0;
function clearLearnerGroups(){learnerGroupRevision++;learnerGroupResult=null;$('learnerGroupExport').disabled=true;$('learnerGroupResults').replaceChildren();$('learnerGroupInfo').textContent='Run document analysis, select metadata and compare groups.';}
for(const id of ['corpus','language','mode','fold','stripHeaders','learnerWord','learnerFiles','learnerEncoding','learnerMetadata','learnerGroupColumn'])$(id).addEventListener('input',clearLearnerGroups);
$('learnerRun').addEventListener('click',clearLearnerGroups);
$('logout').addEventListener('click',clearLearnerGroups);
$('learnerGroupRun').addEventListener('click',()=>run(async()=>{
 clearLearnerGroups();const revision=learnerGroupRevision;
 if(!learnerResult)throw Error('Run learner corpus analysis first.');
 const file=$('learnerMetadata').files[0],column=$('learnerGroupColumn').value.trim();
 if(!file)throw Error('Choose a metadata CSV.');if(file.size>2000000)throw Error('Metadata CSV exceeds 2 MB.');
 const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
 const result=await api('/api/learner/groups',{metadata:text,column,rows:learnerResult.rows});if(revision!==learnerGroupRevision)return;
 const headers=['Group','Documents','Tokens'];if(learnerResult.word)headers.push('Word count','Per 1,000 tokens');
 const rows=result.groups.map(item=>{const cells=[item.group,count(item.documents),count(item.tokens)];if(learnerResult.word)cells.push(count(item.word_count),fmt(item.per_thousand,2));return cells});
 $('learnerGroupResults').replaceChildren(ctTable(headers,rows));
 const describe=(title,items)=>`${title}: ${items.length}${items.length?' ('+items.join(', ')+')':''}`;
 $('learnerGroupInfo').textContent=[`${result.groups.length} groups`,describe('Unmatched documents',result.unmatched),describe('Missing group values',result.missing_group),describe('Unused metadata rows',result.unused_metadata)].join(' · ');
 learnerGroupResult={...result,word:learnerResult.word,language:learnerResult.language,tokenisation:learnerResult.tokenisation,casefold:learnerResult.casefold,ignore_corpus_headers:learnerResult.ignore_corpus_headers};$('learnerGroupExport').disabled=!result.groups.length;
}));
$('learnerGroupExport').addEventListener('click',()=>{
 if(!learnerGroupResult)return;const r=learnerGroupResult;
 const rows=[['Group column','Group','Documents','Tokens','Word','Word count','Per 1000 tokens','Language','Tokenisation','Casefold','Ignore corpus headers'],...r.groups.map(x=>[r.column,x.group,x.documents,x.tokens,r.word,x.word_count==null?'':x.word_count,x.per_thousand==null?'':x.per_thousand,r.language,r.tokenisation,r.casefold,r.ignore_corpus_headers])];
 download('langlab-learner-groups.csv',rows.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8');
});
