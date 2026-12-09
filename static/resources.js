'use strict';
(() => {
    const el = id => document.getElementById(id);
    const message = el('rmStatus');
    const adminBox = el('rmAdmin');
    const model = el('rmModel');
    const languages = el('rmLanguage');
    let running = false, current = null;
    function text(tag, value) {
        const node = document.createElement(tag);
        node.textContent = value;
        return node;
    }
    function openArea(name) {
        el('workbenchTool').value = name;
        el('workbenchTool').dispatchEvent(new Event('change'));
    }
    function updateControls() {
        for (const id of ['rmRefresh','rmLoad','rmLanguages','rmBackup','rmModel','rmLanguage','rmAccept'])
            el(id).disabled = running;
        el('rmLoad').disabled = running || !current?.administrator || !el('rmAccept').checked ||
            (model.value === 'stanza' && !languages.value);
        el('rmBackup').disabled = running || !current?.administrator;
        el('rmLanguages').disabled = running || !current?.administrator;
        adminBox.hidden = !current?.administrator;
        el('rmStanzaOptions').hidden = model.value !== 'stanza';
    }
    function render(data) {
        current = data;
        const list = el('rmInventory');
        const rows = [
            ['Word2Vec / Gensim', data.packages.gensim || 'Not installed'],
            ['English GloVe 50d', data.glove_loaded.includes('glove-wiki-gigaword-50') ? 'Loaded' : 'Not loaded; cache not verified'],
            ['English GloVe 100d', data.glove_loaded.includes('glove-wiki-gigaword-100') ? 'Loaded' : 'Not loaded; cache not verified'],
            ['Active sentence encoder', `${data.encoder.id} · ${data.encoder.loaded ? 'Loaded' : 'Not loaded; cache not verified'} · revision ${data.encoder.revision}`],
            ['Stanza', `${data.packages.stanza || 'Not installed'} · loaded languages: ${data.stanza_loaded.join(', ') || 'none'}`],
            ['SimAlign', `${data.packages.simalign || 'Optional dependency not installed'} · ${data.simalign_loaded ? 'Loaded' : 'Not loaded'}`],
            ['eSpeak NG', data.espeak ? 'Executable found' : 'Executable not found'],
            ['Library', data.library_exists ? 'Local database exists' : 'Not initialised'],
            ['Free space on home filesystem', `${(data.free_bytes_home / 1073741824).toFixed(1)} GiB (other cache volumes may differ)`]
        ];
        list.replaceChildren(...rows.map(([key,value]) => {
            const row = document.createElement('li');
            row.append(text('strong', key + ': '), document.createTextNode(value));
            return row;
        }));
        const fields = data.smtp_configured_fields || {};
        el('rmCredentialStatus').replaceChildren(...Object.entries(fields).map(([key,value]) =>
            text('li', `${key}: ${value ? 'Set' : 'Not set'}`)));
        updateControls();
    }
    async function run(task, action) {
        if (running) return;
        running = true; updateControls(); message.textContent = action;
        try { await task(); }
        catch (error) { message.textContent = error.message || 'Resource operation failed.'; }
        finally { running = false; updateControls(); }
    }
    function refresh() {
        current = null; updateControls();
        return run(async () => {
            render(await callLib('/api/library/resource-status'));
            message.textContent = 'Resource status refreshed. Loaded means available in this server process; cache integrity is not checked.';
        }, 'Checking resources…');
    }
    el('rmRefresh').addEventListener('click', refresh);
    el('rmCorpus').addEventListener('click', () => {
        openArea('Corpus library'); el('cataloguePanel').open = true;
        el('cataloguePanel').scrollIntoView({block:'start'});
    });
    el('rmSemantic').addEventListener('click', () => openArea('Semantic analysis'));
    for (const id of ['rmModel','rmLanguage']) el(id).addEventListener('change', () => {
        el('rmAccept').checked = false; updateControls();
    });
    el('rmAccept').addEventListener('change', updateControls);
    el('rmLanguages').addEventListener('click', () => run(async () => {
        const response = await fetch('/api/ud/languages');
        const data = await response.json();
        if (!response.ok || !Array.isArray(data.languages)) throw Error(data.error || 'Language catalogue unavailable.');
        languages.replaceChildren(new Option('Choose language',''), ...data.languages.map(row => new Option(`${row.name} (${row.code})`, row.code)));
        message.textContent = `${data.languages.length} supported UD languages listed. Choose one.`;
    }, 'Loading Stanza language catalogue…'));
    el('rmLoad').addEventListener('click', () => run(async () => {
        const selection = model.value;
        const kind = selection.startsWith('glove-') ? 'glove' : selection;
        const name = kind === 'glove' ? selection : kind === 'stanza' ? languages.value : kind === 'encoder' ? 'active' : 'bert';
        render(await callLib('/api/library/resource-load', {kind, name, accepted: el('rmAccept').checked}));
        el('rmAccept').checked = false;
        message.textContent = 'Model loaded successfully. Use the existing analysis tools to analyse your corpus.';
    }, 'Loading model. A first download may require network access and substantial disk space.'));
    el('rmBackup').addEventListener('click', () => run(async () => {
        const data = await callLib('/api/library/resource-backup');
        message.textContent = `Private database backup created: ${data.backup} (${data.location}).`;
    }, 'Creating a consistent local database backup…'));
    // Reset private admin status on sign-out; never display credential values.
    el('logout')?.addEventListener('click', () => {current = null; el('rmCredentialStatus').replaceChildren(); el('rmInventory').replaceChildren(); updateControls();});
    updateControls();
})();
