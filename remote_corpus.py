"""Bounded read-only Sketch Engine queries. Credentials are request-local."""
import json
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
from catalogue import NoRedirect
from engine import InputError
import library

BASE = 'https://api.sketchengine.eu/bonito/run.cgi/'
LOCK = threading.Lock()
LAST_REQUEST = 0.0


def fetch(method, params, key):
    global LAST_REQUEST
    if method not in ('corp_info','wordlist','view'):
        raise InputError('Unsupported remote operation.')
    req = Request(BASE + method + '?' + urlencode(params), headers={
        'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':'LangLab academic query client/0.1'})
    with LOCK:
        if time.monotonic() - LAST_REQUEST < 2:
            raise InputError('Wait at least two seconds between remote queries.')
        LAST_REQUEST = time.monotonic()
        try:
            with build_opener(NoRedirect()).open(req, timeout=30) as response:
                data = response.read(2_000_001)
        except HTTPError as error:
            raise InputError(f'Sketch Engine returned HTTP {error.code}. Check your API access, corpus ID and provider limits.') from None
        except (URLError, OSError):
            raise InputError('Could not reach Sketch Engine. No data was stored.') from None
    if len(data)>2_000_000: raise InputError('Remote response exceeds the local size limit.')
    try:
        obj=json.loads(data)
    except (ValueError, UnicodeError):
        raise InputError('Sketch Engine did not return valid JSON.') from None
    if not isinstance(obj,dict) or obj.get('error') or obj.get('error_code'):
        raise InputError('Sketch Engine declined the query. Check corpus access and query syntax.')
    return obj


def query(p, token):
    library.get_user(token)
    if p.get('accepted') is not True: raise InputError('Confirm authorised academic use first.')
    key=p.get('key'); corpus=p.get('corpus'); method=p.get('method'); term=p.get('term','')
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9._~+\-/=]{8,512}',key):
        raise InputError('Enter your own Sketch Engine API key.')
    if not isinstance(corpus,str) or not re.fullmatch(r'[A-Za-z0-9_.\-/]{1,160}',corpus):
        raise InputError('Enter the Sketch Engine corpus ID, not a URL.')
    if not isinstance(term,str) or len(term)>500 or any(ord(c)<32 for c in term):
        raise InputError('Invalid query.')
    params={'corpname':corpus,'format':'json'}
    if method=='wordlist':
        params.update(wltype='simple',wlattr='word',wlnums='frq',wlsort='frq',wlmaxitems=100,wlminfreq=1,wlpat=term or '.*')
    elif method=='view':
        if not term.strip(): raise InputError('Enter a CQL query, e.g. [lemma="book"].')
        params.update(q='q'+term,asyn=0,pagesize=50,fromp=1,kwicleftctx='80#',kwicrightctx='80#',attrs='word',ctxattrs='word')
    elif method!='corp_info': raise InputError('Unsupported remote operation.')
    result=fetch(method,params,key)
    # Return only expected fields; do not reflect credentials, URLs or arbitrary upstream diagnostics.
    if method=='wordlist':
        items=result.get('Items')
        if not isinstance(items,list): raise InputError('Unexpected word-list response.')
        rows=[{'word':str(r.get('str','')),'frequency':r.get('freq')} for r in items[:100] if isinstance(r,dict)]
        return {'source':'Sketch Engine','corpus':corpus,'method':method,'rows':rows,'limit':100}
    if method=='view':
        lines=result.get('Lines')
        if not isinstance(lines,list): raise InputError('Unexpected concordance response.')
        def text(parts):
            return ''.join(str(v.get('str','')) for v in parts if isinstance(v,dict)) if isinstance(parts,list) else ''
        rows=[{'left':text(r.get('Left')),'match':text(r.get('Kwic')),'right':text(r.get('Right'))} for r in lines[:50] if isinstance(r,dict)]
        return {'source':'Sketch Engine','corpus':corpus,'method':method,'rows':rows,'limit':50,'reported_matches':result.get('concsize'),'finished':result.get('finished')}
    sizes=result.get('sizes',{})
    if not isinstance(sizes,dict): sizes={}
    return {'source':'Sketch Engine','corpus':corpus,'method':method,'name':result.get('name'),'language':result.get('lang'),'sizes':{k:sizes[k] for k in ('tokencount','sentcount','normsum','parcount','doccount') if k in sizes}}
