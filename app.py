"""Loopback-only prototype HTTP service. Models are held in memory."""
import argparse, json, os, threading, uuid
from collections import OrderedDict
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from engine import Corpus, InputError, train, compare, ngrams, pretrained_info, matched_token_sample
import library
import resource_manager
import parallel
import corpus_search
import corpus_tools
import ud_parser
import scientific
import catalogue
import advanced
import contextual
import remote_corpus
import account_registration
import analysis_jobs
import saved_models
import learner
import phonology
import spreadsheet
import literature
import snlp_lab
import whole_corpus
from http.cookies import SimpleCookie
ROOT=Path(__file__).resolve().parent
MODELS=OrderedDict()
LOCK=threading.Lock()
TRAIN_LOCK=threading.Lock()
PRETRAINED={}
MAX_BODY=12_000_000

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime):
        self.send_response(status);
        if getattr(self,'cookie_header',None): self.send_header('Set-Cookie',self.cookie_header)
        self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'");self.end_headers();self.wfile.write(data)
    def result(self,status,p):
        self.send(status,json.dumps(p,ensure_ascii=False,allow_nan=False).encode(),'application/json; charset=utf-8')
    def do_GET(self):
        path=urlsplit(self.path).path
        if path == '/snlp.js': self.send(200,(ROOT/'static/snlp.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/snlp.css': self.send(200,(ROOT/'static/snlp.css').read_bytes(),'text/css; charset=utf-8');return
        routes={'/':('static/index.html','text/html'),'/app.js':('static/app.js','text/javascript'),'/library.js':('static/library.js','text/javascript'),'/tools.js':('static/tools.js','text/javascript'),'/scientific.js':('static/scientific.js','text/javascript'),'/corpus_tools.js':('static/corpus_tools.js','text/javascript'),'/advanced.js':('static/advanced.js','text/javascript'),'/catalogue.js':('static/catalogue.js','text/javascript'),'/contextual.js':('static/contextual.js','text/javascript'),'/style.css':('static/style.css','text/css'),'/samples/en':('samples/en.txt','text/plain'),'/samples/alice':('samples/alice.txt','text/plain'),'/samples/de':('samples/de.txt','text/plain'),'/samples/fr':('samples/fr.txt','text/plain'),'/samples/zh':('samples/zh.txt','text/plain')}
        if path == '/language.js': self.send(200,(ROOT/'static/language.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/encoding.js': self.send(200,(ROOT/'static/encoding.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/comparison.js': self.send(200,(ROOT/'static/comparison.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/phonology.js': self.send(200,(ROOT/'static/phonology.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/resources.js': self.send(200,(ROOT/'static/resources.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/navigation.js': self.send(200,(ROOT/'static/navigation.js').read_bytes(),'text/javascript; charset=utf-8');return
        if path == '/api/catalogue': self.result(200,{'entries':catalogue.ENTRIES});return
        if path == '/api/ud/languages':
            try: self.result(200,ud_parser.languages())
            except InputError as error: self.result(400,{'error':str(error)})
            return
        if path not in routes: self.result(404,{'error':'Not found'});return
        file,mime=routes[path];self.send(200,(ROOT/file).read_bytes(),mime+'; charset=utf-8')
    def do_POST(self):
        try:
            if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):
                self.result(403,{'error':'Origin not permitted.'});return
            if self.headers.get_content_type()!='application/json': raise InputError('JSON required.')
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=MAX_BODY: raise InputError('Request size invalid.')
            p=json.loads(self.rfile.read(length))
            if not isinstance(p,dict): raise InputError('JSON object required.')
            if 'corpus_group' in p:
                cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''))
                token=cookie['langlab_session'].value if 'langlab_session' in cookie else ''
                if self.path == '/api/advanced/start':
                    # Validate access before starting a background job.
                    with whole_corpus.opened(token,p.get('corpus_group')): pass
                    self.result(200,analysis_jobs.start(p, task=lambda progress:whole_corpus.advanced_group(p,token,progress)));return
                if self.path == '/api/train':
                    if not TRAIN_LOCK.acquire(blocking=False): self.result(409,{'error':'A training job is already running.'});return
                    try: corpus,models,info,provenance=whole_corpus.train_group(p,token)
                    finally: TRAIN_LOCK.release()
                    key=uuid.uuid4().hex
                    with LOCK:
                        MODELS[key]=(corpus,models,info['parameters'])
                        while len(MODELS)>3: MODELS.popitem(last=False)
                    self.result(200,{**info,'model_id':key,'provenance':provenance});return
                self.result(200,whole_corpus.operation(self.path,p,token));return
            if self.path=='/api/snlp':
                entry=None
                if p.get('tool')=='pca' and p.get('source')=='model':
                    key=p.get('model_id')
                    if not isinstance(key,str):raise InputError('Train or load a word model first.')
                    with LOCK: entry=MODELS.get(key)
                    if entry is None:raise InputError('Model expired or server restarted. Train again.')
                self.result(200,snlp_lab.analyse(p,entry));return
            if self.path=='/api/export-xlsx':
                self.send(200, spreadsheet.workbook(p.get('sheets')), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');return
            if self.path=='/api/auth/register':
                out=account_registration.register(p,f'http://127.0.0.1:{self.server.server_port}')
            elif self.path=='/api/auth/verify':
                out=account_registration.verify(p.get('token'))
            elif self.path=='/api/auth/login':
                token,out=library.sign_in(p)
                self.cookie_header='langlab_session='+token+'; HttpOnly; SameSite=Strict; Path=/'
            elif self.path.startswith('/api/library/') or self.path.startswith('/api/parallel/') or self.path=='/api/auth/logout':
                cookie=SimpleCookie(); cookie.load(self.headers.get('Cookie',''))
                token=cookie['langlab_session'].value if 'langlab_session' in cookie else ''
                if self.path=='/api/auth/logout':
                    library.sign_out(token)
                    with ud_parser.LOCK: advanced.ANNOTATION_CACHE.clear()
                    self.cookie_header='langlab_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'; out={'ok':True}
                elif self.path=='/api/library/sessions/model/save':
                    uid=library.get_user(token)
                    with LOCK: entry=MODELS.get(p.get('model_id'))
                    if entry is None: raise InputError('Model expired or server restarted. Train again.')
                    out=saved_models.save(uid,p.get('id'),entry)
                elif self.path=='/api/library/sessions/model/load':
                    uid=library.get_user(token)
                    corpus,models,parameters,snapshot=saved_models.load(uid,p.get('id'))
                    key=uuid.uuid4().hex
                    with LOCK:
                        MODELS[key]=(corpus,models,parameters)
                        while len(MODELS)>3: MODELS.popitem(last=False)
                    out={**snapshot['model'],'model_id':key}
                elif self.path.startswith('/api/parallel/'):
                    uid=library.get_user(token); cid=p.get('id')
                    if self.path=='/api/parallel/align': out=parallel.align(uid,cid,token,p.get('method','semantic'))
                    elif self.path=='/api/parallel/report': out=parallel.report(uid,cid,token)
                    elif self.path=='/api/parallel/search': out=parallel.search(uid,cid,p.get('query'),p.get('language'),token,p.get('suggest_words',True))
                    else: raise library.LibraryError('Unknown parallel operation.')
                else:
                    if self.path in ('/api/library/resource-status','/api/library/resource-load','/api/library/resource-backup'):
                        out=resource_manager.operation(self.path,p,token,library=library,parallel=parallel,ud=ud_parser,pretrained=PRETRAINED,train_lock=TRAIN_LOCK)
                    elif self.path=='/api/library/import-catalogue': out=catalogue.import_corpus(p,token)
                    elif self.path=='/api/library/import-catalogue-local': out=catalogue.import_local(p,token)
                    elif self.path=='/api/library/remote-query': out=remote_corpus.query(p,token)
                    elif self.path in ('/api/library/save-document','/api/library/add-documents'):
                        with parallel.LOCK:
                            out=library.operation(self.path,p,token)
                            parallel.CACHE.pop((library.get_user(token),p.get('id')),None)
                    else: out=library.operation(self.path,p,token)
            elif self.path=='/api/analyse':
                out=Corpus.from_request(p).report()
            elif self.path=='/api/scientific/words':
                out=scientific.suggest_words(p)
            elif self.path=='/api/advanced':
                out=advanced.analyse(p)
            elif self.path=='/api/advanced/start':
                out=analysis_jobs.start(p)
            elif self.path=='/api/advanced/status':
                out=analysis_jobs.status(p.get('id'))
            elif self.path=='/api/advanced/cancel':
                out=analysis_jobs.status(p.get('id'),cancel=True)
            elif self.path=='/api/scientific':
                out=scientific.analyse(p)
            elif self.path=='/api/learner':
                out=learner.analyse(p)
            elif self.path=='/api/literature/search':
                out=literature.search(p.get('question'))
            elif self.path=='/api/learner/groups':
                out=learner.compare_groups(p)
            elif self.path=='/api/compare-corpora':
                inputs=p.get('corpora')
                if not isinstance(inputs,list) or len(inputs)!=2 or not all(isinstance(item,dict) for item in inputs):
                    raise InputError('Choose two corpora to compare.')
                results=[]
                parsed=[]
                for item in inputs:
                    corpus=Corpus.from_request(item)
                    parsed.append(corpus)
                    report=corpus.report()
                    results.append({'name':str(item.get('name','Corpus'))[:200],
                                    'tokens':report['tokens'],'types':report['types'],
                                    'sentences':report['sentences'],'ttr':report['ttr'],
                                    'entropy':report['entropy'],'hapax':report['hapax'],
                                    'provenance':report['provenance'],'warnings':report['warnings']})
                sample=p.get('match_size',False)
                if type(sample) is not bool: raise InputError('Invalid sample option.')
                if sample:
                    size=min(result['tokens'] for result in results)
                    for result,corpus in zip(results,parsed): result['sample']=matched_token_sample(corpus,size,42)
                out={'corpora':results,'method':'Observed corpus counts and empirical word entropy in bits per token.'}
            elif self.path == '/api/phonology':
                import phonology_ipa
                out=phonology_ipa.dispatch(p)
            elif self.path=='/api/ud':
                out=ud_parser.analyse(p)
            elif self.path=='/api/ud/conllu':
                out=ud_parser.inspect_conllu(p)
            elif self.path=='/api/corpus-tools':
                out=corpus_tools.explore(p)
            elif self.path=='/api/search':
                out=corpus_search.search(p)
            elif self.path=='/api/ngrams':
                out=ngrams(Corpus.from_request(p),p.get('n',2))
            elif self.path=='/api/pretrained':
                name=p.get('model_name')
                if name not in ('glove-wiki-gigaword-50','glove-wiki-gigaword-100'): raise InputError('Choose an available pretrained model.')
                corpus=Corpus.from_request(p)
                code=corpus.language.strip().lower().replace('_','-')
                if code not in ('en','english') and not code.startswith('en-'):
                    raise InputError('English GloVe is unavailable for this corpus. Train Word2Vec on the active text.')
                if not TRAIN_LOCK.acquire(blocking=False): self.result(409,{'error':'A model is already loading or training.'});return
                try:
                    if name not in PRETRAINED:
                        import gensim.downloader
                        try: PRETRAINED[name]=gensim.downloader.load(name)
                        except Exception as e: raise InputError('Could not download or load the selected model. Check your internet connection and try again.') from e
                    vectors=PRETRAINED[name];info=pretrained_info(corpus,vectors,name)
                finally: TRAIN_LOCK.release()
                key=uuid.uuid4().hex
                with LOCK:
                    MODELS[key]=(corpus,[vectors],info['parameters'])
                    while len(MODELS)>3: MODELS.popitem(last=False)
                out={**info,'model_id':key,'provenance':corpus.report()['provenance']}
            elif self.path=='/api/train':
                corpus=Corpus.from_request(p)
                if not TRAIN_LOCK.acquire(blocking=False): self.result(409,{'error':'A training job is already running.'});return
                try: models,info=train(corpus,p.get('params',{}))
                finally: TRAIN_LOCK.release()
                key=uuid.uuid4().hex
                with LOCK:
                    MODELS[key]=(corpus,models,info['parameters'])
                    while len(MODELS)>3: MODELS.popitem(last=False)
                out={**info,'model_id':key,'provenance':corpus.report()['provenance']}
            elif self.path=='/api/contextual':
                out=contextual.compare(p)
            elif self.path=='/api/compare':
                key=p.get('model_id')
                if not isinstance(key,str): raise InputError('Train a model first.')
                with LOCK: entry=MODELS.get(key)
                if entry is None: raise InputError('Model expired or server restarted. Train again.')
                corpus, models, parameters = entry
                out=compare(corpus,models,p.get('a'),p.get('b'),parameters)
            else: self.result(404,{'error':'Not found'});return
            self.result(200,out)
        except library.AccessDenied as e:
            self.result(403, {'error':str(e)})
        except (InputError,ValueError,TypeError,AttributeError) as e: self.result(400,{'error':str(e)})
        except Exception as e:
            import traceback; traceback.print_exc();self.result(500,{'error':'Calculation failed. See terminal for details.'})

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);args=parser.parse_args()
    if os.environ.get('PYTHONHASHSEED')!='0': print('For reproducibility launch with PYTHONHASHSEED=0 (see README).',flush=True)
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'LangLab: http://127.0.0.1:{args.port}',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
if __name__=='__main__':main()
