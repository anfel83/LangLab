"""Statistical NLP Lab end-to-end checks against the real loopback handler."""
import shutil,threading,unittest
from http.server import ThreadingHTTPServer

class StatisticalBrowserTests(unittest.TestCase):
    def test_workbench(self):
        from playwright.sync_api import sync_playwright,expect
        from app import Handler
        with sync_playwright() as pw:
            exe=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            browser=pw.chromium.launch(headless=True,**({'executable_path':exe} if exe else {}))
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
            try:
                page=browser.new_page(viewport={'width':1400,'height':1000})
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                page.goto(base+'/',wait_until='domcontentloaded')
                self.exercise(page,expect)
                page.close()
            finally:browser.close();server.shutdown();server.server_close();thread.join()

    def exercise(self,page,expect):
        page.locator('button[data-area="Statistical NLP Lab"]').click()
        expect(page.locator('#snlpLab')).to_have_attribute('data-snlp-ready','true',timeout=15000)
        expect(page.locator('#snlpBoot')).to_be_hidden()
        expect(page.locator('#snlpTabs button')).to_have_count(8)
        expect(page.locator('#snlpMoreTabs button')).to_have_count(10)
        expect(page.locator('#snlpTabs')).to_have_css('display','grid')
        expect(page.locator('#snlpAdvanced')).not_to_have_attribute('open','')
        if page.locator('#corpus').count():expect(page.locator('#corpus')).not_to_have_value('',timeout=15000)
        tools=['probability','matrix','regression','optimise','mle','svd','classify','semantics','distribution','pca','edit','ngram','crossval','uncertainty','hmm','evaluation','annotation','bleu']
        expected={'probability':'0.08','regression':'1.8','edit':'Distance','svd':'Reconstruction error','mle':'0.6'}
        for tool in tools:
            if tool=="distribution":page.locator("#snlpMore summary").click()
            page.locator(f'#snlpLab button[data-tool="{tool}"]').click()
            expect(page.locator('#snlpLab button[aria-pressed="true"]')).to_have_count(1)
            page.locator('#snlpRun').click()
            expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.',timeout=20000)
            if tool=='semantics':expect(page.locator('.snlp-query-head')).to_be_visible()
            else:expect(page.locator('#snlpResults .snlp-formula')).to_be_visible()
            if tool in expected:self.assertIn(expected[tool],page.locator('#snlpResults').inner_text())
            if tool=='regression':self.assertGreaterEqual(page.locator('#snlpResults svg').count(),2)
        # Query-first semantic UI; real vocabulary returned by the same calculation API.
        page.locator('button[data-tool="semantics"]').click()
        expect(page.locator('#snlpVocabStatus')).to_contain_text('retained words',timeout=15000)
        words=[option.get_attribute('value') for option in page.locator('#snlpVocabulary option').all()]
        self.assertGreaterEqual(len(words),2)
        page.locator('#snlpField_weighting').select_option('counts')
        page.locator('#snlpField_reduce').uncheck()
        expect(page.locator('#snlpField_query')).to_have_attribute('list','snlpVocabulary')
        expect(page.locator('#snlpVocabularyMenu')).to_be_visible()
        for word in words[:2]:
            page.locator('#snlpField_query').fill('')
            page.locator('#snlpVocabularyMenu').select_option(word)
            page.locator('#snlpRun').click()
            expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.',timeout=20000)
            expect(page.locator('.snlp-query-head h3')).to_have_text(word)
            expect(page.locator('.snlp-query-point')).to_have_attribute('data-word',word)
            expect(page.locator('svg[aria-label="Cosine similarity bar chart"]')).to_be_visible()
            expect(page.get_by_text('Exact neighbour calculations (cosine = dot / denominator)',exact=True)).to_be_visible()
        page.locator('#snlpField_neighbours').focus();page.locator('#snlpField_neighbours').press('Home');page.locator('#snlpField_neighbours').press('ArrowRight')
        page.locator('#snlpRun').click();expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.')
        self.assertLessEqual(page.locator('.snlp-neighbour-point').count(),2)
        with page.expect_download() as downloaded:page.locator('#snlpExport').click()
        import json
        audit=json.loads(downloaded.value.path().read_text())['result']['semantic_query']
        self.assertEqual(audit['word'],words[1]);self.assertEqual(audit['requested_neighbours'],2)
        self.assertEqual(len(audit['neighbours']),page.locator('.snlp-neighbour-point').count())
        self.assertTrue(all('dot' in n and 'denominator' in n for n in audit['neighbours']))

        page.locator('button[data-tool="matrix"]').click()
        page.locator('input[aria-label="A row 1 column 1"]').fill('8')
        page.locator('input[aria-label="A row 1 column 1"]').press('Tab')
        page.locator('#snlpRun').click();expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.')
        self.assertIn('20',page.locator('#snlpResults').inner_text())
        page.locator('button[data-tool="edit"]').click()
        page.locator('#snlpField_transpose').check();page.locator('#snlpRun').click()
        expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.')
        expect(page.locator('#snlpResults .snlp-metrics strong').first).to_have_text('1')
        with page.expect_download() as downloaded:page.locator('#snlpExport').click()
        self.assertEqual(downloaded.value.suggested_filename,'langlab-snlp-edit.json')
        page.locator('button[data-tool="optimise"]').click()
        page.get_by_role('button',name='Perform one gradient descent step').click()
        expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.')
        page.locator('button[data-tool="probability"]').click();page.locator('#snlpSource').select_option('corpus')
        expect(page.locator('#snlpField_a')).to_be_visible();expect(page.locator('#snlpField_b')).to_be_visible()
        page.locator('#snlpRun').click();expect(page.locator('#snlpStatus')).to_have_text('Calculation complete.')
