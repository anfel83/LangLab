"""Document-level descriptive measures for a locally supplied learner corpus."""
import hashlib
from engine import Corpus, InputError, normalise
from corpus_tools import documents


def analyse(request):
    docs=documents(request)
    query=request.get('word','')
    if not isinstance(query,str) or len(query)>100: raise InputError('Enter a word of at most 100 characters.')
    query=normalise(query.strip(),request.get('fold',True))
    if query and any(c.isspace() for c in query): raise InputError('Enter one processed word, not a phrase.')
    rows=[];skipped=[]
    for doc in docs:
        if not doc['text'].strip(): skipped.append(doc['name']);continue
        try: corpus=Corpus.from_request({**request,'text':doc['text']})
        except InputError as error:
            if str(error)=='No tokens found in corpus.': skipped.append(doc['name']);continue
            raise
        report=corpus.report();tokens=report['tokens'];hits=corpus.counts[query] if query else None
        rows.append({'file':doc['name'],'tokens':tokens,'types':report['types'],'ttr':report['ttr'],
                     'word_count':hits,'per_thousand':1000*hits/tokens if query else None,
                     'sha256':hashlib.sha256(doc['text'].encode()).hexdigest()})
    if not rows: raise InputError('No documents contain analysable words.')
    return {'rows':rows,'skipped':skipped,'word':query,'language':request.get('language','und'),
            'tokenisation':request.get('mode','unicode'),'casefold':request.get('fold',True),
            'ignore_corpus_headers':request.get('strip_headers',True),
            'note':'Descriptive per-document measures. File names do not establish learner identity, background, proficiency, errors or representativeness. TTR depends on document length.'}


def compare_groups(request):
    """Match explicit document names to CSV metadata and summarise observed counts."""
    import csv, io
    text, column, rows = request.get('metadata'), request.get('column'), request.get('rows')
    if not isinstance(text, str) or len(text) > 2_000_000: raise InputError('Choose a metadata CSV no larger than 2 MB.')
    if not isinstance(column, str) or not column.strip(): raise InputError('Enter the metadata group column name.')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000: raise InputError('Run the learner analysis first.')
    try:
        reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
        headers=reader.fieldnames
        if not headers or len(headers)>100 or any(not h or not h.strip() for h in headers) or len(set(headers))!=len(headers): raise InputError('CSV needs unique, nonempty column names.')
        if 'file' not in headers or column not in headers: raise InputError('CSV needs a file column and the exact group column name.')
        metadata={}
        for item in reader:
            if None in item: raise InputError('A CSV row has more cells than its header.')
            name=(item.get('file') or '').strip()
            if not name: raise InputError('Every metadata row needs a file name.')
            if name in metadata: raise InputError('Duplicate metadata file name: '+name[:120])
            if len(metadata)>=10000: raise InputError('Metadata has too many rows.')
            metadata[name]=(item.get(column) or '').strip()
    except csv.Error as exc: raise InputError('Could not read the CSV: '+str(exc)) from exc
    groups={};unmatched=[];missing=[];seen=set()
    for row in rows:
        if not isinstance(row,dict): raise InputError('Invalid document result.')
        name=row.get('file');tokens=row.get('tokens');hits=row.get('word_count')
        if not isinstance(name,str) or name in seen: raise InputError('Document names must be unique for metadata matching.')
        seen.add(name)
        if not isinstance(tokens,int) or isinstance(tokens,bool) or tokens<1 or (hits is not None and (not isinstance(hits,int) or isinstance(hits,bool) or hits<0 or hits>tokens)): raise InputError('Invalid document counts.')
        if name not in metadata: unmatched.append(name);continue
        group=metadata[name]
        if not group: missing.append(name);continue
        item=groups.setdefault(group,{'group':group,'documents':0,'tokens':0,'word_count':0 if hits is not None else None})
        if (item['word_count'] is None)!=(hits is None): raise InputError('Inconsistent word counts.')
        item['documents']+=1;item['tokens']+=tokens
        if hits is not None: item['word_count']+=hits
    result=[]
    for item in sorted(groups.values(),key=lambda x:x['group'].casefold()):
        item['per_thousand']=1000*item['word_count']/item['tokens'] if item['word_count'] is not None else None
        result.append(item)
    return {'groups':result,'unmatched':unmatched,'missing_group':missing,'unused_metadata':sorted(set(metadata)-seen),'column':column}
