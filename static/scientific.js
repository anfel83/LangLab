'use strict';

let scientificResult = null, scientificRevision = 0;
const chosenScientificWords = new Set();
let wordChoiceTimer, wordChoiceRevision = 0, wordChoices = [], shownWordChoices = 0;
const scientificSettings = {
    scientificWindow: 'mattr_window', scientificDraw: 'hdd_draw_size',
    scientificMTLD: 'mtld_threshold', scientificNgram: 'ngram_order',
    scientificOrder: 'lm_order', scientificAlpha: 'alpha',
    scientificTest: 'test_fraction', scientificMinCount: 'lm_min_count',
};

function updateScientificCorpora() {
    const group = $('scientificSaved');
    const select = $('scientificCorpus');
    const previous = select.value;
    const saved = $('libraryBox').hidden ? [] : [...$('savedCorpora').options];
    group.replaceChildren(...saved.filter(o => /^\d+$/.test(o.value) && o.text.endsWith('(single)'))
        .map(o => new Option(o.text, 'saved:' + o.value)));
    group.hidden = !group.children.length;
    select.value = [...select.options].some(o => o.value === previous) ? previous : 'current';
    if (previous !== select.value) {
        clearScientific();
        queueScientificWords();
    }
}

async function scientificInput(settings, selection) {
    if (selection === 'current') return {...settings, name: 'Current corpus text'};
    if (selection.startsWith('saved:')) {
        const saved = await callLib('/api/library/get', {id: Number(selection.slice(6))});
        return {...settings, name: saved.corpus.name, language: saved.documents[0].language, mode: saved.source?.tokenisation || settings.mode,
            text: saved.documents.map(doc => doc.text).join('\n\n')};
    }
    const response = await fetch('/samples/' + selection);
    if (!response.ok) throw Error('Could not load the sample.');
    return {...settings, name: $('scientificCorpus').selectedOptions[0].text,
        language: selection === 'alice' ? 'en' : selection,
        mode: selection === 'zh' ? 'segmented' : 'unicode', text: await response.text()};
}

function scientificFilterInput() {
    return {filter_mode: $('scientificFilterMode').value, filter_query: $('scientificFilterQuery').value};
}

function wordChoiceStatus() {
    const total = wordChoices.length, selected = chosenScientificWords.size;
    $('scientificWordStatus').textContent = selected
        ? `${count(selected)} selected · ${count(total)} matching words`
        : `${count(total)} matching ${total === 1 ? 'word' : 'words'}. Tick the words you want, or leave all boxes empty to use every match.`;
    $('scientificClearWords').hidden = !selected;
}

function appendScientificWords() {
    const end = Math.min(shownWordChoices + 50, wordChoices.length);
    for (const item of wordChoices.slice(shownWordChoices, end)) {
        const label = element('label', null, 'check');
        const checkbox = element('input');
        checkbox.type = 'checkbox';
        checkbox.setAttribute('aria-label', item.word);
        checkbox.checked = chosenScientificWords.has(item.word);
        checkbox.addEventListener('change', () => {
            if (checkbox.checked) chosenScientificWords.add(item.word);
            else chosenScientificWords.delete(item.word);
            wordChoiceStatus();
            clearScientific();
        });
        label.append(checkbox, document.createTextNode(` ${item.word} (${count(item.count)})`));
        $('scientificWordList').append(label);
    }
    shownWordChoices = end;
    $('scientificMoreWords').hidden = end === wordChoices.length;
}

function queueScientificWords() {
    clearTimeout(wordChoiceTimer);
    const revision = ++wordChoiceRevision;
    const filter = scientificFilterInput();
    const query = filter.filter_query.trim();
    const picker = $('scientificWordPicker');
    chosenScientificWords.clear();
    wordChoices = [];
    shownWordChoices = 0;
    $('scientificWordList').replaceChildren();
    $('scientificWordOptions').hidden = $('scientificMoreWords').hidden = $('scientificClearWords').hidden = true;
    picker.hidden = !query || filter.filter_mode === 'regex' || /\s/u.test(query);
    if (picker.hidden) return;
    $('scientificWordStatus').textContent = 'Finding matching words…';
    wordChoiceTimer = setTimeout(async () => {
        try {
            const corpus = await scientificInput(input(), $('scientificCorpus').value);
            const response = await api('/api/scientific/words', {...corpus, ...filter});
            if (revision !== wordChoiceRevision) return;
            wordChoices = response.words;
            $('scientificWordOptions').hidden = !wordChoices.length;
            if (wordChoices.length) {
                appendScientificWords();
                wordChoiceStatus();
            } else {
                $('scientificWordStatus').textContent = 'No words match in this corpus.';
            }
        } catch (error) {
            if (revision === wordChoiceRevision) $('scientificWordStatus').textContent = error.message;
        }
    }, 250);
}

$('scientificMoreWords').addEventListener('click', appendScientificWords);
$('scientificClearWords').addEventListener('click', () => {
    chosenScientificWords.clear();
    for (const checkbox of $('scientificWordList').querySelectorAll('input')) checkbox.checked = false;
    wordChoiceStatus();
    clearScientific();
});


function clearScientific() {
    scientificRevision++;
    scientificResult = null;
    $('scientificChartPanel').open = false;
    $('scientificMethods').open = false;
    $('scientificResults').hidden = true;
    $('exportScientific').disabled = $('exportScientificGraph').disabled = true;
    $('scientificStatus').textContent = 'Run the analysis to apply your settings.';
}

const numberMetric = (name, value, digits = 3) => [name, value == null ? 'Unavailable' : fmt(value, digits)];
const countMetric = (name, value) => [name, count(value)];
const percentage = value => value == null ? 'Unavailable' : fmt(value * 100, 2) + '%';
const points = (rows, x, y, label) => rows.filter(r => r[y] != null)
    .map(r => ({x: r[x], y: r[y], label: label ? label(r) : ''}));
const series = (name, xLabel, yLabel, values, kind = 'line', table) =>
    ({name, xLabel, yLabel, values, kind, table});
function ranked(name, rows, label) {
    const table = {headers: [label, 'Count', 'Per million'], rows: rows.map(r => [r.item, r.count, r.per_million])};
    return series(name, 'Frequency rank', 'Count', rows.slice(0, 100)
        .map((r, i) => ({x: i + 1, y: r.count, label: Array.isArray(r.item) ? r.item.join(' ') : r.item})),
        'bars', table);
}

function scientificView(result, feature) {
    const {lexical: l, information: i, annotation: a, parameters: p} = result;
    if (feature === 'lexical') {
        return {
            summary: [countMetric('Words in the text', l.tokens), countMetric('Different words', l.types),
                numberMetric('Average words per sentence or line', l.segment_lengths.mean, 1)],
            details: [numberMetric('Type-token ratio', l.ttr), numberMetric('MATTR', l.mattr),
                numberMetric('MTLD (words)', l.mtld), numberMetric('HD-D (expected different words)', l.hdd),
                numberMetric('HD-D / draw size', l.hdd_ttr), countMetric('Words used once', l.hapax),
                countMetric('Words used twice', l.dis_legomena)],
            notes: 'Repeated words count toward the total. The same spelling counts once under “Different words”.',
            method: `MATTR window: ${p.mattr_window} words. HD-D draw: ${p.hdd_draw_size} words. MTLD threshold: ${p.mtld_threshold}. Unavailable values indicate too few words or no MTLD factors in either direction.`,
            charts: [
                series('Word length distribution', 'Grapheme clusters per token', 'Token count',
                    points(l.word_lengths.rows, 'length', 'count'), 'bars'),
                series('Segment length distribution', 'Tokens per segment', 'Segment count',
                    points(l.segment_lengths.rows, 'length', 'count'), 'bars'),
            ],
        };
    }
    if (feature === 'frequency') {
        return {
            summary: [],
            primary: {heading: 'Most frequent words', rows: l.word_frequencies.map(r => [r.word, r.count])},
            notes: `Word counts use ${result.selection.query ? 'the sentences or lines found by your filter' : 'the selected text'}. Open Charts and downloads to see character and phrase counts.`,
            details: [numberMetric('Frequency concentration (HHI)', l.concentration_hhi, 5),
                ...Object.entries(l.coverage_required_types).map(([share, n]) => countMetric(`Words for ${share} coverage`, n)),
                countMetric('N-gram occurrences', l.ngrams.total)],
            method: `Frequency graphs show the first 100 ranks. Characters are grapheme clusters within processed words. ${l.ngrams.order}-word sequences stay within segments.`,
            charts: [
                ranked('Word frequencies', l.word_frequencies.map(r => ({item: r.word, count: r.count, per_million: r.ppm})), 'Word'),
                ranked('Character frequencies', l.character_frequencies, 'Grapheme cluster'),
                ranked('N-gram frequencies', l.ngrams.rows, 'N-gram'),
                series('Vocabulary coverage', 'Top-ranked types', 'Token coverage (%)',
                    l.coverage.map(row => ({x: row.rank, y: 100 * row.token_share}))),
            ],
        };
    }
    if (feature === 'laws') {
        const z = l.zipf.fit, h = l.heaps.fit;
        return {
            summary: [numberMetric('Zipf slope', z?.slope), numberMetric('Zipf log₁₀ intercept', z?.intercept),
                numberMetric('Zipf R²', z?.r2), numberMetric('Zipf residual RMSE', z?.rmse),
                numberMetric('Heaps exponent β', h?.beta), numberMetric('Heaps coefficient K', h?.K),
                numberMetric('Heaps log₁₀ RMSE', h?.rmse_log10)],
            notes: 'These are descriptive fits. A high R² does not establish a power law. Heaps growth follows the order of the input tokens.',
            charts: [
                series('Zipf rank–frequency plot', 'log₁₀(rank)', 'log₁₀(token count)',
                    l.word_frequencies.map(r => ({x: Math.log10(r.rank), y: Math.log10(r.count), label: r.word,
                        fitted: z ? z.intercept + z.slope * Math.log10(r.rank) : null})), 'scatter'),
                series('Zipf residuals', 'log₁₀(rank)', 'Observed − fitted (log₁₀ count)',
                    points(l.zipf.residuals, 'log_rank', 'residual', row => `Rank ${row.rank}`), 'scatter'),
                series('Heaps vocabulary growth', 'Tokens read', 'Distinct types',
                    l.heaps.points.map(r => ({x: r.tokens, y: r.types, fitted: r.fitted_types}))),
            ],
        };
    }
    if (feature === 'information') {
        const d = i.reference;
        const infinite = d?.kl_and_cross_entropy_status === 'infinite_zero_reference_probability';
        return {
            summary: [numberMetric('Unigram entropy (bits/token)', i.unigram_entropy_bits),
                numberMetric('Adjacent joint entropy (bits/pair)', i.adjacent?.joint_entropy_bits),
                numberMetric('Conditional entropy (bits/token)', i.adjacent?.conditional_entropy_bits),
                numberMetric('Mutual information (bits)', i.adjacent?.mutual_information_bits),
                ...(d ? [['KL target → reference (bits)', infinite ? '∞' : fmt(d.kl_target_reference_bits)],
                    ['Cross-entropy (bits/token)', infinite ? '∞' : fmt(d.cross_entropy_target_reference_bits)],
                    numberMetric('JS divergence (bits)', d.js_divergence_bits),
                    numberMetric('JS distance (√bits)', d.js_distance_sqrt_bits)] : []),
                numberMetric('Compression (bits/input byte)', i.compression.compressed_bits_per_input_byte),
                numberMetric('Compressed / input bytes', i.compression.ratio)],
            notes: `Conditional entropy uses observed contexts of finite length. Compression measures zlib on processed UTF-8 token data and includes format overhead. ${d ? (infinite ? `${d.target_types_absent_in_reference} target types have zero reference probability. KL and cross-entropy are infinite.` : 'The empirical comparison uses unsmoothed target and reference frequencies.') : 'Choose a reference text in Analysis settings to calculate cross-entropy, KL and Jensen–Shannon.'}`,
            charts: [
                series('Empirical conditional entropy', 'Previous tokens in context', 'Bits per token',
                    points(i.conditional_curve, 'context', 'bits_per_token', r => `${r.events} events`)),
                {...series('Adjacent-pair PMI', 'Pair rank by frequency', 'PMI (bits)',
                    (i.adjacent?.pmi || []).slice(0, 100).map((r, j) => ({x: j + 1, y: r.pmi_bits, label: `${r.left} → ${r.right} · ${r.count} events`})), 'scatter'),
                    table: {headers: ['Left', 'Right', 'Count', 'PMI (bits)'],
                        rows: (i.adjacent?.pmi || []).map(r => [r.left, r.right, r.count, r.pmi_bits])}},
            ],
        };
    }
    if (feature === 'prediction') {
        const model = i.held_out;
        if (model.status !== 'ok') return {summary: [], notes: model.reason, charts: []};
        const rows = model.surprisal;
        return {
            summary: [numberMetric('Held-out cross-entropy (bits/token)', model.cross_entropy_bits_per_token),
                numberMetric('Perplexity', model.perplexity), countMetric('Training tokens', model.train_tokens),
                countMetric('Test tokens', model.test_tokens), ['Test tokens mapped to unknown', percentage(model.unknown_rate)]],
            notes: `Additive smoothing α=${p.alpha}, ${p.lm_order}-gram model, minimum training count ${p.lm_min_count}. The final ${model.test_segments} of ${model.train_segments + model.test_segments} segments were held out. Compare perplexity only on compatible tokenisation and evaluation data.`,
            charts: [
                series('Held-out word surprisal', 'Held-out token index', 'Surprisal (bits)',
                    rows.map((r, j) => ({x: j + 1, y: r.bits, label: r.word + (r.unknown ? ' (unknown)' : '')})),
                    'scatter', {headers: ['Segment', 'Position', 'Word', 'Unknown', 'Probability', 'Bits'],
                        rows: rows.map(r => [r.segment, r.position, r.word, r.unknown, r.probability, r.bits])}),
            ],
        };
    }
    if (a.status !== 'ok') return {summary: [], notes: a.reason, charts: []};
    const matchingOnly = a.matching_lemma_frequencies !== null;
    const lemmas = matchingOnly ? a.matching_lemma_frequencies : a.lemma_frequencies;
    const scope = a.scope === 'retained_segments' ? 'the matching sentences or lines' : 'the whole text';
    return {
        summary: [],
        primary: {heading: matchingOnly ? 'Base forms of matching words' : 'Most frequent base forms',
            headers: ['Base form', 'Times used'], rows: lemmas.map(r => [r.item, r.count])},
        notes: `In ${scope}, ${count(a.content_words)} of ${count(a.eligible_words)} words carry much of the meaning, such as nouns, verbs and adjectives. That’s ${percentage(a.lexical_density)} (lexical density). A base form is the dictionary form, such as “run” for “running”.`,
        details: [countMetric('Words with a predicted base form', a.lemma_coverage_words)],
        method: `Stanza (${a.language}, ${a.package}) predicts the base forms and grammatical tags. Content word tags: ${a.content_pos.join(', ')}. Stanza can split words differently from the basic word counter.`,
        charts: [ranked(matchingOnly ? 'Base forms of matching words' : 'Base-form frequencies', lemmas, 'Base form')],
    };
}

function drawScientific(data) {
    const plot = $('scientificPlot');
    plot.replaceChildren();
    $('scientificPoint').textContent = '';
    $('exportScientificGraph').disabled = true;
    const table = data?.table ?? {
        headers: data ? [data.xLabel, data.yLabel, 'Fit', 'Label'] : [],
        rows: data?.values.map(p => [p.x, p.y, p.fitted, p.label]) ?? [],
    };
    const tableBox = $('scientificTable');
    tableBox.replaceChildren();
    $('scientificTablePanel').hidden = !table.rows.length;
    $('scientificTableLabel').textContent = `Chart data · ${count(Math.min(50, table.rows.length))} of ${count(table.rows.length)} rows`;
    if (table.rows.length) {
        tableBox.append(ctTable(table.headers, table.rows.slice(0, 50).map(row =>
            row.map(v => v == null ? '—' : typeof v === 'number' && !Number.isInteger(v) ? fmt(v, 5) : v))));
    }
    if (!data) return;
    if (!data.values.length) {
        plot.append(element('p', 'No values are available for this chart.'));
        return;
    }
    const visible = data.values.length <= 300 ? data.values :
        Array.from({length: 300}, (_, j) => data.values[Math.round(j * (data.values.length - 1) / 299)]);
    const [width, height, left, right, top, bottom] = [680, 315, 86, 24, 42, 59];
    const svg = svgEl('svg', {viewBox: `0 0 ${width} ${height}`, role: 'group', 'aria-label': data.name});
    plot.append(svg);
    draw(svg, 'rect', {width, height, fill: '#171f1b'});
    const label = (x, y, value, attrs = {}) =>
        draw(svg, 'text', {x, y, fill: '#d2e0d8', 'font-size': 12, 'font-family': 'sans-serif', ...attrs}, value);
    label(left, 23, data.name, {'font-size': 15});
    let minX = data.values[0].x, maxX = minX;
    let minY = data.kind === 'bars' ? 0 : data.values[0].y, maxY = minY;
    for (const point of data.values) {
        minX = Math.min(minX, point.x);
        maxX = Math.max(maxX, point.x);
        minY = Math.min(minY, point.y, point.fitted ?? point.y);
        maxY = Math.max(maxY, point.y, point.fitted ?? point.y);
    }
    if (minX === maxX) { minX -= .5; maxX += .5; }
    else if (data.kind === 'bars') { minX -= .5; maxX += .5; }
    if (minY === maxY) {
        const padding = Math.abs(minY) / 10 || .5;
        minY -= padding;
        maxY += padding;
    }
    const x = value => left + (value - minX) / (maxX - minX) * (width - left - right);
    const y = value => height - bottom - (value - minY) / (maxY - minY) * (height - top - bottom);
    const tick = value => Number(value.toPrecision(4)).toLocaleString(undefined, {maximumSignificantDigits: 4});
    function ticks(minimum, maximum, whole) {
        const step = whole ? Math.max(1, Math.ceil((maximum - minimum) / 4)) : (maximum - minimum) / 4;
        const first = whole ? Math.ceil(minimum) : minimum;
        const values = [];
        for (let j = 0; j <= 4 && first + j * step <= maximum + 1e-10; j++) values.push(first + j * step);
        if (whole && values.length <= 1 && Number.isInteger(maximum) && maximum !== values[0]) values.push(maximum);
        return values;
    }
    const bars = data.kind === 'bars';
    for (const yy of ticks(minY, maxY, bars)) {
        draw(svg, 'line', {x1: left, x2: width - right, y1: y(yy), y2: y(yy), stroke: '#45584d'});
        label(left - 8, y(yy) + 4, tick(yy), {'text-anchor': 'end'});
    }
    for (const xx of ticks(minX, maxX, bars)) {
        label(x(xx), height - bottom + 20, tick(xx), {'text-anchor': 'middle'});
    }
    label((left + width - right) / 2, height - 12, data.xLabel, {'text-anchor': 'middle'});
    label(17, height / 2, data.yLabel, {'text-anchor': 'middle', transform: `rotate(-90 17 ${height / 2})`});
    if (minY < 0 && maxY > 0) draw(svg, 'line', {x1: left, x2: width - right, y1: y(0), y2: y(0), stroke: '#a5bba9'});
    function overlay(key, color, dashed) {
        const values = visible.filter(p => p[key] != null);
        if (!values.length) return;
        draw(svg, 'polyline', {points: values.map(p => `${x(p.x)},${y(p[key])}`).join(' '),
            fill: 'none', stroke: color, 'stroke-width': 1.8, 'stroke-dasharray': dashed ? '5 3' : 'none'});
        if (dashed) label(width - right, 23, 'Dashed: fitted', {fill: color, 'text-anchor': 'end'});
    }
    if (data.kind === 'line') overlay('y', '#96e5ad', false);
    overlay('fitted', '#f2c07c', true);
    for (const p of visible) {
        const size = Math.max(1, Math.min(20, (width - left - right) * .75 / (maxX - minX)));
        const description = `${p.label ? p.label + ' · ' : ''}${data.xLabel}: ${tick(p.x)} · ${data.yLabel}: ${tick(p.y)}`;
        const shape = data.kind === 'bars'
            ? draw(svg, 'rect', {x: x(p.x) - size / 2, y: y(p.y), width: size, height: y(minY) - y(p.y)})
            : draw(svg, 'circle', {cx: x(p.x), cy: y(p.y), r: 3});
        shape.setAttribute('fill', '#96e5ad');
        shape.setAttribute('tabindex', '0');
        shape.setAttribute('aria-label', description);
        shape.append(svgEl('title', {}, description));
        for (const event of ['focus', 'pointerenter']) shape.addEventListener(event, () => {
            $('scientificPoint').textContent = description;
        });
    }
    if (visible.length < data.values.length) label(width - right, height - 30,
        `${visible.length} plotted points of ${count(data.values.length)}`, {'text-anchor': 'end'});
    $('exportScientificGraph').disabled = false;
}

function renderPrimary(view, matchingWords, selection) {
    const panel = $('scientificMatches');
    const box = $('scientificMatchTable');
    box.replaceChildren();
    panel.hidden = !matchingWords && !view.primary;
    if (panel.hidden) return;
    if (matchingWords) {
        const hits = matchingWords.reduce((sum, word) => sum + word.count, 0);
        const label = selection.selected_words.length ? 'Selected words' : `Words matching “${selection.query.trim()}”`;
        const heading = `${label} · ${count(hits)} ${hits === 1 ? 'use' : 'uses'}`;
        $('scientificMatchesHeading').textContent = heading;
        box.append(ctTable(['Word', 'Times used'], matchingWords.slice(0, 20).map(r => [r.item, r.count])));
        if (matchingWords.length > 20) box.append(element('p', `Showing 20 of ${count(matchingWords.length)} words.`, 'fine'));
    } else {
        $('scientificMatchesHeading').textContent = view.primary.heading;
    }
    const showBaseForms = matchingWords && $('scientificFeature').value === 'annotation' && view.primary;
    if (showBaseForms && view.primary.rows.length === matchingWords.length &&
        view.primary.rows.every(([word, uses], i) => word === matchingWords[i].item && uses === matchingWords[i].count)) {
        box.append(element('p', 'These words are already in their base form.', 'fine'));
        return;
    }
    if (view.primary && (!matchingWords || showBaseForms)) {
        if (matchingWords) box.append(element('h4', view.primary.heading));
        box.append(view.primary.rows.length
            ? ctTable(view.primary.headers ?? ['Word', 'Times used'], view.primary.rows.slice(0, 20))
            : element('p', 'No base forms are available for the matching words.', 'fine'));
        if (view.primary.rows.length > 20) box.append(element('p', `Showing 20 of ${count(view.primary.rows.length)} rows.`, 'fine'));
    }
}

function renderScientific() {
    if (!scientificResult) return;
    const view = scientificView(scientificResult, $('scientificFeature').value);
    const chartSelect = $('scientificChart');
    chartSelect.replaceChildren(...view.charts.map((c, i) => new Option(c.name, String(i))));
    $('scientificChartField').hidden = view.charts.length <= 1;
    renderPrimary(view, scientificResult.lexical.matching_word_frequencies, scientificResult.selection);
    $('scientificSummary').hidden = !view.summary.length;
    metrics('scientificSummary', view.summary);
    const segmentation = scientificResult.warnings.find(warning => warning.startsWith('ICU dictionary segmentation'));
    $('scientificNotes').textContent = segmentation
        ? view.notes + ' ICU dictionary segmentation was applied. Review boundaries or use pre-segmented text for validated counts.'
        : view.notes;
    $('scientificMethods').hidden = !(view.method || view.details?.length);
    $('scientificMethodText').textContent = view.method || '';
    $('scientificExtraMetrics').hidden = !view.details?.length;
    metrics('scientificExtraMetrics', view.details || []);
    chartSelect.onchange = () => drawScientific(view.charts[Number(chartSelect.value)]);
    drawScientific(view.charts[0]);
}

$('runScientific').addEventListener('click', () => run(async () => {
    clearScientific();
    $('scientificStatus').textContent = 'Calculating…';
    const revision = scientificRevision;
    const target = $('scientificCorpus').value;
    const settings = input();
    const reference = $('scientificReference').files[0];
    const referenceLanguage = $('scientificReferenceLanguage').value.trim() || 'und';
    const parameters = Object.fromEntries(Object.entries(scientificSettings)
        .map(([id, name]) => [name, $(id).value === '' ? null : Number($(id).value)]));
    if (Object.values(parameters).some(v => v == null)) {
        $('scientificStatus').textContent = 'Fill in each numeric setting.';
        return;
    }
    parameters.test_fraction /= 100;
    const options = { ...parameters, annotate: $('scientificAnnotate').checked || $('scientificFeature').value === 'annotation',
        ...scientificFilterInput(), selected_words: [...chosenScientificWords]};
    try {
        const corpus = await scientificInput(settings, target);
        const request = {...corpus, ...options};
        if (reference) {
            if (reference.size > 8000000) throw Error('The reference file is too large.');
            request.reference_text = new TextDecoder('utf-8', {fatal: true}).decode(await reference.arrayBuffer());
            request.reference_language = referenceLanguage;
        }
        const result = await api('/api/scientific', request);
        if (revision !== scientificRevision) return;
        const selection = result.selection;
        result.labels = {target: corpus.name, reference: reference?.name ?? null};
        scientificResult = result;
        $('scientificStatus').textContent = '';
        const filters = selection.query
            ? `${count(selection.retained_segments)} of ${count(selection.source_segments)} sentences or lines match`
            : `${count(selection.source_segments)} sentences or lines`;
        const tokenLabel = `${count(result.lexical.tokens)} words in those sentences or lines`;
        $('scientificOverview').textContent = `${corpus.name} · ${filters} · ${tokenLabel}.`;
        $('scientificResults').hidden = false;
        $('exportScientific').disabled = false;
        renderScientific();
    } catch (error) {
        if (revision !== scientificRevision) return;
        $('scientificStatus').textContent = error.message;
        throw error;
    }
}));

$('exportScientific').addEventListener('click', () => {
    if (scientificResult) download('langlab-scientific-results.json', JSON.stringify(scientificResult, null, 2), 'application/json');
});
$('exportScientificGraph').addEventListener('click', () => {
    const svg = $('scientificPlot').querySelector('svg');
    if (svg) download('langlab-scientific-chart.svg', new XMLSerializer().serializeToString(svg), 'image/svg+xml');
});
$('scientificFeature').addEventListener('change', renderScientific);
$('scientificFilterMode').addEventListener('change', () => {
    $('scientificRegexHelp').hidden = $('scientificFilterMode').value !== 'regex';
    clearScientific();
    queueScientificWords();
});
$('scientificFilterQuery').addEventListener('input', () => {
    clearScientific();
    queueScientificWords();
});
$('scientificCorpus').addEventListener('change', () => {
    clearScientific();
    queueScientificWords();
});
for (const button of document.querySelectorAll('[data-scientific-pattern]')) {
    button.addEventListener('click', () => {
        $('scientificFilterQuery').value = button.dataset.scientificPattern;
        $('scientificFilterQuery').dispatchEvent(new Event('input'));
    });
}
for (const id of [...Object.keys(scientificSettings), 'scientificAnnotate',
    'scientificReference', 'scientificReferenceLanguage']) {
    $(id).addEventListener('change', clearScientific);
}
const savedCorpusObserver = new MutationObserver(updateScientificCorpora);
savedCorpusObserver.observe($('savedCorpusOptions'), {childList: true});
savedCorpusObserver.observe($('libraryBox'), {attributes: true, attributeFilter: ['hidden']});
updateScientificCorpora();
