"""Local contextual comparisons with pinned Hugging Face MiniLM weights."""
from importlib.metadata import version

import regex

import parallel
from engine import InputError, vector_calculation


def passage(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise InputError(f'Enter a short passage for {label}.')
    return value.strip()


def target_span(text, target, label):
    if not isinstance(target, str) or not target.strip() or len(target) > 200:
        raise InputError(f'Enter a word or phrase to compare in passage {label}.')
    exact = target.strip()
    pattern = regex.compile(r'(?<!\w)' + regex.escape(exact) + r'(?!\w)', regex.IGNORECASE | regex.FULLCASE)
    spans = list(pattern.finditer(text))
    if len(spans) != 1:
        raise InputError(f'The target in passage {label} must occur exactly once. Shorten the passage or use a more specific phrase.')
    return spans[0].span()


def compare(request):
    mode = request.get('mode', 'passages')
    if mode not in ('passages', 'targets'):
        raise InputError('Choose passages or words in context.')
    texts = [passage(request.get('a'), 'A'), passage(request.get('b'), 'B')]
    targets = [target_span(text, request.get('target_' + key), key.upper())
               for text, key in zip(texts, ('a', 'b'))] if mode == 'targets' else None
    with parallel.LOCK:
        try:
            encoder = parallel.get_models()
        except (ImportError, OSError, RuntimeError) as error:
            raise InputError('Could not load the Hugging Face model. Check the local model dependencies and the first model download.') from error
        encoded = encoder.tokenizer(texts, padding=True, truncation=False,
                                    return_offsets_mapping=True, return_tensors='pt', verbose=False)
        lengths = encoded['attention_mask'].sum(dim=1).tolist()
        limit = encoder.max_seq_length
        if any(length > limit for length in lengths):
            raise InputError(f'This model accepts {limit} model tokens per passage. Shorten the longer passage so all text is compared.')
        if targets is None:
            vectors = encoder.encode(texts, show_progress_bar=False, normalize_embeddings=False)
            method = 'Sentence Transformers mean-pooled passage embeddings'
        else:
            import torch

            offsets = encoded.pop('offset_mapping').tolist()
            indices = [[position for position, (lo, hi) in enumerate(row)
                        if lo < end and start < hi and lo < hi]
                       for row, (start, end) in zip(offsets, targets)]
            if any(not selected for selected in indices):
                raise InputError('The tokenizer did not produce tokens for one of the selected targets.')
            # This pinned Sentence Transformers model has a Transformers backbone as its first module.
            backbone = encoder[0].auto_model
            with torch.inference_mode():
                states = backbone(**encoded).last_hidden_state
                vectors = [states[i, selected].mean(dim=0).cpu().numpy() for i, selected in enumerate(indices)]
            method = 'Transformers final-layer subword mean over each selected target'
    a, b = vectors
    return {
        'method': method, 'mode': mode, 'model': parallel.MODEL_ID, 'revision': parallel.MODEL_REVISION,
        'dimensions': len(a), 'model_tokens': lengths,
        'libraries': {package: version(package) for package in ('sentence-transformers', 'transformers', 'torch')},
        'targets': [text[start:end] for text, (start, end) in zip(texts, targets)] if targets is not None else None,
        'calculation': {**vector_calculation(a, b), 'vector_a': a.tolist(), 'vector_b': b.tolist()},
    }
