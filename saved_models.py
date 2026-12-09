"""Persist locally trained word vectors without loading executable pickle data."""
import io
import json
import numpy as np
from gensim.models import KeyedVectors
import library
from engine import Corpus, InputError

MAX_MODEL_BYTES = 64_000_000


def owned_session(db, uid, session_id):
    row=db.execute('SELECT snapshot FROM research_sessions WHERE id=? AND user_id=?',(session_id,uid)).fetchone()
    if row is None: raise library.LibraryError('Saved session not found.')
    return json.loads(row['snapshot'])


def save(uid, session_id, entry):
    corpus, models, parameters=entry
    if parameters.get('source') == 'gensim-data':
        raise InputError('Pretrained models are reloaded from their model catalogue; their vectors are not saved here.')
    with library.connect() as db:
        snapshot=owned_session(db,uid,session_id)
        recorded=Corpus.from_request(snapshot['input'])
        if recorded.report()['provenance']['sha256'] != corpus.report()['provenance']['sha256'] or (recorded.language,recorded.mode,recorded.fold,recorded.strip_headers)!=(corpus.language,corpus.mode,corpus.fold,corpus.strip_headers):
            raise InputError('The model does not match the saved text and settings.')
        words=models[0].index_to_key
        if any(m.index_to_key!=words for m in models): raise InputError('Model runs have incompatible vocabularies.')
        stream=io.BytesIO()
        np.savez_compressed(stream,words=np.asarray(words,dtype=str),vectors=np.stack([m.vectors for m in models]),parameters=np.asarray(json.dumps(parameters)))
        data=stream.getvalue()
        if len(data)>MAX_MODEL_BYTES: raise InputError('The trained model is too large to save (64 MB limit).')
        db.execute('INSERT INTO research_session_models(session_id,model_data) VALUES(?,?) ON CONFLICT(session_id) DO UPDATE SET model_data=excluded.model_data',(session_id,data))
    return {'ok':True,'bytes':len(data)}


def load(uid, session_id):
    with library.connect() as db:
        snapshot=owned_session(db,uid,session_id)
        row=db.execute('SELECT model_data FROM research_session_models WHERE session_id=?',(session_id,)).fetchone()
        if row is None: raise InputError('This session has no saved trained model. Train or load it again.')
        data=row['model_data']
    corpus=Corpus.from_request(snapshot['input'])
    current=corpus.report()['provenance'].get('tokenisation_detail','')
    previous=(snapshot.get('analysis') or {}).get('provenance',{}).get('tokenisation_detail')
    if current.startswith('ICU') and previous!=current:
        raise InputError('This model predates the current ICU tokenisation. The original model is preserved; retrain from the restored text before comparing.')
    try:
        with np.load(io.BytesIO(data),allow_pickle=False) as archive:
            words=archive['words'].tolist(); vectors=archive['vectors']; parameters=json.loads(str(archive['parameters']))
        if not isinstance(words,list) or vectors.ndim!=3 or vectors.shape[1]!=len(words) or vectors.shape[0]>5 or vectors.shape[2]>128 or not np.isfinite(vectors).all():
            raise ValueError('invalid model vectors')
        models=[]
        for array in vectors:
            model=KeyedVectors(vector_size=array.shape[1]);model.add_vectors(words,array);models.append(model)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise InputError('Saved model data could not be read.') from exc
    return corpus,models,parameters,snapshot
