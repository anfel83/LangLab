"""Optional browser smoke test. Run with local server + playwright installed."""
import os, json, math
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
url=os.environ.get('LANGLAB_URL','http://127.0.0.1:8765')
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'))
    page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(url);expect(page.locator('#status')).to_contain_text('Sample analysed')
    expect(page.locator('#metrics')).to_contain_text('488')
    expect(page.locator('#frequency svg')).to_be_visible()
    page.locator('#train').click();expect(page.locator('#status')).to_contain_text('Model trained',timeout=30000)
    page.locator('#compare').click();expect(page.locator('#status')).to_contain_text('Compared dog and wolf')
    expect(page.locator('#semanticEvidence')).to_contain_text('Cosine scores across runs')
    page.locator('#semanticDetails summary').click()
    expect(page.locator('#semanticCalculation')).to_contain_text('Training seed 42')
    expect(page.locator('#uncertainty')).to_contain_text('sample SD')
    expect(page.locator('#projection svg circle').first).to_be_visible()
    with page.expect_download() as info: page.locator('#export').click()
    export=json.loads(Path(info.value.path()).read_text());assert export['analysis']['tokens']==488 and export['comparison']['a']=='dog' and len(export['comparison']['runs'])==3
    comparison = export['comparison']
    a = comparison['calculation']['vector_a']
    b = comparison['calculation']['vector_b']
    expected = math.fsum(x*y for x,y in zip(a,b)) / (math.hypot(*a)*math.hypot(*b))
    assert math.isclose(comparison['similarity'], expected, abs_tol=1e-14)
    assert math.isclose(comparison['euclidean'], math.dist(a,b), abs_tol=1e-14)
    with page.expect_download() as info: page.locator('#csv').click()
    assert Path(info.value.path()).read_text().startswith('rank,word,count,per_million')
    if os.environ.get('SCREENSHOT'):page.screenshot(path=os.environ['SCREENSHOT'],full_page=True)
    page.locator('#b').fill('nonexistentword');page.locator('#compare').click();expect(page.locator('#status')).to_contain_text('Out of model vocabulary')
    expect(page.locator('#scores strong')).to_have_text(['—','—','—'])
    page.locator('#savedCorpora').select_option('sample:de');page.locator('#openCorpus').click();expect(page.locator('#status')).to_contain_text('Sample analysed');expect(page.locator('#compare')).to_be_disabled()
    page.locator('#savedCorpora').select_option('sample:zh');page.locator('#openCorpus').click();expect(page.locator('#status')).to_contain_text('Sample analysed');expect(page.locator('#mode')).to_have_value('segmented')
    page.locator('#train').click();expect(page.locator('#status')).to_contain_text('Model trained',timeout=30000)
    page.locator('#compare').click();expect(page.locator('#status')).to_contain_text('Compared 狗 and 狼')
    page.locator('#upload').set_input_files({'name':'test.txt','mimeType':'text/plain','buffer':b'cat cat dog\ncat bird'})
    expect(page.locator('#compare')).to_be_disabled();page.locator('#mode').select_option('unicode');page.locator('#analyse').click();expect(page.locator('#status')).to_contain_text('Corpus analysis complete');expect(page.locator('#metrics')).to_contain_text('5')
    page.locator('#filter').fill('bird');expect(page.locator('#frequencyRows')).to_contain_text('bird');expect(page.locator('#frequencyRows')).not_to_contain_text('cat')
    page.locator('#corpus').fill('!!!');page.locator('#analyse').click();expect(page.locator('#status')).to_contain_text('No tokens found')
    page.locator('#corpus').fill('solo. solo. cat dog. cat dog.')
    page.locator('#train').click();expect(page.locator('#status')).to_contain_text('Model trained',timeout=30000)
    page.locator('#a').fill('solo');page.locator('#b').fill('dog')
    page.locator('#compare').click();expect(page.locator('#status')).to_contain_text('No learned vector')
    expect(page.locator('#scores strong')).to_have_text(['—','—','—'])
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors,errors
    browser.close();print('Browser workflow passed: samples, training, compare, exports, OOV, switching, import, filter, invalid input, mobile overflow, JS errors.')
