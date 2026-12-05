'use strict';
let corpusComparisonResult = null;
let corpusComparisonRevision = 0;
function comparisonOptions() {
    const source = $('scientificCorpus');
    for (const id of ['comparisonCorpusA', 'comparisonCorpusB']) {
        const select = $(id), previous = select.value;
        select.replaceChildren(...[...source.options].filter(option => !option.disabled && !option.parentElement.hidden)
            .map(option => new Option(option.textContent, option.value)));
        if ([...select.options].some(option => option.value === previous)) select.value = previous;
        else if (id === 'comparisonCorpusB' && select.options.length > 1) select.selectedIndex = 1;
    }
}
comparisonOptions();
new MutationObserver(comparisonOptions).observe($('scientificSaved'), {childList:true, attributes:true});
function clearCorpusComparison() {
    corpusComparisonRevision++;
    corpusComparisonResult = null;
    $('exportCorpusComparison').disabled = true;
    $('saveCorpusComparison').disabled = true;
    $('corpusComparisonResults').replaceChildren();
    $('corpusComparisonInfo').textContent = 'Selection changed. Run the comparison.';
}
for (const id of ['comparisonCorpusA','comparisonCorpusB','comparisonMatchSize','corpus','language','mode','fold','stripHeaders']) $(id).addEventListener('input', clearCorpusComparison);
function renderCorpusComparison(result) {
    const [a,b] = result.corpora;
    const rows = [
        ['Language',a.provenance.language,b.provenance.language],
        ['Tokenisation',a.provenance.tokenisation,b.provenance.tokenisation],
        ['Case folded',a.provenance.casefold?'Yes':'No',b.provenance.casefold?'Yes':'No'],
        ['Words',count(a.tokens),count(b.tokens)], ['Word types',count(a.types),count(b.types)],
        ['Sentences or lines',count(a.sentences),count(b.sentences)],
        ['Type–token ratio',fmt(a.ttr,4),fmt(b.ttr,4)], ['Word entropy · bits/token',fmt(a.entropy,4),fmt(b.entropy,4)],
        ['Words used once',count(a.hapax),count(b.hapax)],
    ];
    if(a.sample && b.sample) rows.push(['Sampled tokens',count(a.sample.tokens),count(b.sample.tokens)],['Sampled types',count(a.sample.types),count(b.sample.types)],['Sampled type–token ratio',fmt(a.sample.ttr,4),fmt(b.sample.ttr,4)],['Sampled word entropy · bits/token',fmt(a.sample.entropy,4),fmt(b.sample.entropy,4)]);
    $('corpusComparisonResults').replaceChildren(ctTable(['Measure',a.name,b.name], rows));
    $('corpusComparisonInfo').textContent = 'Results describe these texts. Corpus size, genre, language and tokenisation affect comparisons.'+(a.sample?' Samples use random token positions, seed 42, without replacement; genre and sentence structure are not controlled.':'');
    corpusComparisonResult = result; $('exportCorpusComparison').disabled = false; $('saveCorpusComparison').disabled = !account;
}
$('compareCorpora').addEventListener('click', () => run(async () => {
    clearCorpusComparison();
    const revision = corpusComparisonRevision;
    $('corpusComparisonInfo').textContent = 'Comparing corpora…';
    try {
        const settings = input();
        const selections = ['comparisonCorpusA','comparisonCorpusB'].map(id => $(id));
        const corpora = await Promise.all(selections.map(async select => ({...await scientificInput(settings, select.value), name: select.selectedOptions[0].textContent})));
        const result = await api('/api/compare-corpora', {corpora,match_size:$('comparisonMatchSize').checked});
        if (revision !== corpusComparisonRevision) return;
        renderCorpusComparison(result);
    } catch (error) { if (revision === corpusComparisonRevision) $('corpusComparisonInfo').textContent = error.message; throw error; }
}));
$('exportCorpusComparison').addEventListener('click', () => {
    if (corpusComparisonResult) download('langlab-corpus-comparison.json', JSON.stringify(corpusComparisonResult,null,2), 'application/json');
});

async function refreshSavedComparisons() {
 const select=$('savedComparisons');select.replaceChildren();
 if(!account){$('savedComparisonStatus').textContent='Sign in to save comparisons.';return;}
 const data=await callLib('/api/library/comparisons/list');
 select.replaceChildren(...data.comparisons.map(item=>new Option(`${item.name} · ${item.created}`,String(item.id))));
 $('savedComparisonStatus').textContent=data.comparisons.length?`${data.comparisons.length} saved comparisons.`:'No saved comparisons yet.';
 $('saveCorpusComparison').disabled=!corpusComparisonResult;
}
$('savedComparisonsPanel').addEventListener('toggle',()=>{if($('savedComparisonsPanel').open)refreshSavedComparisons().catch(error=>{$('savedComparisonStatus').textContent=error.message;});});
$('saveCorpusComparison').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before saving.');
 const result=await callLib('/api/library/comparisons/save',{name:$('savedComparisonName').value,result:corpusComparisonResult});
 await refreshSavedComparisons();$('savedComparisons').value=String(result.id);$('savedComparisonStatus').textContent='Comparison saved.';
},text=>{$('savedComparisonStatus').textContent=text;}));
$('loadCorpusComparison').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before opening a saved comparison.');
 if(!$('savedComparisons').value)throw Error('Choose a saved comparison.');
 const saved=await callLib('/api/library/comparisons/get',{id:Number($('savedComparisons').value)});
 renderCorpusComparison(saved.result);$('savedComparisonName').value=saved.name;$('savedComparisonStatus').textContent=`Opened saved comparison from ${saved.created}.`;
},text=>{$('savedComparisonStatus').textContent=text;}));
$('logout').addEventListener('click',()=>{clearCorpusComparison();$('savedComparisonName').value='';$('savedComparisons').replaceChildren();$('savedComparisonStatus').textContent='Sign in to save comparisons.';});

let reviewedSession=null;
async function refreshResearchSessions(){
 const select=$('researchSessions');select.replaceChildren();
 if(!account){$('researchSessionStatus').textContent='Sign in to save or review sessions.';return;}
 const data=await callLib('/api/library/sessions/list');
 select.replaceChildren(...data.sessions.map(item=>new Option(`${item.name} · ${item.created}`,String(item.id))));
 $('researchSessionStatus').textContent=data.sessions.length?`${data.sessions.length} saved sessions.`:'No saved sessions yet.';
}
$('researchSessionPanel').addEventListener('toggle',()=>{if($('researchSessionPanel').open)refreshResearchSessions().catch(error=>{$('researchSessionStatus').textContent=error.message;});});
$('saveResearchSession').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before saving.');
 if(!report)throw Error('Analyse a corpus before saving.');
 const savedModel=model?{...model}:null;if(savedModel)delete savedModel.model_id;
 const snapshot={version:1,input:input(),analysis:report,model:savedModel,comparison,advanced:advResult,notes:$('researchSessionNotes').value};
 const result=await callLib('/api/library/sessions/save',{name:$('researchSessionName').value,snapshot});
 let message='Session saved.';
 if(model && model.parameters.source!=='gensim-data'){
  try {await callLib('/api/library/sessions/model/save',{id:result.id,model_id:model.model_id});message='Session and trained model saved.';}
  catch(error){message=`Session saved, but model was not saved: ${error.message}`;}
 } else if(model) message='Session saved. The pretrained model will be reloaded from the local cache or downloaded when restored.';
 await refreshResearchSessions();$('researchSessions').value=String(result.id);$('researchSessionStatus').textContent=message;
},text=>{$('researchSessionStatus').textContent=text;}));
$('openResearchSession').addEventListener('click',()=>libRun(async()=>{
 if(!account)throw Error('Sign in before reviewing a session.');
 if(!$('researchSessions').value)throw Error('Choose a saved session.');
 const saved=await callLib('/api/library/sessions/get',{id:Number($('researchSessions').value)}),s=saved.snapshot;
 reviewedSession={...saved,id:Number($('researchSessions').value)};
 const container=$('researchSessionReview');container.replaceChildren();
 container.append(element('h3',saved.name),element('p',`Saved ${saved.created}. ${count(s.analysis.tokens)} tokens; ${count(s.analysis.types)} word types. Language: ${s.analysis.provenance.language}.`));
 if(s.comparison)container.append(element('p',`Saved comparison: ${s.comparison.a} / ${s.comparison.b}; cosine similarity ${fmt(s.comparison.similarity,4)}.`));
 if(s.advanced)container.append(element('p',`Saved grammatical analysis: ${s.advanced.tool}; ${count(s.advanced.total_rows)} results. Full results are in the download.`));
 container.append(element('p',s.notes?`Notes: ${s.notes}`:'No notes.'),element('p','The full text, settings and results are in the downloadable snapshot. The current workspace has not been replaced.'));
 $('exportResearchSession').disabled=false;$('restoreResearchSession').disabled=false;$('researchSessionStatus').textContent='Saved session opened for review.';
},text=>{$('researchSessionStatus').textContent=text;}));
$('restoreResearchSession').addEventListener('click',()=>run(async()=>{
 if(!reviewedSession)throw Error('Choose a saved session first.');
 if(typeof allowDocumentSwitch==='function' && !allowDocumentSwitch())return;
 if(!window.confirm('Replace the current workspace text and analysis with this saved session? Save any unsaved text first.'))return;
 const s=reviewedSession.snapshot, p=s.input, parameters=s.model && s.model.parameters;
 if(!p || typeof p.text!=='string')throw Error('This saved session has no valid corpus text.');
 closeEditor();$('learnerFiles').value='';$('corpus').value=p.text;$('corpus').dispatchEvent(new Event('input'));workingCorpusName=reviewedSession.name;temporaryCorpusDocuments=null;$('savedCorpora').selectedIndex=-1;lastOpenedCorpusChoice='';if(typeof p.language==='string'&&p.language)setCorpusLanguage(p.language,`Language from saved session: ${displayLanguage(p.language)}.`);else applyLanguageDetection(p.text);selectCurrentScientificCorpus();refreshActiveCorpus();$('mode').value=p.mode;$('fold').checked=p.fold;$('stripHeaders').checked=p.strip_headers;
 if(parameters && parameters.source!=='gensim-data')for(const key of ['algorithm','dimensions','window','min_count','epochs','seed','runs'])if(parameters[key]!=null)$(key).value=parameters[key];
 invalidate();showReport(await api('/api/analyse',input()));
 $('researchSessionName').value=reviewedSession.name;$('researchSessionNotes').value=s.notes||'';
 let message='Text and settings restored.';
 if(s.model){
  try {
   if(parameters && parameters.source==='gensim-data')model=await api('/api/pretrained',{...input(),model_name:parameters.model_name});
   else model=await callLib('/api/library/sessions/model/load',{id:reviewedSession.id});
   $('modelInfo').textContent=`Restored model · ${count(model.vocabulary)} words · ${model.parameters.dimensions} dimensions`;
   projection(model.projection);warnings(model.warnings);provenance();toggle();
   message+=' Model restored; enter words to compare.';
  } catch(error){message+=` Model not restored: ${error.message}`;}
 }
 $('researchSessionStatus').textContent=message;
 status('Saved text restored and analysed.');
}));
$('exportResearchSession').addEventListener('click',()=>{if(reviewedSession)download('langlab-session.json',JSON.stringify(reviewedSession,null,2),'application/json');});
$('logout').addEventListener('click',()=>{reviewedSession=null;$('researchSessions').replaceChildren();$('researchSessionReview').replaceChildren();$('researchSessionNotes').value='';$('researchSessionName').value='';$('exportResearchSession').disabled=true;$('restoreResearchSession').disabled=true;$('researchSessionStatus').textContent='Sign in to save or review sessions.';});

// Search providers open only after the user chooses one.
for(const [id,base] of [['questionScholar','https://scholar.google.com/scholar?q='],['questionCrossref','https://search.crossref.org/?q=']]) $(id).addEventListener('click',()=>{
 const question=$('researchQuestion').value.trim();if(!question){$('questionStatus').textContent='Enter a research question first.';return;}
 window.open(base+encodeURIComponent(question),'_blank','noopener,noreferrer');
});
$('questionToNotes').addEventListener('click',()=>{
 const question=$('researchQuestion').value.trim(),notes=$('researchSessionNotes');if(!question){$('questionStatus').textContent='Enter a research question first.';return;}
 const addition='Research question: '+question;if(notes.value.length+addition.length+2>notes.maxLength){$('questionStatus').textContent='Not enough space in session notes.';return;}
 notes.value+=(notes.value?'\n\n':'')+addition;$('researchSessionPanel').open=true;$('questionStatus').textContent='Added to session notes. Sign in and save the session to keep it.';
});
$('questionFindArticles').addEventListener('click',()=>run(async()=>{
 const question=$('researchQuestion').value.trim(),box=$('questionResults');if(!question)throw Error('Enter a research question first.');
 box.replaceChildren();$('questionStatus').textContent='Searching Crossref…';
 try{
  const data=await api('/api/literature/search',{question});
  if(question!==$('researchQuestion').value.trim()){$('questionStatus').textContent='Question changed; search again.';return;}
  for(const item of data.results){const article=element('div'),link=element('a',item.title);link.href=item.url;link.target='_blank';link.rel='noopener noreferrer';article.append(link,element('p',[item.authors.join(', '),item.year,item.venue,`DOI: ${item.doi}`].filter(Boolean).join(' · '),'fine'));box.append(article);}
  $('questionStatus').textContent=`${data.results.length} article leads from Crossref. Review relevance and access; results are not exhaustive.`;
 }catch(error){$('questionStatus').textContent=error.message;throw error;}
}));
$('researchQuestion').addEventListener('input',()=>{$('questionResults').replaceChildren();});
