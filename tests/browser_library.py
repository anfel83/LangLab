"""Account, navigation and editing workflow against a temporary local library."""
import os
import uuid

from playwright.sync_api import expect, sync_playwright

url = os.environ.get('LANGLAB_URL', 'http://127.0.0.1:8766')
name = 'editor_' + uuid.uuid4().hex[:8]
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/google-chrome'))
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator('#status')).to_contain_text('Sample analysed')
    page.locator('#savedCorpora').select_option('sample:alice')
    page.locator('#openCorpus').click()
    expect(page.locator('#metrics')).to_contain_text('26,688')

    page.locator('#accountMenuLabel').click()
    page.locator('#showRegistration').click()
    page.locator('#authUser').fill(name)
    page.locator('#authPass').fill('browser password')
    page.locator('#registerAge').fill('24')
    page.locator('#registerUniversity').fill('Example University')
    page.locator('#registerStudyField').fill('Corpus linguistics')
    page.locator('#register').click()
    expect(page.locator('#registerCountry')).to_be_focused()
    page.locator('#registerCountry').fill('Germany')
    page.locator('#register').click()
    expect(page.locator('#accountMenuLabel')).to_have_text(name)
    expect(page.locator('#accountSettings')).not_to_be_visible()
    response = page.request.post(url + '/api/library/admin/registrations', data={})
    assert response.status == 403
    page.locator('#accountMenuLabel').click()
    page.locator('#privacySettings summary').click()
    page.locator('#hideUsername').check()
    expect(page.locator('#accountMenuLabel')).to_have_text('Account')
    page.locator('#currentPassword').fill('browser password')
    page.locator('#newPassword').fill('another browser password')
    page.locator('#passwordSettings button').click()
    expect(page.locator('#accountStatus')).to_contain_text('Password changed')
    page.locator('#accountMenuLabel').click()

    page.locator('#corpus').fill('😀 The cat sleeps. The dog runs.')
    page.locator('#corpusName').fill('My edited corpus')
    page.locator('#saveWorkingCorpus').click()
    expect(page.locator('#editorHeading')).to_have_text('My edited corpus')
    page.locator('#highlightPreview').evaluate("""preview => {
        const node = preview.firstChild, offset = node.textContent.indexOf('cat');
        const range = document.createRange();
        range.setStart(node, offset);
        range.setEnd(node, offset + 3);
        document.getSelection().removeAllRanges();
        document.getSelection().addRange(range);
    }""")
    page.locator('#addHighlight').click()
    expect(page.locator('#highlightPreview mark')).to_have_text('cat')
    page.locator('#editText').fill('😀 Now the cat sleeps. The dog runs.')
    page.locator('#saveDocument').click()
    expect(page.locator('#editorStatus')).to_have_text('Document saved.')
    expect(page.locator('#highlightPreview mark')).to_have_text('cat')
    page.get_by_text('Rename or move corpus', exact=True).click()
    page.locator('#editCorpusName').fill('Renamed corpus')
    page.locator('#saveCorpusDetails').click()
    expect(page.locator('#editorHeading')).to_have_text('Renamed corpus')

    page.reload()
    expect(page.locator('#libraryBox')).to_be_visible()
    expect(page.locator('#accountMenuLabel')).to_have_text('Account')
    page.locator('#savedCorpora').select_option(label='Renamed corpus (single)')
    page.locator('#openCorpus').click()
    expect(page.locator('#editText')).to_have_value('😀 Now the cat sleeps. The dog runs.')
    expect(page.locator('#highlightPreview mark')).to_have_text('cat')
    page.get_by_role('button', name='Remove highlight: cat').click()
    expect(page.locator('#highlightPreview mark')).to_have_count(0)

    page.locator('#savedCorpora').select_option('example:parallel')
    page.locator('#openCorpus').click()
    expect(page.locator('#parallelPanel')).to_be_visible()
    expect(page.locator('#editDocument option')).to_have_count(2)
    page.locator('#accountMenuLabel').click()
    page.locator('#logout').click()
    expect(page.locator('#accountStatus')).to_have_text('Signed out.')
    expect(page.locator('#savedCorpusOptions option')).to_have_count(0)
    expect(page.locator('#corpusEditor')).not_to_be_visible()
    page.locator('#authUser').fill(name)
    page.locator('#authPass').fill('another browser password')
    page.locator('#login').click()
    expect(page.locator('#libraryBox')).to_be_visible()
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors, errors
    browser.close()
    print('Account menu, privacy, password, corpus picker, document editing and saved highlights passed.')
