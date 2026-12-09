'use strict';

const lib = id => document.getElementById(id);
let openedParallel = null, alignedParallel = null, editingCorpus = null, wholeCorpus = null;
let account = null, libraryBusy = false, editorDocumentId = null, workingCorpusName = 'English sample', parallelExportData=null;
const libStatus = message => { lib('libraryStatus').textContent = message; };
const accountStatus = message => { lib('accountStatus').textContent = message; };
const editorStatus = message => { lib('editorStatus').textContent = message; };
const parallelStatus = message => { lib('parallelStatus').textContent = message; };
const languageNames = new Intl.DisplayNames(['en'], {type: 'language', fallback: 'none'});

function displayLanguage(label) {
    try { return languageNames.of(label) ?? label; }
    catch { return label; }
}

for (const code of 'af am ar bg bn bs ca cs da de el en es et eu fa fi fr ga gu he hi hr hu id is it ja ka kk km kn ko lo lt lv ml mr ms mt my nb ne nl nn pa pl pt ro ru si sk sl so sq sr sv sw ta te th tl tr uk ur vi yo zh zh-Hant zu'.split(' ')) {
    lib('parallelLanguageChoices').append(new Option(displayLanguage(code), code));
}

async function callLib(url, payload = {}) {
    const response = await fetch(url, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw Error(data.error || 'Request failed');
    return data;
}

async function libRun(fn, report = libStatus) {
    if (libraryBusy) return;
    libraryBusy = true;
    try { await fn(); }
    catch (error) { report(error.message); }
    finally { libraryBusy = false; }
}

function showAccount() {
    lib('authBox').hidden = !!account;
    lib('accountSettings').hidden = !account;
    lib('libraryBox').hidden = !account;
    lib('libraryGuest').hidden = !!account;
    lib('accountMenuLabel').textContent = 'Account';
    lib('signedIn').textContent = account ? 'Signed in' : '';
    lib('hideUsername').checked = !!account?.hide_username;
    lib('adminSettings').hidden = !account?.is_admin;
}

function populateFolders(select, folders) {
    const current = select.value;
    select.replaceChildren(new Option('Unfiled', ''),
        ...folders.map(folder => new Option(folder.name, String(folder.id))));
    if ([...select.options].some(option => option.value === current)) select.value = current;
}

async function refreshLibrary() {
    account = await callLib('/api/library/list');
    showAccount();
    populateFolders(lib('folderSelect'), account.folders);
    populateFolders(lib('editCorpusFolder'), account.folders);
    const select = lib('savedCorpora'), current = select.value;
    const group = lib('savedCorpusOptions');
    const allWhole=account.whole_corpora||[], parts=new Set(allWhole.flatMap(g=>g.member_ids));
    const partGroup=lib('storedPartOptions');
    const makeOption=corpus=>{
        const folder = account.folders.find(f => f.id === corpus.folder_id);
        return new Option(`${folder ? folder.name + ' / ' : ''}${corpus.name} (${corpus.kind})`, String(corpus.id));
    };
    group.replaceChildren(...allWhole.map(g=>{
        const folder=account.folders.find(f=>f.id===g.folder_id);
        return new Option(`${folder?folder.name+' / ':''}${g.name} · ${count(g.document_count)} documents`, 'whole:'+g.id);
    }),...account.corpora.filter(c=>!parts.has(c.id)).map(makeOption));
    const stored=account.corpora.filter(c=>parts.has(c.id));
    partGroup.replaceChildren(...stored.filter(c=>lib('showStoredParts').checked||String(c.id)===current).map(makeOption));
    partGroup.hidden=!partGroup.children.length;
    lib('showStoredPartsLabel').hidden=!stored.length;
    group.hidden = !group.children.length;
    if ([...select.options].some(option => option.value === current)) select.value = current;
}

lib('showStoredParts').addEventListener('change',()=>libRun(refreshLibrary));
function registrationMode(enabled) {
    const fields = lib('registrationFields');
    fields.hidden = fields.disabled = !enabled;
    lib('login').hidden = lib('showRegistration').hidden = enabled;
    lib('register').hidden = lib('backToSignIn').hidden = !enabled;
    lib('authPass').autocomplete = enabled ? 'new-password' : 'current-password';
}

function authenticate(mode) {
    return libRun(async () => {
        const payload = {username: lib('authUser').value, password: lib('authPass').value};
        if (mode === 'register') {
            Object.assign(payload, {
                first_name: lib('registerFirstName').value,
                last_name: lib('registerLastName').value,
                email: lib('registerEmail').value,
                phone: lib('registerPhone').value,
                age: lib('registerAge').valueAsNumber,
                university: lib('registerUniversity').value,
                country: lib('registerCountry').value,
                study_field: lib('registerStudyField').value,
            });
        }
        const result = await callLib('/api/auth/' + mode, payload);
        if (result.verification_required) {
            lib('authBox').reset();
            registrationMode(false);
            accountStatus('Check your email and open the confirmation link on this computer, then sign in.');
            return;
        }
        lib('authBox').reset();
        registrationMode(false);
        await refreshLibrary();
        accountStatus('Signed in.');
        lib('accountMenu').open = false;
        lib('accountMenuLabel').focus();
    }, accountStatus);
}

lib('authBox').addEventListener('submit', event => {
    event.preventDefault();
    authenticate(lib('registrationFields').disabled ? 'login' : 'register');
});
lib('showRegistration').addEventListener('click', () => {
    registrationMode(true);
    accountStatus('Complete the academic profile to register.');
});
lib('backToSignIn').addEventListener('click', () => {
    registrationMode(false);
    accountStatus('Sign in to your LangLab account.');
});

function verifyEmailLink() {
    if (!location.hash.startsWith('#verify=')) return;
    const token = location.hash.slice('#verify='.length);
    history.replaceState(null, '', location.pathname + location.search);
    lib('accountMenu').open = true;
    accountStatus('Confirming your email…');
    callLib('/api/auth/verify', {token})
        .then(() => accountStatus('Email confirmed. You can now sign in.'))
        .catch(error => accountStatus(error.message));
}
window.addEventListener('hashchange', verifyEmailLink);
verifyEmailLink();
lib('loadRegistrations').addEventListener('click', () => libRun(async () => {
    const data = await callLib('/api/library/admin/registrations');
    const entries = data.registrations.map(profile => element('li',
        `${profile.username}, age ${profile.age} · ${profile.university}, ${profile.country} · ${profile.study_field}`));
    lib('adminRegistrationList').replaceChildren(
        ...(entries.length ? entries : [element('li', 'No academic registrations yet.')]));
}, accountStatus));

lib('accountMenu').addEventListener('keydown', event => {
    if (event.key === 'Escape') {
        lib('accountMenu').open = false;
        lib('accountMenuLabel').focus();
    }
});
lib('hideUsername').addEventListener('change', () => libRun(async () => {
    try {
        const preference = await callLib('/api/library/preferences', {hide_username: lib('hideUsername').checked});
        account.hide_username = preference.hide_username;
        accountStatus('Privacy setting saved on this computer.');
    } finally { showAccount(); }
}, accountStatus));
lib('passwordSettings').addEventListener('submit', event => {
    event.preventDefault();
    libRun(async () => {
        await callLib('/api/library/change-password', {
            current_password: lib('currentPassword').value, new_password: lib('newPassword').value,
        });
        lib('passwordSettings').reset();
        accountStatus('Password changed. Your other sessions have been signed out.');
    }, accountStatus);
});

lib('logout').addEventListener('click', () => libRun(async () => {
    if (!allowDocumentSwitch()) return;
    await callLib('/api/auth/logout');
    account = null;
    showAccount();
    closeEditor();
    lib('savedCorpusOptions').replaceChildren();lib('storedPartOptions').replaceChildren();lib('storedPartOptions').hidden=true;lib('showStoredPartsLabel').hidden=true;lib('showStoredParts').checked=false;
    lib('savedCorpusOptions').hidden = true;
    lib('savedCorpora').value = 'sample:en';
    lib('authBox').reset();
    registrationMode(false);
    lib('adminRegistrationList').replaceChildren();
    lib('adminSettings').open = false;
    lib('passwordSettings').reset();
    lib('privacySettings').open = false;
    lib('corpus').value = '';
    lib('corpus').dispatchEvent(new Event('input'));
    lib('udText').value = '';
    lib('udText').dispatchEvent(new Event('input'));
    lib('ctFileText').textContent = '';
    lib('parallelQuery').value = '';
    for (const id of ['contextualA', 'contextualB', 'contextualTargetA', 'contextualTargetB']) lib(id).value = '';
    resetContextual();
    for (const id of ['upload', 'filesA', 'filesB', 'parallelLanguageA', 'parallelLanguageB', 'parallelUploadName', 'parallelUploadLanguageA', 'parallelUploadLanguageB', 'parallelUploadFilesA', 'parallelUploadFilesB', 'addFiles', 'ctReference', 'scientificReference', 'catalogueFiles', 'catalogueLocalName', 'catalogueDatasetURL', 'catalogueVersion', 'catalogueLicence', 'catalogueLanguage']) {
        lib(id).value = '';
    }
    workingCorpusName = '';
    libStatus('');
    accountStatus('Signed out.');
}, accountStatus));

lib('createFolder').addEventListener('click', () => libRun(async () => {
    await callLib('/api/library/folder', {name: lib('folderName').value});
    lib('folderName').value = '';
    await refreshLibrary();
    libStatus('Folder created.');
}));
function showUploadSides() {
    const parallel = lib('corpusKind').value === 'parallel';
    lib('parallelFirstLanguage').hidden = lib('parallelSecondSide').hidden = !parallel;
    lib('firstFileLabel').textContent = parallel ? 'First language files' : 'Text files';
}
lib('corpusKind').addEventListener('change', showUploadSides);
showUploadSides();

async function files(input, language, fallback='', statusId='filesEncodingStatus') {
    const result = [], fallbackNames=[];
    lib(statusId).textContent='';
    for (const file of input.files) {
        if (file.size > 8000000) throw Error(`${file.name} is too large.`);
        const bytes=await file.arrayBuffer();let decoded;
        try {decoded=decodeCorpusText(bytes,fallback);}
        catch (error) {throw Error(`${file.name}: ${error.message}`);}
        const text=decoded.text;
        if(decoded.encoding!=='utf-8')fallbackNames.push(file.name);
        result.push({name: file.name, language, text});
    }
    if(fallbackNames.length)lib(statusId).textContent=`Decoded ${fallbackNames.length} file(s) with a non-UTF-8 encoding: ${fallbackNames.slice(0,8).join(', ')}${fallbackNames.length>8?'…':''}. Verify the text after importing.`;
    return result;
}

function folderValue(id) {
    return lib(id).value ? Number(lib(id).value) : null;
}

lib('parallelUpload').addEventListener('click', () => libRun(async () => {
    const report = message => { lib('parallelUploadStatus').textContent = message; };
    if (!account) throw Error('Sign in from the Account menu to create a parallel corpus.');
    if (!canSwitchWorkingCorpus()) return;
    const first = lib('parallelUploadLanguageA').value.trim();
    const second = lib('parallelUploadLanguageB').value.trim();
    const a = lib('parallelUploadFilesA'), b = lib('parallelUploadFilesB');
    if (!first || !second) throw Error('Enter both corpus languages.');
    if (!a.files.length || a.files.length !== b.files.length) throw Error('Choose the same number of files for both corpora.');
    const documents = await files(a, first, '', 'parallelUploadEncodingA');
    documents.push(...await files(b, second, '', 'parallelUploadEncodingB'));
    report('Saving corpus and starting alignment…');
    const result = await callLib('/api/library/create', {
        name: lib('parallelUploadName').value.trim() || `${first} – ${second} parallel corpus`,
        kind: 'parallel', folder_id: null, documents,
    });
    await refreshLibrary();
    lib('savedCorpora').value = String(result.id);
    report('Corpus saved. Automatic alignment is running; see the status below.');
    await openSavedCorpus(result.id);
    report(alignedParallel ? 'Corpus saved and aligned.' : 'Corpus saved. See the alignment status below.');
}, message => { lib('parallelUploadStatus').textContent = message; }));

lib('saveCorpus').addEventListener('click', () => libRun(async () => {
    if (!canSwitchWorkingCorpus()) return;
    const kind = lib('corpusKind').value;
    const parallel = kind === 'parallel';
    const first = lib('parallelLanguageA').value.trim();
    const second = lib('parallelLanguageB').value.trim();
    if (parallel && (!first || !second)) throw Error('Enter both languages for the parallel corpus.');
    if (parallel && (!lib('filesA').files.length || lib('filesA').files.length !== lib('filesB').files.length)) {
        throw Error('Upload the same number of files for both languages.');
    }
    const docs = await files(lib('filesA'), parallel ? first : lib('language').value, lib('filesEncoding').value);
    if (!parallel) for (const doc of docs) doc.language=detectCorpusLanguage(doc.text).code;
    if (parallel) docs.push(...await files(lib('filesB'), second, lib('filesEncoding').value, 'filesBEncodingStatus'));
    const result = await callLib('/api/library/create', {
        name: lib('corpusName').value, kind, folder_id: folderValue('folderSelect'), documents: docs,
    });
    await refreshLibrary();
    lib('savedCorpora').value = String(result.id);
    await openSavedCorpus(result.id);
    libStatus('Corpus saved and opened. Select Analyse corpus to update the results.');
}));

lib('saveWorkingCorpus').addEventListener('click', () => libRun(async () => {
    if (!allowDocumentSwitch()) return;
    const name = lib('corpusName').value.trim() || (workingCorpusName ? workingCorpusName + ' (copy)' : 'Current text');
    const result = await callLib('/api/library/create', {
        name, kind: 'single', folder_id: folderValue('folderSelect'),
        documents: activeCorpusDocuments().map(doc=>({name:doc.name,language:lib('language').value,text:doc.text})),
    });
    await refreshLibrary();
    lib('savedCorpora').value = String(result.id);
    await openSavedCorpus(result.id, lib('mode').value);
    libStatus('Editable copy saved.');
}));

async function createExamplePair() {
    const result = await callLib('/api/library/create', {
        name: 'English–French example (original)', kind: 'parallel', folder_id: null,
        documents: [
            {name: 'example-en.txt', language: 'en', text: 'The young woman found a book in the library. She opened the book and read a story about a small village. Her brother waited outside by the river. Together they walked home before the rain.'},
            {name: 'example-fr.txt', language: 'fr', text: 'La jeune femme a trouvé un livre dans la bibliothèque. Elle a ouvert le livre et a lu une histoire sur un petit village. Son frère attendait dehors près de la rivière. Ensemble, ils sont rentrés avant la pluie.'},
        ],
    });
    await refreshLibrary();
    lib('savedCorpora').value = String(result.id);
    return result.id;
}

async function openSavedCorpus(id, mode = lib('mode').value) {
    const data = await callLib('/api/library/get', {id});
    lastOpenedCorpusChoice=String(id);
    closeEditor();lib('learnerFiles').value='';
    editingCorpus = data;
    workingCorpusName = data.corpus.name;
    showEditor();
    if (data.corpus.kind === 'parallel') {
        openedParallel = data;
        const languages = [...new Set(data.documents.map(doc => doc.language))];
        lib('parallelPanel').hidden = false;
        lib('parallelPairName').textContent = `· ${languages.map(displayLanguage).join(' ↔ ')}`;
        lib('parallelSearchLanguage').replaceChildren(...languages.map(label => new Option(displayLanguage(label), label)));
        parallelStatus(`${data.documents.length} documents. Align them to search.`);
        lib('workbenchTool').value='Parallel corpora';lib('workbenchTool').dispatchEvent(new Event('change'));
        lib('corpus').value = '';
        lib('corpus').dispatchEvent(new Event('input'));
        refreshActiveCorpus();
        alignedParallel = null;
        await llDualOverview();
        try { await loadParallelAlignment('semantic'); }
        catch (error) { parallelStatus(`Automatic alignment failed: ${error.message} You can retry alignment.`); }
    } else {
        lib('mode').value = data.source?.tokenisation || mode;
        syncWorkingText();
        try {showReport(await api('/api/analyse',input()));status('Corpus opened and analysed.');}
        catch(error){status(`Corpus opened, but analysis could not run: ${error.message}`,true);}
    }
    editorStatus('Corpus open. Choose a document to edit or highlight.');
}

async function openWholeCorpus(id) {
    const g=await callLib('/api/library/whole/info',{corpus_group:id});
    closeEditor();lib('learnerFiles').value='';
    lib('corpus').value='';lib('corpus').dispatchEvent(new Event('input'));
    wholeCorpus=g;workingCorpusName=g.name;
    lib('corpus').readOnly=true;
    lib('corpus').placeholder='Whole corpus stored locally. Preview is below; select a storage part only for individual-document editing.';
    lib('mode').value=g.mode;
    setCorpusLanguage(g.language,`Declared dataset language: ${displayLanguage(g.language)}.`);
    selectCurrentScientificCorpus();refreshActiveCorpus();
    status('Analysing all stored documents…');
    try {showReport(await api('/api/analyse',input()));status('Whole corpus analysed.');}
    catch(error){status(`Whole corpus open; analysis failed: ${error.message}`,true);}
}
let lastOpenedCorpusChoice='sample:en';
async function openSelectedCorpus(){
    const select=lib('savedCorpora');
    if (busy || libraryBusy) {select.value=lastOpenedCorpusChoice;libStatus('Wait for the current task to finish.');return;}
    if (!canSwitchWorkingCorpus()) {select.value=lastOpenedCorpusChoice;return;}
    const choice = select.value;
    await libRun(async () => {
    try {
    if (choice.startsWith('sample:')) {
        closeEditor();
        workingCorpusName = lib('savedCorpora').selectedOptions[0].text;
        lib('learnerFiles').value='';await loadSample(choice.slice(7));selectCurrentScientificCorpus();refreshActiveCorpus();
    } else if (choice === 'example:parallel') {
        if (!account) {
            lib('accountMenu').open = true;
            accountStatus('Sign in to open and save an editable copy of the parallel example.');
            lib('authUser').focus();
            return;
        }
        const example = account.corpora.find(c => c.kind === 'parallel' && c.name === 'English–French example (original)');
        const id = example?.id ?? await createExamplePair();
        lib('savedCorpora').value = String(id);
        await openSavedCorpus(id);
    } else if (choice.startsWith('whole:')) {
        await openWholeCorpus(Number(choice.slice(6)));
    } else if (choice) {
        await openSavedCorpus(Number(choice));
    }
    lastOpenedCorpusChoice=choice;
    } catch (error) {select.value=lastOpenedCorpusChoice;throw error;}
    });
}
lib('openCorpus').addEventListener('click',openSelectedCorpus);
lib('savedCorpora').addEventListener('change',openSelectedCorpus);

function syncWorkingText() {
    if (editingCorpus.corpus.kind !== 'single') {llDualOverview(); return;}
    lib('corpus').value = editingCorpus.documents.map(doc => doc.text).join('\n\n');
    lib('corpus').dispatchEvent(new Event('input'));
    const labels=[...new Set(editingCorpus.documents.map(doc=>doc.language).filter(Boolean))];
    if(labels.length>1)setCorpusLanguage('und','This corpus has documents with different language labels.');
    else applyLanguageDetection(lib('corpus').value,labels.length===1?labels[0]:'');
    selectCurrentScientificCorpus();refreshActiveCorpus();
}

function closeEditor() {
    wholeCorpus=null;lib('corpus').readOnly=false;lib('corpus').placeholder='Paste corpus here';
    llClearOverview();
    openedParallel = alignedParallel = editingCorpus = null;parallelExportData=null;lib('exportParallelSearch').disabled=true;lib('parallelSummary').disabled=true;lib('exportParallelAll').disabled=true;lib('exportParallelExcel').disabled=true;lib('parallelStats').textContent='';
    editorDocumentId = null;
    lib('corpusEditor').hidden = true;
    if (typeof showCatalogueSource === 'function') showCatalogueSource(null);
    lib('editText').value = '';
    lib('highlightPreview').replaceChildren();
    lib('highlightList').replaceChildren();
    lib('parallelPanel').hidden = true;
    lib('parallelQuery').value = '';
    parallelStatus('');
    lib('parallelResults').replaceChildren();
}

function currentDocument() {
    return editingCorpus?.documents.find(doc => doc.id === editorDocumentId);
}

function hasUnsavedEdit() {
    const doc = currentDocument();
    return !!doc && lib('editText').value !== doc.text.replace(/\r\n?/g, '\n');
}

function allowDocumentSwitch() {
    return !hasUnsavedEdit() || window.confirm('Discard unsaved document edits?');
}

function canSwitchWorkingCorpus() {
    if (!allowDocumentSwitch()) return false;
    const text=lib('corpus').value;
    const editedSaved=editingCorpus && editingCorpus.corpus.kind==='single' && editingCorpus.documents.map(d=>d.text).join('\n\n')!==text;
    const temporary=typeof temporaryCorpusDocuments!=='undefined' && temporaryCorpusDocuments && temporaryCorpusDocuments.length>0;
    if ((editedSaved||temporary) && text.trim()) return window.confirm('Replace the current working text? Save changes you want to keep first.');
    return true;
}

function showEditor() {
    const {corpus, documents} = editingCorpus;
    lib('corpusEditor').hidden = false;
    lib('editorHeading').textContent = corpus.name;
    if (typeof showCatalogueSource === 'function') showCatalogueSource(editingCorpus.source);
    lib('editCorpusName').value = corpus.name;
    lib('editCorpusFolder').value = corpus.folder_id ?? '';
    const select = lib('editDocument');
    select.replaceChildren(...documents.map(doc => new Option(`${doc.name} (${doc.language})`, String(doc.id))));
    if (documents.some(doc => doc.id === editorDocumentId)) select.value = String(editorDocumentId);
    const languages = [...new Set(documents.map(doc => doc.language))];
    if (corpus.kind === 'single') for (const code of ['en', 'fr']) if (!languages.includes(code)) languages.push(code);
    lib('addFilesLanguage').replaceChildren(...languages.map(label => new Option(displayLanguage(label), label)));
    showDocument();
}

function showDocument() {
    editorDocumentId = Number(lib('editDocument').value);
    const doc = currentDocument();
    lib('editText').value = doc?.text ?? '';
    renderHighlights();
    editorStatus('');
}

lib('editDocument').addEventListener('change', () => {
    if (libraryBusy || !allowDocumentSwitch()) {
        lib('editDocument').value = String(editorDocumentId);
        return;
    }
    showDocument();
});

lib('saveCorpusDetails').addEventListener('click', () => libRun(async () => {
    if (!editingCorpus) return;
    const name = lib('editCorpusName').value.trim(), folder = folderValue('editCorpusFolder');
    await callLib('/api/library/update-corpus', {id: editingCorpus.corpus.id, name, folder_id: folder});
    editingCorpus.corpus.name = name;
    editingCorpus.corpus.folder_id = folder;
    workingCorpusName = name;
    lib('editorHeading').textContent = name;
    await refreshLibrary();
    editorStatus('Corpus details saved.');
}, editorStatus));

function documentRequest(doc) {
    if (!doc) throw Error('Open a document first.');
    return {id: editingCorpus.corpus.id, document_id: doc.id, base_revision: doc.revision};
}

lib('saveDocument').addEventListener('click', () => libRun(async () => {
    const doc = currentDocument();
    const text = lib('editText').value;
    if (!hasUnsavedEdit()) {
        editorStatus('No text changes to save.');
        return;
    }
    // Preserve the line ending convention of uniform CRLF source documents.
    const content = /\r\n/.test(doc.text) && !/(?<!\r)\n|\r(?!\n)/.test(doc.text) ? text.replaceAll('\n', '\r\n') : text;
    const result = await callLib('/api/library/save-document', {...documentRequest(doc), text: content});
    Object.assign(doc, {text: content, revision: result.revision, highlights: result.highlights});
    alignedParallel = null;lib('parallelSummary').disabled=true;lib('exportParallelAll').disabled=true;lib('exportParallelExcel').disabled=true;lib('parallelStats').textContent='';
    if (openedParallel) {
        lib('parallelResults').replaceChildren();
        parallelStatus('Text changed. Align the documents again.');
    }
    syncWorkingText();
    renderHighlights();
    editorStatus(result.removed_highlights ? `Document saved. Removed ${result.removed_highlights} affected highlight(s).` : 'Document saved.');
}, editorStatus));

function renderHighlights() {
    const doc = currentDocument(), preview = lib('highlightPreview'), list = lib('highlightList');
    preview.replaceChildren();
    list.replaceChildren();
    if (!doc) return;
    const characters = Array.from(doc.text);
    const highlights = doc.highlights ?? [];
    const ranges = [];
    for (const h of highlights) {
        const previous = ranges.at(-1);
        if (previous && h.start_offset < previous.end) previous.end = Math.max(previous.end, h.end_offset);
        else ranges.push({start: h.start_offset, end: h.end_offset});
    }
    let position = 0;
    for (const range of ranges) {
        const mark = element('mark', characters.slice(range.start, range.end).join(''));
        preview.append(characters.slice(position, range.start).join(''), mark);
        position = range.end;
    }
    preview.append(characters.slice(position).join(''));
    for (const h of highlights) {
        const removed = element('button', 'Remove');
        removed.type = 'button';
        const excerpt = characters.slice(h.start_offset, Math.min(h.end_offset, h.start_offset + 100)).join('');
        removed.setAttribute('aria-label', 'Remove highlight: ' + excerpt);
        removed.addEventListener('click', () => libRun(async () => {
            const result = await callLib('/api/library/remove-highlight', {...documentRequest(doc), highlight_id: h.id});
            doc.highlights = result.highlights;
            renderHighlights();
            editorStatus('Highlight removed.');
        }, editorStatus));
        const entry = element('li');
        entry.append(excerpt + (h.end_offset - h.start_offset > 100 ? '…' : ''), removed);
        list.append(entry);
    }
}

lib('addHighlight').addEventListener('pointerdown', event => event.preventDefault());
lib('addHighlight').addEventListener('click', () => libRun(async () => {
    const selection = document.getSelection(), preview = lib('highlightPreview');
    const doc = currentDocument();
    if (hasUnsavedEdit()) throw Error('Save your document edits before highlighting.');
    if (!selection?.rangeCount || selection.isCollapsed) throw Error('Select text in the document preview first.');
    const range = selection.getRangeAt(0);
    if (!preview.contains(range.startContainer) || !preview.contains(range.endContainer)) {
        throw Error('Select text inside the document preview.');
    }
    const before = document.createRange();
    before.selectNodeContents(preview);
    before.setEnd(range.startContainer, range.startOffset);
    const start = Array.from(before.toString()).length;
    const end = start + Array.from(range.toString()).length;
    const result = await callLib('/api/library/highlight', {
        ...documentRequest(doc), start_offset: start, end_offset: end,
    });
    doc.highlights = result.highlights;
    selection.removeAllRanges();
    renderHighlights();
    editorStatus('Highlight saved.');
}, editorStatus));

lib('addToCorpus').addEventListener('click', () => libRun(async () => {
    if (!editingCorpus || !allowDocumentSwitch()) return;
    const documents = await files(lib('addFiles'), lib('addFilesLanguage').value, lib('addFilesEncoding').value, 'addFilesEncodingStatus');
    await callLib('/api/library/add-documents', {id: editingCorpus.corpus.id, documents});
    editingCorpus = await callLib('/api/library/get', {id: editingCorpus.corpus.id});
    if (editingCorpus.corpus.kind === 'parallel') {
        openedParallel = editingCorpus;
        alignedParallel = null;lib('parallelSummary').disabled=true;lib('exportParallelAll').disabled=true;lib('exportParallelExcel').disabled=true;lib('parallelStats').textContent='';
        lib('parallelResults').replaceChildren();
        parallelStatus('Files added. Align the documents again.');
    } else {
        syncWorkingText();
    }
    showEditor();
    lib('addFiles').value = '';
    editorStatus('Files added.');
}, editorStatus));

function parallelCard(lines) {
    const card = element('div', null, 'parallel-result');
    for (const line of lines) card.append(element('p', line));
    return card;
}

async function loadParallelAlignment(method){
    if (!openedParallel) throw Error('Open a parallel corpus first.');
    parallelStatus(method==='lines'?'Pairing corresponding lines…':'Aligning documents. The first run may take several minutes.');
    alignedParallel = null; lib('parallelResults').replaceChildren();
    parallelExportData=null;lib('exportParallelSearch').disabled=true;lib('parallelSummary').disabled=true;lib('exportParallelAll').disabled=true;lib('exportParallelExcel').disabled=true;lib('parallelStats').textContent='';
    alignedParallel = await callLib('/api/parallel/align', {id: openedParallel.corpus.id,method});
    lib('parallelSummary').disabled=false;lib('exportParallelAll').disabled=false;lib('exportParallelExcel').disabled=false;
    const reviewCorpusId=openedParallel.corpus.id;
    const savedReviews = await callLib('/api/library/parallel-reviews/list', {id: reviewCorpusId});
    const [first, second] = alignedParallel.languages.map(displayLanguage);
    const pairOccurrences=new Map();
    lib('parallelResults').replaceChildren(...alignedParallel.pairs.map(pair => {
        const card=parallelCard([`${first} · ${pair.file_a}: ${pair.a || '(no match)'}`,`${second} · ${pair.file_b}: ${pair.b || '(no match)'}`,alignedParallel.alignment_type==='lines' ? 'Paired by line position · check this match' : pair.score === null ? 'Unmatched sentence' : `Similarity: ${pair.score} · automatic suggestion`]);
        const original={file_a:pair.file_a,file_b:pair.file_b,a:pair.a,b:pair.b};
        const signature=JSON.stringify(original), occurrence=(pairOccurrences.get(signature)||0)+1;pairOccurrences.set(signature,occurrence);original.occurrence=occurrence;
        const prior=savedReviews.reviews.find(review=>Object.keys(original).every(key=>review.original[key]===original[key]));
        const details=element('details'), summary=element('summary',prior?.correction.verified?'Reviewed correction · verified':'Review or correct this suggestion');details.append(summary);
        function field(labelText,value){const label=element('label',labelText), box=element('textarea');box.rows=2;box.maxLength=20000;box.value=value;label.append(box);details.append(label);return box;}
        const a=field(`Corrected ${first} passage`,prior?.correction.a??pair.a),b=field(`Corrected ${second} passage`,prior?.correction.b??pair.b),words=field('Word correspondences (your notes)',prior?.correction.words??'');
        const checkLabel=element('label',null,'check'),verified=element('input');verified.type='checkbox';verified.checked=prior?.correction.verified??false;checkLabel.append(verified,document.createTextNode('I have verified this correction'));details.append(checkLabel);
        const save=element('button','Save review');save.type='button';const feedback=element('p','','fine');
        save.addEventListener('click',()=>libRun(async()=>{await callLib('/api/library/parallel-reviews/save',{id:reviewCorpusId,original,correction:{a:a.value,b:b.value,words:words.value,verified:verified.checked}});summary.textContent=verified.checked?'Reviewed correction · verified':'Review saved · not verified';feedback.textContent=verified.checked?'Verified review saved; future passage searches use the correction.':'Review saved; mark it verified to use it in search.';},text=>{feedback.textContent=text;}));
        details.append(save,feedback);card.append(details);return card;
    }));
    parallelStatus(`${alignedParallel.pairs.length} pairs prepared (${alignedParallel.method}). Review the matches and search either language.`);
    if(alignedParallel.language_coverage) lib('parallelStatus').textContent+=' '+alignedParallel.language_coverage.message;
}
lib('alignParallel').addEventListener('click',()=>libRun(()=>loadParallelAlignment('semantic'),parallelStatus));
lib('alignParallelLines').addEventListener('click',()=>libRun(()=>loadParallelAlignment('lines'),parallelStatus));

lib('parallelSummary').addEventListener('click',()=>libRun(async()=>{
 if(!openedParallel||!alignedParallel)throw Error('Prepare a parallel corpus first.');
 const data=await callLib('/api/parallel/report',{id:openedParallel.corpus.id});
 const rows=data.rows,verified=rows.filter(r=>r.review_status==='verified').length,pending=rows.filter(r=>r.review_status==='unverified review').length,unmatched=rows.filter(r=>!r.accepted_a||!r.accepted_b).length;
 lib('parallelStats').textContent=`${rows.length} pairs · ${verified} verified reviews · ${pending} unverified reviews · ${unmatched} missing a passage. Method: ${data.method}. These are descriptive counts.`;
},text=>{lib('parallelStats').textContent=text;}));
async function getParallelExport(){
 if(!openedParallel||!alignedParallel)throw Error('Prepare a parallel corpus first.');
 const data=await callLib('/api/parallel/report',{id:openedParallel.corpus.id}),[a,b]=data.languages;
 const rows=[['Language A','File A','Original passage A','Language B','File B','Original passage B','Accepted passage A','Accepted passage B','Review status','Review passage A','Review passage B','Review notes','Similarity','Pairing method'],...data.rows.map(r=>[a,r.file_a,r.original_a,b,r.file_b,r.original_b,r.accepted_a,r.accepted_b,r.review_status,r.review_a,r.review_b,r.review_notes,r.score==null?'':r.score,data.method])];
 return {data,rows};
}
lib('exportParallelAll').addEventListener('click',()=>libRun(async()=>{
 const {data,rows}=await getParallelExport();download('langlab-parallel-pairs.csv',rows.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8');lib('parallelStats').textContent=`Exported ${data.rows.length} pairs. The file includes original passages and review status.`;
},text=>{lib('parallelStats').textContent=text;}));
lib('exportParallelExcel').addEventListener('click',()=>libRun(async()=>{
 const {data,rows}=await getParallelExport();await exportWorkbook('langlab-parallel-pairs.xlsx',rows,[['Analysis','Parallel corpus pairs'],['Exported',new Date().toISOString()],['Corpus',openedParallel.corpus.name],['Language A',data.languages[0]],['Language B',data.languages[1]],['Pairing method',data.method],['Pairs',data.rows.length]]);lib('parallelStats').textContent=`Exported ${data.rows.length} pairs to Excel, including original passages and review status.`;
},text=>{lib('parallelStats').textContent=text;}));
lib('searchParallel').addEventListener('click', () => libRun(async () => {
    if (!alignedParallel) throw Error('Align the corpus first.');
    const query = lib('parallelQuery').value.trim();
    if (!query) throw Error('Enter a word or phrase.');
    const language = lib('parallelSearchLanguage').value;
    parallelExportData=null;lib('exportParallelSearch').disabled=true;
    parallelStatus('Searching aligned passages…');
    const result = await callLib('/api/parallel/search', {id: openedParallel.corpus.id, language, query, suggest_words:lib('parallelSuggestWords').checked});
    if (language !== lib('parallelSearchLanguage').value) return;
    parallelExportData=result;lib('exportParallelSearch').disabled=!result.results.length;
    const first = displayLanguage(result.source_language), second = displayLanguage(result.target_language);
    function passage(label, filename, segments, fallback) {
        const line = document.createElement('p');
        line.textContent = `${label} · ${filename}: `;
        for (const segment of segments) {
            if (segment.highlight) {
                const mark = document.createElement('mark');
                mark.textContent = segment.text;
                line.append(mark);
            } else line.append(document.createTextNode(segment.text));
        }
        if (!segments.length && fallback) line.append(document.createTextNode(fallback));
        return line;
    }
    lib('parallelResults').replaceChildren(...result.results.map(row => {
        const card = document.createElement('div');
        card.className = 'parallel-result';
        card.append(passage(first, row.source_file, row.source_segments, ''),
                    passage(second, row.target_file, row.target_segments, '(no matching passage)'));
        function note(text) { const p = document.createElement('p'); p.textContent = text; card.append(p); }
        note(row.reviewed ? 'Passages: verified user correction.' : result.alignment_type === 'lines' ? 'Passages: paired by line position, not yet verified.' : 'Passages: automatic alignment.');
        if (row.review_notes) note(`Verified review notes: ${row.review_notes}`);
        if (result.word_matching && row.target) note(row.estimate_available ? `Suggested correspondence: ${row.matches.join(', ') || 'none found'}` : 'Passage too long for word matching.');
        return card;
    }));
    parallelStatus(result.total ? `${result.total} matching passage(s)${result.truncated ? '; showing the first 100' : ''}. ${result.word_matching ? 'Word suggestions are automatic; review them in context.' : 'Passage search only.'}` : 'No matches found.');
    if(result.word_coverage?.unsupported?.length) lib('parallelStatus').textContent+=' Word suggestions unavailable: '+result.word_coverage.message;
}, parallelStatus));

lib('exportParallelSearch').addEventListener('click',()=>{
 if(!parallelExportData)return;
 const result=parallelExportData,rows=[['Source language','Source file','Source passage','Target language','Target file','Target passage','Passage status','Verified review notes','Automatic word suggestions'],...result.results.map(row=>[result.source_language,row.source_file,row.source,result.target_language,row.target_file,row.target,row.reviewed?'verified correction':'unverified alignment',row.review_notes||'',result.word_matching&&row.estimate_available?row.matches.join('; '):''])];
 download('langlab-parallel-search.csv',rows.map(row=>row.map(ctCsvEscape).join(',')).join('\n'),'text/csv;charset=utf-8');
});
for(const id of ['parallelQuery','parallelSuggestWords'])lib(id).addEventListener('input',()=>{parallelExportData=null;lib('exportParallelSearch').disabled=true;});
lib('parallelSearchLanguage').addEventListener('change', () => {
    parallelExportData=null;lib('exportParallelSearch').disabled=true;
    if (!alignedParallel) return;
    lib('parallelResults').replaceChildren();
    parallelStatus(`Search in ${displayLanguage(lib('parallelSearchLanguage').value)}.`);
});

refreshLibrary().catch(() => {});


function llClearOverview(){
    lib('llDualOverview')?.remove();
    document.body.classList.remove('ll-dual');
}

async function llDualOverview(){
    if(!openedParallel)return;
    llClearOverview();

    const panel=element('div');
    panel.id='llDualOverview';
    lib('metrics').after(panel);
    document.body.classList.add('ll-dual');

    const grid=element('div');
    grid.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px';
    panel.append(grid);

    const groups=new Map();
    const reports=new Map();

    for(const d of openedParallel.documents){
        if(!groups.has(d.language))groups.set(d.language,[]);
        groups.get(d.language).push(d);
    }

    await Promise.all([...groups].map(async ([language,docs],i)=>{
        const card=element('article',null,'panel');
        const out=element('div');
        const mode=element('select');

        mode.append(
            new Option('Unicode words','unicode'),
            new Option('Pre-segmented text','segmented')
        );

        card.append(element('h3',displayLanguage(language)),mode,out);
        grid.append(card);

        let generation=0;

        async function analyse(){
            const run=++generation;
            reports.delete(language);
            out.textContent='Analysing…';

            try{
                const r=await api('/api/analyse',{
                    text:docs.map(d=>d.text).join('\n\n'),
                    language,
                    mode:mode.value,
                    fold:lib('fold').checked,
                    strip_headers:lib('stripHeaders').checked
                });

                if(!panel.isConnected||run!==generation)return;

                const m=element('div',null,'metrics');
                const f=element('div',null,'chart');
                const z=element('div',null,'chart');

                m.id='llm'+i;
                f.id='llf'+i;
                z.id='llz'+i;

                m.style.gridTemplateColumns='repeat(2,minmax(0,1fr))';

                out.replaceChildren(
                    m,element('h3','Word frequency'),f,
                    element('h3','Rank–frequency'),z
                );

                metrics(m.id,[
                    ['Tokens',count(r.tokens)],
                    ['Types',count(r.types)],
                    ['Segments',count(r.sentences)],
                    ['Entropy · bits',fmt(r.entropy)],
                    ['Type/token ratio',fmt(r.ttr)],
                    ['Hapax types',count(r.hapax)]
                ]);

                bars(f.id,r.rows.slice(0,15),'count','Count');

                const svg=chart(z.id,440,250,'Rank-frequency');
                const a=Math.max(.1,Math.log10(r.types));
                const b=Math.max(.1,Math.log10(r.rows[0].count));
                const x=v=>50+v/a*370;
                const y=v=>210-v/b*190;

                for(let j=0;j<=4;j++){
                    const xx=j*a/4,yy=j*b/4;
                    draw(svg,'line',{x1:x(xx),x2:x(xx),y1:20,y2:210,stroke:'currentColor',opacity:.15});
                    draw(svg,'line',{x1:50,x2:420,y1:y(yy),y2:y(yy),stroke:'currentColor',opacity:.15});
                    draw(svg,'text',{x:x(xx),y:226,'text-anchor':'middle'},fmt(xx,1));
                    draw(svg,'text',{x:44,y:y(yy)+4,'text-anchor':'end'},fmt(yy,1));
                }

                draw(svg,'text',{x:235,y:244,'text-anchor':'middle'},'log10(rank)');
                draw(svg,'text',{x:12,y:115,transform:'rotate(-90 12 115)','text-anchor':'middle'},'log10(count)');

                const step=Math.max(1,Math.ceil(r.rows.length/1000));

                r.rows.forEach((v,j)=>{
                    if(j%step===0||j===r.rows.length-1)
                        draw(svg,'circle',{
                            cx:x(Math.log10(v.rank)),
                            cy:y(Math.log10(v.count)),
                            r:2,fill:'#a78bfa'
                        });
                });

                out.append(element('p',
                    `Most frequent: ${r.rows[0].word} (${count(r.rows[0].count)}). `+
                    (r.fit?`Slope ${fmt(r.fit.slope)}; R² ${fmt(r.fit.r2)}.`:'Fit unavailable.'),
                    'fine'
                ));

                for(const w of r.warnings||[])
                    out.append(element('p',w,'fine'));

                reports.set(language,{language,report:r});

            }catch(e){
                if(panel.isConnected&&run===generation)
                    out.textContent='Analysis unavailable: '+e.message;
            }
        }

        mode.onchange=analyse;
        await analyse();
    }));

    if(!panel.isConnected)return;

    const json=element('button','Export both reports JSON');

    json.onclick=()=>{
        if(reports.size===groups.size)
            download('parallel-overview.json',
                JSON.stringify([...reports.values()],null,2),
                'application/json');
        else alert('Both sides must finish analysis.');
    };

    panel.append(json);
}

const llDualStyle=element('style');

llDualStyle.textContent=`
.ll-dual #metrics,
.ll-dual #source,
.ll-dual #export,
.ll-dual #csv,
.ll-dual[data-area="Corpus results"] .workspace>.two:has(#frequency),
.ll-dual[data-area="Corpus results"] section:has(#frequencyRows),
.ll-dual[data-area="Corpus results"] section:has(#ngramRows),
.ll-dual[data-area="Corpus results"] #parallelPanel{
    display:none!important
}`;

document.head.append(llDualStyle);
