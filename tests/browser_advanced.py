"""Run against an isolated LangLab server. No Stanza needed for distribution."""
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'), args=['--no-sandbox'])
    page=browser.new_page(accept_downloads=True)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(os.environ.get('LANGLAB_URL','http://127.0.0.1:8766'))
    page.get_by_text('Sample analysed. Train a model to explore semantics.').wait_for()
    page.locator('#advancedPanel summary').click()
    page.select_option('#advTool','distribution')
    page.fill('#advNode','dog')
    page.click('#advRun')
    page.locator('#advExport:not([disabled])').wait_for()
    assert '5 occurrences' in page.locator('#advInfo').inner_text()
    assert page.locator('#advResults table').count()==1
    with page.expect_download() as download:
        page.click('#advExport')
    assert download.value.suggested_filename=='langlab-advanced.json'
    page.fill('#advNode','wolf')
    assert page.locator('#advExport').is_disabled()
    assert not errors,errors
    browser.close()
