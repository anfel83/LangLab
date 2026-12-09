'use strict';

let contextualResult = null;
let contextualRevision = 0;

function resetContextual() {
    contextualResult = null;
    contextualRevision++;
    $('contextualResults').hidden = true;
    $('contextualExport').disabled = true;
    $('contextualStatus').textContent = '';
}

function contextualModeChanged() {
    const targets = $('contextualMode').value === 'targets';
    for (const side of ['A', 'B']) $('contextualTargetField' + side).hidden = !targets;
    resetContextual();
}

$('contextualMode').addEventListener('change', contextualModeChanged);
for (const id of ['contextualA', 'contextualB', 'contextualTargetA', 'contextualTargetB', 'contextualLanguageA', 'contextualLanguageB']) {
    $(id).addEventListener('input', resetContextual);
}
$('contextualExample').addEventListener('click', () => {
    const targets = $('contextualMode').value === 'targets';
    $('contextualA').value = targets ? 'She sat on the bank beside the river.' : 'The dog is asleep on the sofa.';
    $('contextualB').value = targets ? 'She went to the bank to deposit her cheque.' : 'Le chien dort sur le canapé.';
    $('contextualTargetA').value = $('contextualTargetB').value = targets ? 'bank' : '';
    $('contextualLanguageA').value='en';$('contextualLanguageB').value=targets?'en':'fr';
    resetContextual();
});
$('contextualCompare').addEventListener('click', () => run(async () => {
    resetContextual();
    const revision = contextualRevision;
    if(!['A','B'].every(side=>$('contextualLanguage'+side).value.trim())){ $('contextualStatus').textContent='Enter the language code for both passages.';return; }
    $('contextualStatus').textContent = 'Comparing with MiniLM…';
    $('contextualCompare').disabled = true;
    const input = {
        mode: $('contextualMode').value, a: $('contextualA').value, b: $('contextualB').value,
        target_a: $('contextualTargetA').value, target_b: $('contextualTargetB').value,
        language_a:$('contextualLanguageA').value.trim(),language_b:$('contextualLanguageB').value.trim(),
    };
    try {
        const result = await api('/api/contextual', input);
        if (revision !== contextualRevision) return;
        contextualResult = {...result, inputs: input};
        const c = result.calculation;
        metrics('contextualScores', [
            ['Cosine similarity', fmt(c.similarity, 4)], ['Cosine distance', fmt(c.distance, 4)],
        ]);
        $('contextualEvidence').textContent = result.targets
            ? `Compared “${result.targets[0]}” in passage A with “${result.targets[1]}” in passage B. Treat word-in-context scores as exploratory.`
            : 'Higher cosine means the model represents the passages more similarly.';
        $('contextualDetails').textContent = `${result.method} · ${result.dimensions} dimensions · cosine = ${fmt(c.dot_product, 8)} ÷ (${fmt(c.norm_a, 8)} × ${fmt(c.norm_b, 8)})`;
        if(result.language_coverage) $('contextualEvidence').textContent+=' '+result.language_coverage.message;
        $('contextualResults').hidden = false;
        $('contextualExport').disabled = false;
        $('contextualStatus').textContent = '';
    } catch (error) {
        if (revision === contextualRevision) $('contextualStatus').textContent = error.message;
    } finally {
        $('contextualCompare').disabled = false;
    }
}));
$('contextualExport').addEventListener('click', () => {
    if (contextualResult) download('langlab-contextual-comparison.json',
        JSON.stringify(contextualResult, null, 2), 'application/json');
});
