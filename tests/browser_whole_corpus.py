"""Exercise the whole corpus selection and analytics over a real local HTTP service."""
import csv, io, shutil, tempfile, threading, unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import library
import corpus_batch as batch
from test_catalogue import PROFILE

class WholeBrowserTests(unittest.TestCase):
    def test_select_whole_and_extract(self):
        from playwright.sync_api import sync_playwright,expect
        from app import Handler
        with tempfile.TemporaryDirectory() as tmp, patch.object(library,'DB',Path(tmp)/'db.sqlite3'),sync_playwright() as pw:
            token,_=library.sign_in({'username':'whole-browser','password':'test password',**PROFILE},True)
            with patch.object(batch,'VOLUME_DOCS',1):
                ids=batch.save_volumes('Complete fixture','en',[{'name':'one','text':'Cat runs. '*2100+'Final first.'},{'name':'two','text':'Dog runs. '*1200+'Final second.'}],{'id':'browser','version':'1','language':'en','tokenisation':'unicode'},token,folder_name='Downloaded corpora')['ids']
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
            browser=pw.chromium.launch(headless=True,executable_path=shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage'])
            try:
                context=browser.new_context(viewport={'width':1400,'height':1000},accept_downloads=True);context.add_cookies([{'name':'langlab_session','value':token,'url':base,'httpOnly':True,'sameSite':'Strict'}]);page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                page.goto(base+'/',wait_until='domcontentloaded');expect(page.locator('#savedCorpusOptions option')).to_have_count(1,timeout=20000)
                page.locator('#savedCorpora').select_option('whole:'+str(ids[0]));expect(page.locator('#activeCorpusStatus')).to_contain_text('2 documents');expect(page.locator('#status')).to_have_text('Whole corpus analysed.',timeout=20000)
                expect(page.locator('#metrics')).to_contain_text('6,604');expect(page.locator('#corpus')).to_have_value('');expect(page.locator('#corpus')).to_have_attribute('readonly','')
                page.locator('button[data-area="Data Analytics Lab"]').click();page.locator('#daCorpus').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.',timeout=20000);expect(page.locator('#daResults')).to_contain_text('all 3,302 segments were analysed');expect(page.locator('#daCSV')).to_have_attribute('readonly','')
                page.locator('[data-stage="manage"]').click();page.locator('#daSQL').fill('SELECT COUNT(*) AS n, SUM(tokens) AS tokens FROM dataset');page.locator('#daRunSQL').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.',timeout=20000);expect(page.locator('#daResults')).to_contain_text('3302');expect(page.locator('#daResults')).to_contain_text('6604')
                page.locator('[data-stage="visual"]').click()
                with page.expect_download() as downloaded:page.locator('#daDownloadCSV').click()
                with downloaded.value.path().open() as f:self.assertEqual(sum(1 for _ in csv.reader(f)),3303)
                self.assertEqual(errors,[])
            finally:browser.close();server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
