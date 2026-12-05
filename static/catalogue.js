'use strict';
let catalogueEntries = [];
let catalogueLoaded = false;
let catalogueLoading = false;
const catalogueMessage = text => { $('catalogueStatus').textContent = text; };
function catalogueLink(label, url) {
    const link = element('a', label); link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer'; return link;
}
function showCatalogueSource(source) {
    $('corpusSource').hidden = !source;
    const box = $('corpusSourceDetails'); box.replaceChildren();
    if (!source) return;
    box.append(element('p', 'Original import metadata. Edits and appended files may differ from the original source.','fine'),
        catalogueLink('Official source', source.source), element('p', `${source.licence} · ${source.version} · ${source.split}`));
    if (source.terms) box.append(catalogueLink('Release licence',source.terms),element('p',''),catalogueLink('Citation and attribution',source.attribution));
    if (source.dataset === 'wikimedia/wikipedia') {
        const articles = element('ul');
        for (const article of source.documents) {
            const item = element('li');
            item.append(catalogueLink(article.title, article.source));
            articles.append(item);
        }
        const details = element('details');
        details.append(element('summary', 'Original Wikipedia articles'), articles);
        box.append(details);
    }
    const pre = element('pre', JSON.stringify(source, null, 2)); box.append(pre);
    const save = element('button','Export original source metadata'); save.type = 'button';
    save.addEventListener('click',()=>download('langlab-source-metadata.json',JSON.stringify(source,null,2),'application/json')); box.append(save);
}
function catalogueSelection() {
    const source = catalogueEntries.find(e => e.id === $('catalogueChoice').value);
    const box = $('catalogueDetails'); box.replaceChildren();
    $('catalogueAccepted').checked = false;
    $('catalogueImportBox').hidden = !source?.download;
    $('catalogueArticles').hidden = !source?.hf_config;
    $('catalogueImport').textContent = source?.hf_config ? 'Import Wikipedia articles' : source?.format === 'brown' ? 'Download Brown genre' : 'Download test split into library';
    $('catalogueImportHint').textContent = source?.hf_config
        ? 'Each imported article becomes a file in one corpus.'
        : source?.format === 'brown' ? 'The selected Brown genre is saved as separate documents.' : 'The test split is saved as plain text in the selected library folder.';
    $('catalogueManual').hidden = !source || source.access === 'Restricted / online';
    $('catalogueManualAccepted').checked = false;
    for (const id of ['catalogueLocalName','catalogueDatasetURL','catalogueVersion','catalogueLicence','catalogueLanguage','catalogueFiles']) $(id).value = '';
    if (source) $('catalogueLanguage').value=source.language || '';
    if (!source) return;
    box.append(element('p',source.name),element('p',`${source.languages} · ${source.category} · ${source.access}`,'fine'),
        element('p',source.note,'fine'),element('p',source.licence,'fine'),catalogueLink('Official source', source.source));
    if (source.download) {
        box.append(element('p',`Release ${source.version} · ${source.hf_config ? 'article selection' : source.split || 'test split only'}`,'fine'),catalogueLink('Release licence',source.terms),element('p',''),catalogueLink('Attribution / README',source.attribution));
    } else {
        box.append(element('p','If the provider permits downloading and local use, obtain the data and convert a suitably sized extract to UTF-8 .txt. Then create a corpus using the library above.','fine'));
    }
}
function catalogueFilter() {
    const q = $('catalogueSearch').value.toLocaleLowerCase().trim().split(/\s+/u);
    const access = $('catalogueAccess').value;
    const list = catalogueEntries.filter(e => (!access || e.access===access) && q.every(word=>[e.name,e.languages,e.category,e.note].join(' ').toLocaleLowerCase().includes(word)));
    const select = $('catalogueChoice'); const prev = select.value;
    select.replaceChildren(...list.map(e=>new Option(e.name+' · '+e.languages,e.id)));
    if (list.some(e=>e.id===prev)) select.value=prev;
    else if (list.length) select.selectedIndex=0;
    $('catalogueCount').textContent=`${list.length} of ${catalogueEntries.length} catalogue entries (not an exhaustive inventory).`;
    catalogueSelection();
}
async function loadCatalogue(){
    if (!$('cataloguePanel').open || catalogueLoaded || catalogueLoading) return;
    catalogueLoading=true;
    try {
        const response = await fetch('/api/catalogue'); if(!response.ok) throw Error('Could not load catalogue.');
        catalogueEntries=(await response.json()).entries; catalogueLoaded=true; catalogueFilter();
    } catch(error) { catalogueMessage(error.message); }
    finally { catalogueLoading=false; }
}
$('catalogueSearch').value='';
window.addEventListener('pageshow',()=>{$('catalogueSearch').value='';if(catalogueLoaded)catalogueFilter();});
$('cataloguePanel').addEventListener('toggle',loadCatalogue);
loadCatalogue();
$('catalogueSearch').addEventListener('input',catalogueFilter);
$('catalogueAccess').addEventListener('change',catalogueFilter);
$('catalogueChoice').addEventListener('change',catalogueSelection);
$('catalogueImport').addEventListener('click',()=>libRun(async()=>{
    if (!account) { $('accountMenu').open=true; catalogueMessage('Sign in before importing.'); return; }
    if (!$('catalogueAccepted').checked) { catalogueMessage('Review the licence and confirm permitted use.'); return; }
    if (busy) { catalogueMessage('Wait for the current calculation to finish.'); return; }
    if (!canSwitchWorkingCorpus()) return;
    const source=$('catalogueChoice').value;
    const entry = catalogueEntries.find(e => e.id === source);
    const selection = entry?.hf_config ? {
        start_article: $('catalogueStartArticle').valueAsNumber, article_count: $('catalogueArticleCount').valueAsNumber,
    } : {};
    $('catalogueImport').disabled=true;
    try {
        catalogueMessage(entry?.hf_config ? 'Downloading articles…' : 'Downloading the selected test split…');
        const result=await callLib('/api/library/import-catalogue',{source_id:source,accepted:true,folder_id:folderValue('folderSelect'),...selection});
        await refreshLibrary(); $('savedCorpora').value=String(result.id);
        await openSavedCorpus(result.id);
        catalogueMessage('Saved and opened. The language and analyses now use this corpus.');
    } finally { $('catalogueImport').disabled=false; }
},catalogueMessage));

$('catalogueLocalImport').addEventListener('click',()=>libRun(async()=>{
    if (!account) { $('accountMenu').open=true; catalogueMessage('Sign in before importing.'); return; }
    if (!$('catalogueManualAccepted').checked) { catalogueMessage('Confirm permitted use.'); return; }
    if (busy) { catalogueMessage('Wait for the current calculation to finish.'); return; }
    if (!canSwitchWorkingCorpus()) return;
    const source=$('catalogueChoice').value;
    const payload={source_id:source,accepted:true,folder_id:folderValue('folderSelect'),
        name:$('catalogueLocalName').value,dataset_url:$('catalogueDatasetURL').value,version:$('catalogueVersion').value,
        licence:$('catalogueLicence').value,language:$('catalogueLanguage').value,mode:$('catalogueMode').value};
    const selected=[...$('catalogueFiles').files];
    if (selected.reduce((sum,f)=>sum+f.size,0)>8_000_000) throw Error('Combined file size exceeds 8 MB; prepare a smaller extract.');
    $('catalogueLocalImport').disabled=true;
    try {
        payload.documents=await Promise.all(selected.map(async f=>({name:f.name,text:new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())})));
        const result=await callLib('/api/library/import-catalogue-local',payload);
        await refreshLibrary(); $('savedCorpora').value=String(result.id);
        await openSavedCorpus(result.id);
        catalogueMessage('Saved and opened. The language and analyses now use this corpus.');
    } finally { $('catalogueLocalImport').disabled=false; }
},catalogueMessage));

$('remoteCorpusRun').addEventListener('click',()=>libRun(async()=>{
 const output=$('remoteCorpusResults'),message=$('remoteCorpusStatus');output.replaceChildren();if(!account){$('accountMenu').open=true;message.textContent='Sign in to LangLab first.';return;}if(!$('remoteCorpusAccepted').checked){message.textContent='Confirm corpus access first.';return;}const key=$('remoteCorpusKey').value;$('remoteCorpusKey').value='';$('remoteCorpusRun').disabled=true;message.textContent='Querying Sketch Engine…';try{const result=await callLib('/api/library/remote-query',{key,corpus:$('remoteCorpusID').value.trim(),method:$('remoteCorpusMethod').value,term:$('remoteCorpusTerm').value,accepted:true});if(!account)return;message.textContent=`Sketch Engine · ${result.corpus} · ${result.rows?result.rows.length+' rows':'corpus information'}`;if(result.rows){if(result.method==='wordlist')output.append(ctTable(['Word','Frequency'],result.rows.map(row=>[row.word,row.frequency??'—'])));else output.append(ctTable(['Left','Match','Right'],result.rows.map(row=>[row.left,row.match,row.right])));}else output.append(element('pre',JSON.stringify(result,null,2)));}finally{$('remoteCorpusRun').disabled=false;}
},text=>{$('remoteCorpusStatus').textContent=text;}));
$('logout').addEventListener('click',()=>{$('remoteCorpusKey').value='';$('remoteCorpusResults').replaceChildren();$('remoteCorpusStatus').textContent='';$('remoteCorpusAccepted').checked=false;});
