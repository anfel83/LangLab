"""Language coverage and ICU word boundaries; no model downloads."""
import regex

# Documented Sentence Transformers multilingual distillation languages.
MINILM = frozenset('ar bg ca cs da de el en es et fa fi fr gl gu he hi hr hu hy id it ja ka ko ku lt lv mk mn mr ms my nb nl pl pt ro ru sk sl sq sr sv th tr uk ur vi zh'.split())
# Google multilingual cased BERT's documented training languages (ISO codes).
MBERT = frozenset('af sq ar an hy ast az ba eu bar be bn bpy bs br bg my ca ceb ce zh cv hr cs da nl en et fi fr gl ka de el gu ht he hi hu is io id ga it ja jv kn kk ky ko la lv lt lmo nds lb mk mg ms ml mr min ne new nb no nn oc fa pms pl pt pa ro ru sco sr sh scn sk sl azb es su sw sv tl tg ta tt te tr uk ur uz vi vo war cy fy pnb yo th mn'.split())
UNSPACED = regex.compile(r'[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Myanmar}]')

def base_code(value):
    if not isinstance(value, str):
        return ''
    value = value.strip().casefold().replace('_','-')
    return 'en' if value == 'english' else value.split('-',1)[0]

def english_glove(value):
    return base_code(value) == 'en'

def coverage(model, languages):
    model = str(model).lower()
    known = MINILM if model.endswith('paraphrase-multilingual-minilm-l12-v2') else MBERT if model == 'mbert' else None
    if known is None:
        return {'model':model,'status':'unverified','languages':list(languages),'unsupported':[], 'message':'Language coverage for this model has not been verified. Review its model card.'}
    unsupported = [str(x) for x in languages if base_code(x) not in known]
    return {'model':model,'status':'outside_documented_coverage' if unsupported else 'documented_training_coverage','languages':list(languages),'unsupported':unsupported,'message':('Outside documented language coverage: '+', '.join(unsupported)+'.') if unsupported else 'Languages are in the documented training coverage; accuracy still requires evaluation.'}

def word_spans(text):
    """Return Python character offsets, not ICU's UTF-16 offsets."""
    from icu import BreakIterator, Locale, UnicodeString
    source = UnicodeString(text)
    it = BreakIterator.createWordInstance(Locale.getRoot())
    it.setText(source)
    start = it.first()
    # Convert incrementally: slicing UnicodeString uses UTF-16 units.
    offset = 0
    for end in it:
        part = str(source[start:end])
        stop = offset + len(part)
        yield offset, stop, part
        offset = stop
        start = end

def word_boundaries(text):
    return {0, len(text)} | {i for a,b,_ in word_spans(text) for i in (a,b)}

def dictionary_tokens(text, token_pattern):
    return [word for _,_,piece in word_spans(text) for word in token_pattern.findall(piece)]
