"""Mandatory full-app analytics browser test, also usable on the isolated component fixture."""
import json,shutil,threading,unittest
from http.server import ThreadingHTTPServer

class AnalyticsBrowserTests(unittest.TestCase):
    def test_workflow(self):
        from playwright.sync_api import sync_playwright,expect
        from app import Handler
        with sync_playwright() as pw:
            exe=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            browser=pw.chromium.launch(headless=True,**({'executable_path':exe} if exe else {}))
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
            try:
                page=browser.new_page(viewport={'width':1400,'height':1000},accept_downloads=True)
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                page.goto(base+'/',wait_until='domcontentloaded')
                page.locator('button[data-area="Data Analytics Lab"]').click()
                self.exercise(page,expect)
                page.close()
            finally:browser.close();server.shutdown();server.server_close();thread.join()

    def exercise(self,page,expect):
        expect(page.locator('#analyticsLab')).to_have_attribute('data-analytics-ready','true',timeout=15000)
        expect(page.locator('#daBoot')).to_be_hidden()
        page.locator('#daInspect').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.',timeout=20000)
        expect(page.locator('svg[aria-label="Empirical distribution · length"]')).to_be_visible()
        page.locator('[data-stage="manage"]').click();page.locator('#daSQL').fill('SELECT class, COUNT(*) AS n FROM dataset GROUP BY class ORDER BY class');page.locator('#daRunSQL').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.');expect(page.locator('#daResults')).to_contain_text('Returned rows');expect(page.locator('#daAdopt')).to_be_enabled()
        page.locator('[data-stage="model"]').click();page.locator('#daTrain').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.',timeout=20000)
        expect(page.locator('svg[aria-label="Precision–recall curve"]')).to_be_visible();expect(page.locator('svg[aria-label="KNN neighbour map"]')).to_be_visible();expect(page.locator('#daResults')).to_contain_text('Multiclass accuracy');expect(page.locator('#daResults')).to_contain_text('Neighbour calculation')
        page.locator('#daAuditRow').select_option(index=1);expect(page.locator('svg[aria-label="KNN neighbour map"]')).to_be_visible()
        page.locator('#daThreshold').focus();page.locator('#daThreshold').press('End');expect(page.locator('#daTVal')).to_have_text('1.00')
        page.locator('[data-stage="visual"]').click()
        with page.expect_download() as downloaded:page.locator('#daDownloadJSON').click()
        r=json.loads(downloaded.value.path().read_text());self.assertEqual(r['model']['result']['pr']['threshold'],1);self.assertEqual(r['model']['result']['accuracy'],1);self.assertEqual(len(r['model']['result']['audit']),4);self.assertEqual(len(r['model']['result']['train_rows']),8)
        for id,filename in [('daPython','langlab-audit.py'),('daR','langlab-audit.R'),('daDownloadCSV','langlab-data.csv')]:
            with page.expect_download() as downloaded:page.locator('#'+id).click()
            self.assertEqual(downloaded.value.suggested_filename,filename);self.assertGreater(downloaded.value.path().stat().st_size,20)
        page.locator('[data-stage="model"]').click();page.locator('[data-mode="pr"]').click();page.locator('#daThreshold').press('Home');page.locator('#daTrain').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.');expect(page.locator('svg[aria-label="Precision–recall curve"]')).to_be_visible();expect(page.locator('svg[aria-label="KNN neighbour map"]')).to_have_count(0)
        page.locator('[data-stage="collect"]').click();page.locator('#daCSV').fill('x,class\n1,A\n2,B');page.locator('#daInspect').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.');page.locator('[data-stage="manage"]').click();page.locator('#daSQL').fill('SELECT * FROM dataset WHERE x>1');page.locator('#daRunSQL').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.');page.locator('#daAdopt').click();expect(page.locator('#daStatus')).to_have_text('Calculation complete.');expect(page.locator('#daCSV')).to_have_value('x,class\n2.0,B\n')
