"""Bounded keyword and regular-expression search over the current corpus."""
import regex
from language_compat import UNSPACED, word_boundaries
from bisect import bisect_left, bisect_right
from engine import HEADER, MAX_CHARS, InputError

def search(p, *, result_limit=200):
    text=p.get('text'); query=p.get('query'); mode=p.get('search_mode','literal')
    if not isinstance(text,str) or not text or len(text)>MAX_CHARS: raise InputError('Load corpus text first.')
    if not isinstance(query,str) or not query or len(query)>500: raise InputError('Enter a search expression of at most 500 characters.')
    if mode not in ('literal','regex'): raise InputError('Invalid search mode.')
    case=p.get('case_sensitive',False); whole=p.get('whole_word',False); strip=p.get('strip_headers',True)
    if any(type(x) is not bool for x in (case,whole,strip)): raise InputError('Invalid search option.')
    if strip: text=HEADER.sub(lambda m:' '*len(m.group()),text)
    expr=regex.escape(query) if mode=='literal' else query
    boundaries = word_boundaries(text) if whole and p.get('mode','unicode') != 'segmented' and UNSPACED.search(text) else None
    if whole and boundaries is None: expr=r'(?<!\w)(?:'+expr+r')(?!\w)'
    context=p.get('context_chars',80)
    if type(context) is not int or not 0<=context<=500: raise InputError('Context size must be 0–500 characters.')
    page_start=p.get('page_start',0)
    if type(page_start) is not int or page_start<0 or page_start>MAX_CHARS: raise InputError('Invalid result offset.')
    try:
        pattern=regex.compile(expr,0 if case else regex.IGNORECASE | regex.FULLCASE)
        spans=[];total=0;first_omitted=None
        for m in pattern.finditer(text,timeout=3):
            if m.start()==m.end(): raise InputError('Search expressions must match at least one character.')
            if boundaries is not None and (m.start() not in boundaries or m.end() not in boundaries): continue
            total+=1
            if total<=page_start: continue
            if len(spans)<result_limit: spans.append(m.span())
            elif first_omitted is None: first_omitted=m.span()
        more=total>page_start+len(spans)
        def parts(lo,hi):
            result=[];cursor=lo
            for a,b in spans:
                if b<=lo: continue
                if a>=hi: break
                a=max(a,lo);b=min(b,hi)
                if a>cursor: result.append({'text':text[cursor:a].replace('\n',' '),'matched':False})
                if b>cursor: result.append({'text':text[max(a,cursor):b].replace('\n',' '),'matched':True})
                cursor=max(cursor,b)
            if cursor<hi: result.append({'text':text[cursor:hi].replace('\n',' '),'matched':False})
            return result
        rows=[]
        for start,end in spans:
            lo=max(0,start-context);hi=min(len(text),end+context)
            rows.append({'left':text[lo:start].replace('\n',' '),'match':text[start:end],'right':text[end:hi].replace('\n',' '),'offset':start,
                         'left_parts':parts(lo,start),'right_parts':parts(end,hi)})
        if not spans:return {'results':rows,'passages':[],'total':total,'truncated':more,'sentence_truncated':False}
        # Sentence/line boundaries retain punctuation; each sentence is shown once.
        starts=[0];ends=[]
        for boundary in regex.finditer(r'(?<=[.!?。！？؟])(?:[ \t]+|\r?\n+)|\r?\n+',text):
            ends.append(boundary.start());starts.append(boundary.end())
        ends.append(len(text))
        intervals=[]
        for start,end in spans:
            first=min(bisect_right(ends,start),len(ends)-1)
            last=min(bisect_left(ends,end),len(ends)-1)
            lo=min(starts[first],start);hi=max(ends[last],end)
            if intervals and lo<intervals[-1][1]:
                intervals[-1][1]=max(intervals[-1][1],hi)
            elif not intervals or lo!=intervals[-1][0]: intervals.append([lo,hi])
        clipped=False
        if first_omitted and intervals and first_omitted[0]<intervals[-1][1]:
            intervals[-1][1]=spans[-1][1];clipped=True
        passages=[{'parts':parts(lo,hi),'start':lo,'end':hi} for lo,hi in intervals]
    except regex.error as e: raise InputError('Invalid regular expression: '+str(e))
    except TimeoutError: raise InputError('Search took too long. Use a simpler expression.')
    return {'results':rows,'passages':passages,'total':total,'truncated':more,'sentence_truncated':clipped}
