"""Run against a loopback server backed by a temporary library for browser verification."""
import json
import os
from pathlib import Path
import uuid
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright

url = os.environ.get('LANGLAB_URL', 'http://127.0.0.1:8766')
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/google-chrome'))
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator('#status')).to_contain_text('Sample analysed')
    page.locator('#scientificCorpus').select_option('fr')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('French sample')
    expect(page.locator('#scientificPlot svg')).not_to_be_visible()
    page.locator('#scientificChartPanel > summary').click()
    expect(page.locator('#scientificPlot svg')).to_be_visible()
    page.locator('#scientificFeature').select_option('laws')
    page.locator('#scientificChart').select_option(label='Heaps vocabulary growth')
    page.locator('#scientificPlot circle').first.focus()
    expect(page.locator('#scientificPoint')).to_contain_text('Tokens read')
    with page.expect_download() as downloaded:
        page.locator('#exportScientificGraph').click()
    xml = ElementTree.parse(downloaded.value.path())
    assert xml.getroot().tag.endswith('svg')
    assert any(el.tag.endswith('polyline') for el in xml.iter())
    page.locator('#scientificFeature').select_option('prediction')
    expect(page.locator('#scientificSummary')).to_contain_text('Perplexity')
    with page.expect_download() as downloaded:
        page.locator('#exportScientific').click()
    result = json.loads(Path(downloaded.value.path()).read_text())
    model = result['information']['held_out']
    assert model['train_tokens'] + model['test_tokens'] == result['lexical']['tokens']
    assert len(model['surprisal']) == model['test_tokens']

    page.locator('#scientificCorpus').select_option('current')
    page.locator('#corpus').fill('Walk here. A walker. Cats walk.')
    page.locator('#scientificFilter summary').click()
    page.locator('#scientificFilterMode').select_option('whole')
    page.locator('#scientificFilterQuery').fill('walk')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('2 of 3 sentences or lines')
    page.locator('#scientificFilterMode').select_option('regex')
    expect(page.locator('#scientificRegexHelp')).to_be_visible()
    page.locator('[data-scientific-pattern]').first.click()
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('3 of 3 sentences or lines')
    page.locator('#scientificFilterQuery').fill('(')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificStatus')).to_contain_text('Invalid regular expression')
    expect(page.locator('#exportScientific')).to_be_disabled()
    page.locator('#scientificFilterQuery').fill('')
    page.locator('#scientificPanel details').nth(1).locator('summary').click()
    page.locator('#scientificReference').set_input_files({
        'name': 'reference.txt', 'mimeType': 'text/plain', 'buffer': b'Another text entirely.',
    })
    page.locator('#scientificFeature').select_option('information')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificSummary')).to_contain_text('JS divergence')
    expect(page.locator('#scientificSummary')).to_contain_text('∞')
    page.locator('#scientificReference').set_input_files([])
    page.locator('#language').fill('en')
    page.locator('#corpus').fill('Cats chase mice. The cats chased mice.')
    page.locator('#scientificFeature').select_option('annotation')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificNotes')).to_contain_text('lexical density', timeout=90000)
    expect(page.locator('#scientificMatchTable')).to_contain_text('cat')

    page.locator('#scientificCorpus').select_option('alice')
    page.locator('#scientificFilterMode').select_option('prefix')
    page.locator('#scientificFilterQuery').fill('alice')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('396 of 3,285 sentences or lines', timeout=90000)
    expect(page.locator('#scientificMatchesHeading')).to_contain_text('Words matching “alice”')
    page.locator('#scientificChartPanel > summary').click()
    expect(page.locator('#scientificPlot svg')).to_be_visible()
    with page.expect_download() as downloaded:
        page.locator('#exportScientific').click()
    annotated = json.loads(Path(downloaded.value.path()).read_text())['annotation']
    assert annotated['status'] == 'ok'
    assert annotated['eligible_words'] > 500
    assert any(row['item'] == 'Alice' for row in annotated['lemma_frequencies'])
    page.locator('#scientificCorpus').select_option('fr')
    page.locator('#scientificFilterQuery').fill('f')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('6 of 48 sentences or lines match', timeout=90000)
    expect(page.locator('#scientificMatchesHeading')).to_have_text('Words matching “f” · 6 uses')
    expect(page.locator('#scientificMatchTable tbody tr')).to_have_count(1)
    expect(page.locator('#scientificMatchTable')).to_contain_text('forêt')
    expect(page.locator('#scientificMatchTable')).not_to_contain_text('vivre')
    expect(page.locator('#scientificNotes')).to_contain_text('24 of 42')
    expect(page.locator('#scientificPlot svg')).not_to_be_visible()
    page.locator('#scientificFilterQuery').fill('')

    page.locator('#scientificCorpus').select_option('current')
    page.locator('#scientificFeature').select_option('lexical')
    page.locator('#corpus').fill('Fish swim. Fresh fish and flowers. Fruits are sweet. I like waffles.')
    page.locator('#scientificFilterQuery').fill('f')
    choices = page.locator('#scientificWordList')
    expect(choices.get_by_role('checkbox')).to_have_count(4)
    expect(choices.get_by_role('checkbox', name='fish')).to_be_visible()
    choices.get_by_role('checkbox', name='fish').check()
    page.locator('#runScientific').click()
    expect(page.locator('#scientificMatchesHeading')).to_have_text('Selected words · 2 uses')
    choices.get_by_role('checkbox', name='fresh').check()
    page.locator('#runScientific').click()
    expect(page.locator('#scientificMatchesHeading')).to_have_text('Selected words · 3 uses')
    expect(page.locator('#scientificMatchTable')).not_to_contain_text('flowers')
    page.locator('#scientificClearWords').click()
    page.locator('#runScientific').click()
    expect(page.locator('#scientificMatchesHeading')).to_have_text('Words matching “f” · 5 uses')
    page.locator('#scientificFilterQuery').fill('')

    page.locator('#accountMenuLabel').click()
    page.locator('#showRegistration').click()
    page.locator('#authUser').fill('science_' + uuid.uuid4().hex)
    page.locator('#authPass').fill('local browser test')
    page.locator('#registerAge').fill('24')
    page.locator('#registerUniversity').fill('Example University')
    page.locator('#registerCountry').fill('Germany')
    page.locator('#registerStudyField').fill('Corpus linguistics')
    page.locator('#register').click()
    expect(page.locator('#libraryBox')).to_be_visible()
    page.locator('#corpusName').fill('Saved test corpus')
    page.locator('#filesA').set_input_files([
        {'name': 'one.txt', 'mimeType': 'text/plain', 'buffer': b'The cat sleeps.'},
        {'name': 'two.txt', 'mimeType': 'text/plain', 'buffer': b'The dog sleeps.'},
    ])
    page.locator('#saveCorpus').click()
    page.locator('#scientificCorpus').select_option(label='Saved test corpus (single)')
    page.locator('#scientificFeature').select_option('lexical')
    page.locator('#runScientific').click()
    expect(page.locator('#scientificOverview')).to_contain_text('2 sentences or lines · 6 words')
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors, errors
    browser.close()
    print('Scientific browser workflow passed.')
