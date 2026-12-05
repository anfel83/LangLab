"""Search Crossref metadata; results are leads for a researcher to review."""
import json
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import URLError
from engine import InputError


def search(question, opener=urlopen):
    if not isinstance(question, str) or not question.strip() or len(question)>1000:
        raise InputError('Enter a research question of up to 1,000 characters.')
    url='https://api.crossref.org/works?'+urlencode({'query.bibliographic':question.strip(),'rows':20,'select':'DOI,title,author,published,container-title,type'})
    try:
        request=Request(url,headers={'Accept':'application/json','User-Agent':'LangLab/0.1 (research metadata search)'})
        with opener(request,timeout=15) as response:
            data=json.loads(response.read(2_000_001))
    except (URLError,TimeoutError,OSError,ValueError) as error:
        raise InputError('Could not search Crossref. Check the internet connection and try again.') from error
    results=[]
    for item in data.get('message',{}).get('items',[]):
        doi=item.get('DOI');title=item.get('title') or []
        if not isinstance(doi,str) or not doi.startswith('10.') or len(doi)>512 or not isinstance(title,list) or not title: continue
        authors=[(' '.join(filter(None,[a.get('given',''),a.get('family','')]))).strip() for a in item.get('author',[]) if isinstance(a,dict)]
        dates=(item.get('published') or {}).get('date-parts') or []
        year=dates[0][0] if dates and dates[0] else None
        journal=item.get('container-title') or []
        results.append({'title':str(title[0]),'authors':authors[:20],'year':year,'venue':str(journal[0]) if journal else '', 'url':'https://doi.org/'+quote(doi,safe='/'), 'doi':doi})
    return {'results':results,'source':'Crossref','note':'Search results may be incomplete or irrelevant. A DOI may lead to a paywalled article.'}
