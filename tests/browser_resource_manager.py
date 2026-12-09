"""Optional real-browser integration against a temporary LangLab instance.
No external model downloads; the model-loader result is simulated.
"""
import shutil
from pathlib import Path
import unittest
from unittest.mock import patch
import test_resource_http
import app


class ResourceBrowserTest(unittest.TestCase):
    def test_browser(self):
        try:
            from playwright.sync_api import sync_playwright, expect
        except ImportError:
            self.skipTest('Playwright not installed in the existing environment')
        with sync_playwright() as pw:
            chromium = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            if not chromium and not Path(pw.chromium.executable_path).is_file():
                self.skipTest('No compatible Chromium executable installed')
            # Reuse the same isolated real HTTP fixture as the HTTP integration tests.
            fixture = test_resource_http.ResourceHTTPTests('test_resource_navigation_assets')
            self.addCleanup(fixture.doCleanups)
            fixture.setUp()
            def load_encoder():
                app.parallel.ENCODER = object()
                return app.parallel.ENCODER
            with patch.object(app.ud_parser,'languages',return_value={'languages':[{'code':'en','name':'English','package':'default'}]}), \
                 patch.object(app.parallel,'ENCODER',None), patch.object(app.parallel,'get_models',side_effect=load_encoder):
                options={'headless':True}
                if chromium: options['executable_path']=chromium
                browser=pw.chromium.launch(**options)
                try:
                    context=browser.new_context()
                    context.add_cookies([{'name':'langlab_session','value':'resource-admin-test','url':fixture.root}])
                    page=context.new_page()
                    errors=[]
                    page.on('pageerror',lambda error: errors.append(str(error)))
                    page.goto(fixture.root+'/',wait_until='domcontentloaded')
                    page.get_by_role('button',name='Resource Manager',exact=True).click()
                    expect(page.locator('#resourceManager')).to_be_visible()
                    page.locator('#rmRefresh').click()
                    expect(page.locator('#rmAdmin')).to_be_visible(timeout=15000)
                    expect(page.locator('#rmInventory')).to_contain_text('Local database exists')
                    page.locator('#rmModel').select_option('encoder')
                    expect(page.locator('#rmLoad')).to_be_disabled()
                    page.locator('#rmAccept').check()
                    page.locator('#rmLoad').click()
                    expect(page.locator('#rmStatus')).to_contain_text('Model loaded successfully',timeout=15000)
                    expect(page.locator('#rmInventory')).to_contain_text('Loaded')
                    page.locator('#rmBackup').click()
                    expect(page.locator('#rmStatus')).to_contain_text('Private database backup created',timeout=15000)
                    self.assertTrue(list(app.library.DB.parent.joinpath('backups').glob('*.sqlite3')))
                    page.locator('#rmCorpus').click()
                    expect(page.locator('#workbenchTool')).to_have_value('Corpus library')
                    expect(page.locator('#resourceManager')).to_be_hidden()
                    self.assertEqual(errors,[])
                finally:
                    browser.close()
