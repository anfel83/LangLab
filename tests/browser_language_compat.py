"""Chromium component test for actual installed language-selection helpers."""
import shutil, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class LanguageBrowserTests(unittest.TestCase):
    def test_selects(self):
        try: from playwright.sync_api import sync_playwright, Error
        except ImportError: self.skipTest('Playwright unavailable')
        with sync_playwright() as pw:
            exe=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            try: browser=pw.chromium.launch(headless=True,**({'executable_path':exe} if exe else {}),args=['--no-sandbox'])
            except Error as e: self.skipTest('Chromium unavailable: '+str(e).splitlines()[0])
            try:
                ud=(ROOT/'static/tools.js').read_text();ipa=(ROOT/'static/phonology.js').read_text()
                ud=ud[ud.index('function llSyncUdLanguage(){'):ud.index("$('udFromCorpus').addEventListener")]
                ipa=ipa[ipa.index('  function syncVoice(){'):ipa.index('  async function api(')]
                page=browser.new_page();page.set_content('''<input id="language" value="de"><select id="udLanguage"><option value="">Choose</option><option value="de">German</option><option value="en">English</option></select><p id="udInfo"></p><select id="voice"><option value="">Choose</option><option value="de">German</option><option value="en-gb">English GB</option><option value="en-us">English US</option></select><button id="run">Transcribe</button><p id="status"></p>''')
                page.add_script_tag(content="const $=id=>document.getElementById(id);const q=$;const lang=$('voice'),run=$('run'),status=$('status');let voiceSummary='voices';function clear(){}\n"+ud+'\n'+ipa)
                for code,expected_ud,expected_voice in [('de','de','de'),('tlh','',''),('en','en',''),('en-gb','','en-gb')]:
                    page.locator('#language').fill(code);page.evaluate('llSyncUdLanguage();syncVoice()')
                    self.assertEqual(page.locator('#udLanguage').input_value(),expected_ud)
                    self.assertEqual(page.locator('#voice').input_value(),expected_voice)
                    self.assertEqual(page.locator('#run').is_disabled(),not bool(expected_voice))
                page.close()
            finally: browser.close()
if __name__=='__main__':unittest.main()
