import json,shutil,threading,unittest
from http.server import ThreadingHTTPServer

class LogDiceBrowserTests(unittest.TestCase):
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
                page.locator('button[data-area="Corpus library"]').click();page.locator('#corpus').fill('x y x y. x z.');page.locator('button[data-area="Search and concordance"]').click();page.locator('#ctTool').select_option('collocates');page.locator('#ctQuery').fill('x');page.locator('#ctWindow').fill('1');page.locator('#ctWindowRight').fill('1');page.locator('#ctAssociationSort').select_option('event_logdice');page.locator('#ctRun').click();expect(page.locator('#ctResults')).to_contain_text('Event logDice');expect(page.locator('#ctResults tbody tr').first).to_contain_text('y');expect(page.locator('#ctInfo')).to_contain_text('Token-marginal logDice');expect(page.locator('#ctExport')).to_be_enabled()
            finally:browser.close();server.shutdown();server.server_close();thread.join()
    def exercise(self,page,expect):
        expect(page.locator('#variationLab')).to_have_attribute('data-variation-ready','true');page.locator('#lvExample').click();page.locator('#ldRun').click();expect(page.locator('#ldStatus')).to_have_text('Calculation complete.');expect(page.locator('svg[aria-label="LogDice comparison chart"]')).to_be_visible();expect(page.locator('#ldResults')).to_contain_text('Worked calculation')
        with page.expect_download() as downloaded:page.locator('#ldExport').click()
        r=json.loads(downloaded.value.path().read_text());self.assertEqual(len(r['groups']),8);self.assertEqual(r['node'],'colour');self.assertEqual(r['collocate'],'color')
        page.locator('#ldGroup').select_option('region_period');page.locator('#lvFilterRegion').select_option('Ontario');expect(page.locator('#ldExport')).to_be_disabled();page.locator('#ldRun').click();expect(page.locator('#ldStatus')).to_have_text('Calculation complete.');expect(page.locator('#ldResults')).to_contain_text('Historical changes');page.locator('#ldMeasure').select_option('event_logdice');expect(page.locator('#ldResults')).to_contain_text('Bounded pair-event logDice')
        with page.expect_download() as downloaded:page.locator('#ldExport').click()
        r=json.loads(downloaded.value.path().read_text());self.assertEqual(len(r['groups']),2);self.assertEqual([g['count'] for g in r['groups']],[1,1]);self.assertAlmostEqual(r['changes'][0]['logdice_change'],14+__import__('math').log2(2/4)-r['groups'][0]['logdice'])
        with page.expect_download() as downloaded:page.locator('#ldCSV').click()
        self.assertIn('Ontario',downloaded.value.path().read_text());page.locator('#ldMin').fill('2');page.locator('#ldRun').click();expect(page.locator('#ldStatus')).to_have_text('Calculation complete.');expect(page.locator('#ldResults')).to_contain_text('n/a');page.locator('#ldNode').fill('colour centre');page.locator('#ldRun').click();expect(page.locator('#ldStatus')).to_contain_text('exactly one token')
