"""Full-app browser test; exercise method also works with a routed component fixture."""
import json,shutil,threading,unittest
from http.server import ThreadingHTTPServer

class VariationBrowserTests(unittest.TestCase):
    def test_workflow(self):
        from playwright.sync_api import sync_playwright,expect
        from app import Handler
        with sync_playwright() as pw:
            exe=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            browser=pw.chromium.launch(headless=True,**({'executable_path':exe} if exe else {}))
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
            try:
                page=browser.new_page(viewport={'width':1400,'height':1000},accept_downloads=True)
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                page.goto(base+'/',wait_until='domcontentloaded');page.locator('button[data-area="Language Variation Lab"]').click();self.exercise(page,expect)
            finally:browser.close();server.shutdown();server.server_close();thread.join()
    def exercise(self,page,expect):
        expect(page.locator('#variationLab')).to_have_attribute('data-variation-ready','true');expect(page.locator('#lvBoot')).to_be_hidden()
        page.locator('#lvExample').click();expect(page.locator('#lvDocs details')).to_have_count(8)
        page.locator('#lvRun').click();expect(page.locator('#lvStatus')).to_have_text('Calculation complete.');expect(page.locator('svg[aria-label="Grouped normalised frequencies"]')).to_be_visible()
        with page.expect_download() as downloaded:page.locator('#lvExport').click()
        r=json.loads(downloaded.value.path().read_text());g=next(x for x in r['groups'] if x['label']=='Ontario');self.assertEqual(g['counts'],[5,2]);self.assertEqual(g['tokens'],9);self.assertAlmostEqual(g['rates'][0],5/9*1000000)
        page.locator('#lvHistorical').click();page.locator('#lvFilterRegion').select_option('Ontario');page.locator('#lvRun').click();expect(page.locator('#lvStatus')).to_have_text('Calculation complete.');expect(page.locator('svg[aria-label="Historical frequency trend"]')).to_be_visible();expect(page.locator('#lvResults')).to_contain_text('Historical changes')
        with page.expect_download() as downloaded:page.locator('#lvSave').click()
        saved=downloaded.value.path();p=json.loads(saved.read_text());self.assertEqual(p['settings']['filters']['region'],'Ontario')
        page.locator('#lvForms').fill('centre');expect(page.locator('#lvExport')).to_be_disabled();page.locator('#lvOpen').set_input_files(str(saved));expect(page.locator('#lvForms')).to_have_value('colour\ncolor');expect(page.locator('#lvFilterRegion')).to_have_value('Ontario');page.locator('#lvRun').click();expect(page.locator('#lvStatus')).to_have_text('Calculation complete.')
        with page.expect_download() as downloaded:page.locator('#lvCSV').click()
        self.assertIn('Ontario',downloaded.value.path().read_text())
        page.locator('#lvFiles').set_input_files({'name':'test.txt','mimeType':'text/plain','buffer':b'colour color colour'});expect(page.locator('#lvDocs details')).to_have_count(9);last=page.locator('#lvDocs details').last;last.locator('summary').click();last.locator('[data-field="region"]').fill('Ontario');last.locator('[data-field="year"]').fill('2020');page.locator('#lvRun').click();expect(page.locator('#lvStatus')).to_have_text('Calculation complete.')
        with page.expect_download() as downloaded:page.locator('#lvExport').click()
        r=json.loads(downloaded.value.path().read_text());g=next(x for x in r['groups'] if x['period']==2020);self.assertEqual(g['counts'],[5,2]);self.assertEqual(g['tokens'],8)
