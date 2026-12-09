"""Optional real-browser integration against the staged app and an isolated DB."""
import threading, unittest
from http.server import ThreadingHTTPServer

class BrowserMultilingualTests(unittest.TestCase):
    def test_german_model_and_explicit_languages(self):
        try:
            from playwright.sync_api import sync_playwright, Error
        except ImportError:
            self.skipTest('Playwright not installed; no full browser test run')
        from app import Handler
        with sync_playwright() as pw:
            try:
                browser=pw.chromium.launch(headless=True)
            except Error as e:
                if 'Executable doesn\'t exist' in str(e) or 'Host system is missing dependencies' in str(e):
                    self.skipTest('Chromium unavailable; no full browser test run')
                raise
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                page=browser.new_page()
                page.on('dialog',lambda dialog:dialog.accept())
                url=f'http://127.0.0.1:{server.server_port}'
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(url+'/') else route.abort())
                page.goto(url+'/',wait_until='domcontentloaded',timeout=20000)
                page.wait_for_function("typeof busy !== 'undefined' && !busy && typeof libraryBusy !== 'undefined' && !libraryBusy")
                page.locator('#savedCorpora').select_option('sample:de')
                page.locator('#openCorpus').click()
                page.wait_for_function("document.querySelector('#language').value==='de' && !busy && !libraryBusy",timeout=30000)
                page.locator('button[data-area="Semantic analysis"]').click()
                self.assertTrue(page.locator('#loadPretrained').is_disabled())
                self.assertFalse(page.locator('#train').is_disabled())
                page.locator('#train').click()
                page.wait_for_function("document.querySelector('#projectionInfo').textContent.includes('Corpus Word2Vec') && document.querySelector('#projection svg') && !busy",timeout=45000)
                self.assertIn('de',page.locator('#projectionInfo').inner_text())
                page.locator('button[data-area="Grammar and dependencies"]').click()
                page.wait_for_function("document.querySelector('#udLanguage').options.length>1",timeout=20000)
                page.locator('#udFromCorpus').click()
                codes=page.locator('#udLanguage option').evaluate_all('(options)=>options.map(o=>o.value)')
                self.assertEqual(page.locator('#udLanguage').input_value(),'de' if 'de' in codes else '')
                page.locator('button[data-area="Semantic analysis"]').click()
                self.assertEqual(page.locator('#contextualLanguageA').count(),1)
                self.assertEqual(page.locator('#contextualLanguageB').count(),1)
            finally:
                browser.close();server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
