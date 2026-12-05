"""Local browser workflow against an isolated database and synthetic download fixture."""
import os, sys, tempfile, threading
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Handler
import library, catalogue
from test_catalogue import ARTICLES, FIXTURE, WIKI_FIXTURE
from playwright.sync_api import sync_playwright, expect

def read_fixture(url):
    return WIKI_FIXTURE if url.startswith('https://datasets-server.huggingface.co/rows?') else FIXTURE


with tempfile.TemporaryDirectory() as tmp, patch.object(library,'DB',Path(tmp)/'test.sqlite3'), patch.object(catalogue,'download',side_effect=read_fixture):
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='domcontentloaded')
            expect(page.locator('#status')).to_contain_text('Sample analysed')
            page.locator('#cataloguePanel summary').first.click()
            expect(page.locator('#catalogueCount')).to_contain_text('80 of 80')
            page.locator('#catalogueSearch').fill('French')
            expect(page.locator('#catalogueChoice option[value="ud-fr_gsd"]')).to_have_count(1)
            page.locator('#catalogueChoice').select_option('ud-fr_gsd')
            page.locator('#catalogueImport').click()
            expect(page.locator('#catalogueStatus')).to_contain_text('Sign in')
            page.locator('#showRegistration').click()
            for id,value in {'authUser':'tester','authPass':'test password','registerAge':'25','registerUniversity':'Test University','registerCountry':'Germany','registerStudyField':'Linguistics'}.items(): page.locator('#'+id).fill(value)
            page.locator('#register').click()
            expect(page.locator('#signedIn')).to_contain_text('tester')
            page.locator('#catalogueImport').click();expect(page.locator('#catalogueStatus')).to_contain_text('Review the licence')
            page.locator('#catalogueAccepted').check();page.locator('#catalogueImport').click()
            expect(page.locator('#catalogueStatus')).to_contain_text('Saved to your library')
            page.locator('#openCorpus').click();expect(page.locator('#corpus')).to_have_value('Cats run.\n')
            page.locator('#corpusSource summary').click();expect(page.locator('#corpusSourceDetails')).to_contain_text('source_sha256')
            page.locator('#analyse').click();expect(page.locator('#status')).to_contain_text('Corpus analysis complete')
            page.locator('#catalogueSearch').fill('Wikipedia French')
            page.locator('#catalogueChoice').select_option('hf-wikipedia-fr')
            page.locator('#catalogueStartArticle').fill('5')
            page.locator('#catalogueArticleCount').fill('2')
            page.locator('#catalogueAccepted').check();page.locator('#catalogueImport').click()
            expect(page.locator('#catalogueStatus')).to_contain_text('Saved to your library')
            page.locator('#openCorpus').click()
            expect(page.locator('#corpus')).to_have_value('\n\n'.join(ARTICLES))
            expect(page.locator('#corpusSourceDetails')).to_contain_text('Original Wikipedia articles')
            expect(page.locator('#corpusSourceDetails').get_by_text('Article 1', exact=True)).to_have_attribute('href', 'https://fr.wikipedia.org/wiki/Article_1')
            page.locator('#catalogueSearch').fill('OPUS');page.locator('#catalogueChoice').select_option('opus')
            page.locator('#catalogueManual summary').click()
            for id,value in {'catalogueLocalName':'Local extract','catalogueDatasetURL':'https://opus.nlpl.eu/corpora','catalogueVersion':'test','catalogueLicence':'test fixture','catalogueLanguage':'zh'}.items():page.locator('#'+id).fill(value)
            page.locator('#catalogueMode').select_option('segmented')
            page.locator('#catalogueFiles').set_input_files({'name':'test.txt','mimeType':'text/plain','buffer':'猫 跑\n狗 跑'.encode()})
            page.locator('#catalogueManualAccepted').check();page.locator('#catalogueLocalImport').click()
            expect(page.locator('#catalogueStatus')).to_contain_text('Saved to your library')
            page.locator('#openCorpus').click();expect(page.locator('#mode')).to_have_value('segmented')
            expect(page.locator('#corpus')).to_have_value('猫 跑\n狗 跑')
            assert not errors,errors
            browser.close()
            print('Catalogue browser workflow passed with synthetic download fixture.')
    finally:server.shutdown();server.server_close();thread.join()
