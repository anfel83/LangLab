"""Local grapheme-to-phoneme predictions; no network or shell execution."""
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from threading import BoundedSemaphore
from engine import InputError

DOCS='https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md'
SLOTS=BoundedSemaphore(4)

def executable():
    for name in ('espeak-ng','espeak'):
        path=shutil.which(name)
        if path:
            return path,name
    raise InputError('Install eSpeak NG first (Arch: sudo pacman -S espeak-ng; Debian/Ubuntu: sudo apt install espeak-ng).')

def run(path,args,text=None):
    if not SLOTS.acquire(blocking=False):
        raise InputError('The pronunciation engine is busy. Try again.')
    try:
        p=subprocess.run([path,*args],input=text,encoding='utf-8',errors='replace',stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12,check=False)
    except (OSError,subprocess.TimeoutExpired) as e:
        raise InputError('The pronunciation engine could not complete the request.') from e
    finally:
        SLOTS.release()
    if p.returncode:
        raise InputError('The pronunciation engine rejected the request: '+p.stderr.strip()[:300])
    return p.stdout,p.stderr

def parse_voices(text):
    voices={}
    for line in text.splitlines():
        fields=line.split(maxsplit=5)
        if len(fields)<5 or not fields[0].isdigit(): continue
        code=fields[1]
        if not re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*',code): continue
        if code not in voices or int(fields[0])<voices[code][0]:
            voices[code]=(int(fields[0]),fields[3].replace('_',' '))
    return sorted(({'code':k,'name':v[1]} for k,v in voices.items()),key=lambda d:(d['name'].casefold(),d['code']))

@lru_cache(maxsize=4)
def catalogue(path,name):
    listing,_=run(path,['--voices'])
    version,_=run(path,['--version'])
    voices=parse_voices(listing)
    if not voices: raise InputError('No language voices were found in the installed engine.')
    return {'engine':name,'version':version.strip().splitlines()[0],'languages':voices,'documentation':DOCS,'legacy':name=='espeak'}

def languages():
    return catalogue(*executable())

def transcribe(p):
    word=p.get('text'); code=p.get('language')
    if not isinstance(word,str) or not word.strip() or len(word)>500 or any(unicodedata.category(c)=='Cc' and c not in '\r\n\t' for c in word):
        raise InputError('Enter a word or sentence (1–500 characters).')
    if not any(c.isalpha() for c in word): raise InputError('Enter text containing at least one letter.')
    info=languages()
    if not isinstance(code,str) or code not in {v['code'] for v in info['languages']}:
        raise InputError('Choose a language or accent from the installed pronunciation catalogue.')
    word=unicodedata.normalize('NFC',' '.join(word.split()))
    # --stdin prevents text beginning with a hyphen from becoming an option.
    raw,stderr=run(executable()[0],['-q','--ipa','-v',code,'--stdin'],word+'\n')
    ipa=' '.join(raw.split())
    if not ipa: raise InputError('No transcription was produced for this input.')
    warnings=['Automatic model prediction, not a verified dictionary entry or recording. Homographs and dialects can differ.']
    if info['legacy']: warnings.append('Legacy eSpeak is installed; install eSpeak NG for wider language coverage.')
    if stderr.strip(): warnings.append(stderr.strip()[:300])
    if re.search(r'\([a-z][a-z0-9-]*\)',ipa): warnings.append('Engine language-switch markers are retained; some text may use another language.')
    return {'text':word,'language':code,'ipa':ipa,'engine':info['engine'],'version':info['version'],'warnings':warnings,'documentation':DOCS}


def dispatch(p):
    operation=p.get('operation','ipa_transcribe')
    if operation=='ipa_languages': return languages()
    if operation=='ipa_transcribe': return transcribe(p)
    raise InputError('Choose a language and enter ordinary written text for IPA transcription.')
