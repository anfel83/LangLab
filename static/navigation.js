'use strict';

// Theme preference belongs to this browser and does not require an account.
const themeToggle = document.getElementById('themeToggle');
let currentTheme = 'light';
try { if (localStorage.getItem('langlab-theme') === 'dark') currentTheme = 'dark'; } catch (_) {}
function applyTheme(theme) {
    currentTheme = theme;
    document.documentElement.dataset.theme = theme;
    themeToggle.textContent = theme === 'dark' ? 'Light mode' : 'Dark mode';
    themeToggle.setAttribute('aria-pressed', String(theme === 'dark'));
}
applyTheme(currentTheme);
themeToggle.addEventListener('click', () => {
    applyTheme(currentTheme === 'dark' ? 'light' : 'dark');
    try { localStorage.setItem('langlab-theme', currentTheme); } catch (_) {}
});

// Show the chosen task in the wide workbench.
const workbench = document.querySelector('.workspace');
const sidebar = document.querySelector('main > aside');
const corpusPanel = document.getElementById('corpus').closest('section');
const libraryPanel = document.getElementById('library');
const modelPanel = document.getElementById('train').closest('section');
const editorPanel = document.getElementById('corpusEditor');
workbench.insertBefore(libraryPanel, editorPanel);
workbench.insertBefore(corpusPanel, editorPanel);
workbench.insertBefore(modelPanel, document.getElementById('semanticComparison'));
sidebar.hidden=true;
document.body.classList.add('workbench-ready');
const toolGroups = [
    ['Corpus library', ['Corpus library', 'Corpus text']],
    ['Corpus results', ['Corpus overview', 'Word frequency', 'Rank–frequency distribution', 'Frequency table', 'N-grams']],
    ['Search and concordance', ['Search & corpus tools']],
    ['Scientific analysis', ['Scientific analysis']],
    ['Research question', ['Research question']],
    ['Learner corpora', ['Learner corpus analysis']],
    ['Parallel corpora', ['Parallel corpora']],
    ['Compare corpora', ['Compare corpora']],
    ['Grammar and dependencies', ['Grammatical corpus tools', 'Universal Dependencies']],
    ['Phonology', ['Phonology · IPA transcription']],
    ['Semantic analysis', ['Make a word model', 'Semantic comparison', 'Hugging Face comparison', 'Semantic map · PCA']],
    ['Resource Manager', ['Resource Manager']],
    ['Statistical NLP Lab', ['Statistical NLP Lab']],
    ['Data Analytics Lab', ['Data Analytics Lab']],
    ['Language Variation Lab', ['Language Variation Lab']],
    ['Analysis provenance', ['Analysis provenance']],
];
const navigation = document.createElement('nav');
navigation.className = 'tool-navigation';
navigation.setAttribute('aria-label', 'Analysis tools');
const navigationLabel = document.createElement('label');
navigationLabel.htmlFor = 'workbenchTool';
navigationLabel.textContent = 'Analysis area';
const navigationSelect = document.createElement('select');
navigationSelect.id = 'workbenchTool';
for (const [label] of toolGroups) navigationSelect.append(new Option(label, label));
navigationLabel.append(navigationSelect);
const navigationTitle=document.createElement('div');
navigationTitle.className='tool-navigation-title';
const navigationHeading=document.createElement('strong');
navigationHeading.textContent='What would you like to explore?';
const navigationHint=document.createElement('p');
navigationHint.textContent='Choose an area to see its tools and results.';
navigationTitle.append(navigationHeading,navigationHint);
const navigationButtons=document.createElement('div');
navigationButtons.className='tool-navigation-buttons';
const areaButtons=[];
for (const [label] of toolGroups) {
    const button=document.createElement('button');
    button.type='button';button.textContent=label==='Semantic analysis'?'Word2Vec & semantics':label;button.dataset.area=label;
    button.addEventListener('click',()=>{navigationSelect.value=label;showWorkbenchArea();});
    navigationButtons.append(button);areaButtons.push(button);
}
navigation.append(navigationTitle,navigationButtons);
navigation.append(navigationLabel);
workbench.prepend(navigation);
const activeCorpusBanner=document.createElement('p');activeCorpusBanner.id='activeCorpusStatus';activeCorpusBanner.className='panel';activeCorpusBanner.setAttribute('role','status');navigation.after(activeCorpusBanner);
const corpusPreview=document.createElement('details');corpusPreview.className='panel';const previewHeading=document.createElement('summary');previewHeading.textContent='Preview active corpus';const previewText=document.createElement('pre');previewText.id='activeCorpusPreview';previewText.dir='auto';corpusPreview.append(previewHeading,previewText);activeCorpusBanner.after(corpusPreview);
for(const id of ['corpus','language'])document.getElementById(id).addEventListener('input',refreshActiveCorpus);
refreshActiveCorpus();

const panelsByGroup = new Map(toolGroups.map(([label]) => [label, []]));
const workbenchSections=[...workbench.children].flatMap(child=>child.matches('section.panel')?[child]:child.matches('.two')?[...child.children].filter(section=>section.matches('section.panel')):[]);
for (const section of workbenchSections) {
    const heading = section.querySelector('h2');
    if (!heading || section.id === 'corpusEditor' || section.id === 'parallelPanel') continue;
    const group = toolGroups.find(([, headings]) => headings.includes(heading.textContent.trim()));
    if (group) panelsByGroup.get(group[0]).push(section);
}
function showWorkbenchArea() {
    for (const button of areaButtons) {
        const selected=button.dataset.area===navigationSelect.value;
        button.classList.toggle('selected',selected);
        button.setAttribute('aria-pressed',String(selected));
    }
    for (const [name, panels] of panelsByGroup) {
        for (const panel of panels) panel.hidden = name !== navigationSelect.value;
    }
    for (const row of [...workbench.children].filter(child=>child.matches('.two'))) {
        const sections = [...row.children].filter(section=>section.matches('section.panel'));
        row.hidden = sections.length > 0 && sections.every(section => section.hidden);
    }
    document.body.dataset.area=navigationSelect.value;
}
navigationSelect.addEventListener('change', showWorkbenchArea);
document.querySelector('a[href="#library"]').addEventListener('click',()=>{navigationSelect.value='Corpus library';showWorkbenchArea();});
document.getElementById('parallelGoLibrary').addEventListener('click',()=>{navigationSelect.value='Corpus library';showWorkbenchArea();});
document.getElementById('learnerGoLibrary').addEventListener('click',()=>{navigationSelect.value='Corpus library';showWorkbenchArea();});
document.getElementById('discoverCorpusLink').addEventListener('click',()=>{navigationSelect.value='Corpus library';showWorkbenchArea();document.getElementById('cataloguePanel').open=true;});
document.getElementById('openCorpus').addEventListener('click',()=>{navigationSelect.value='Corpus library';showWorkbenchArea();});
showWorkbenchArea();
