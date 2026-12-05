"""Empirical information measures and a held-out additive n-gram baseline."""
from collections import Counter
import json
import math
import zlib

from scipy.spatial.distance import jensenshannon
from scipy.stats import entropy


def bits(counts):
    return float(entropy(list(counts), base=2))


def distributions(target, reference):
    support = sorted(target.keys() | reference.keys())
    p = [target[w] for w in support]
    q = [reference[w] for w in support]
    missing = sum(a > 0 and b == 0 for a, b in zip(p, q))
    distance = float(jensenshannon(p, q, base=2))
    divergence = max(0.0, float(entropy(p, q, base=2))) if not missing else None
    return {
        'support_types': len(support), 'target_types_absent_in_reference': missing,
        'kl_target_reference_bits': divergence,
        'cross_entropy_target_reference_bits': bits(p) + divergence if divergence is not None else None,
        'js_divergence_bits': distance**2, 'js_distance_sqrt_bits': distance,
        'kl_and_cross_entropy_status': 'infinite_zero_reference_probability' if missing else 'finite',
    }


def empirical(corpus, order):
    unigram = bits(corpus.counts.values())
    curve = [{'context': 0, 'events': sum(corpus.counts.values()), 'bits_per_token': unigram}]
    adjacent = None
    for length in range(1, max(1, order - 1) + 1):
        sequences = Counter(tuple(s[i:i + length + 1]) for s in corpus.sentences for i in range(len(s) - length))
        if not sequences:
            curve.append({'context': length, 'events': 0, 'bits_per_token': None})
            continue
        contexts = Counter()
        for seq, n in sequences.items():
            contexts[seq[:-1]] += n
        joint = bits(sequences.values())
        context_entropy = bits(contexts.values())
        conditional = max(0.0, joint - context_entropy)
        total = sum(sequences.values())
        curve.append({'context': length, 'events': total, 'bits_per_token': conditional})
        if length == 1:
            following = Counter()
            for (_, word), n in sequences.items():
                following[word] += n
            previous = {context[0]: n for context, n in contexts.items()}
            rows = [
                {'left': a, 'right': b, 'count': n, 'pmi_bits': math.log2(n * total / (previous[a] * following[b]))}
                for (a, b), n in sorted(sequences.items(), key=lambda pair: (-pair[1], pair[0]))
            ]
            adjacent = {'events': total, 'joint_entropy_bits': joint,
                        'conditional_entropy_bits': conditional,
                        'mutual_information_bits': max(0.0, context_entropy + bits(following.values()) - joint),
                        'pmi': rows}
    return {'unigram_entropy_bits': unigram, 'adjacent': adjacent, 'conditional_curve': curve}


def held_out(sentences, *, order, alpha, test_fraction, min_count):
    if len(sentences) < 2:
        return {'status': 'unavailable', 'reason': 'At least two segments are required for the train/test split.'}
    split = len(sentences) - math.ceil(len(sentences) * test_fraction)
    train, test = sentences[:split], sentences[split:]
    vocabulary = {w for w, count in Counter(w for s in train for w in s).items() if count >= min_count}
    if not vocabulary:
        return {'status': 'unavailable', 'reason': 'No training words meet the minimum count. Lower it or use more text.'}
    # None is the unknown symbol and never collides with a user token.
    # A shorter history represents segment start, so events never span segments.
    def events(sentence):
        mapped = [w if w in vocabulary else None for w in sentence]
        for i, word in enumerate(mapped):
            yield tuple(mapped[max(0, i - order + 1):i]), word

    context_count, ngram_count = Counter(), Counter()
    for sentence in train:
        for context, word in events(sentence):
            context_count[context] += 1
            ngram_count[(context, word)] += 1

    rows = []
    for segment, sentence in enumerate(test, split + 1):
        for i, (context, word) in enumerate(events(sentence), 1):
            probability = (ngram_count[(context, word)] + alpha) / (context_count[context] + alpha * (len(vocabulary) + 1))
            rows.append({'segment': segment, 'position': i, 'word': sentence[i - 1], 'unknown': word is None,
                         'probability': probability, 'bits': -math.log2(probability)})
    mean = math.fsum(r['bits'] for r in rows) / len(rows)
    unknowns = sum(r['unknown'] for r in rows)
    return {'status': 'ok', 'train_segments': len(train), 'test_segments': len(test),
            'train_tokens': sum(map(len, train)), 'test_tokens': len(rows),
            'prediction_vocabulary_size': len(vocabulary) + 1, 'unknown_tokens': unknowns,
            'unknown_rate': unknowns / len(rows), 'cross_entropy_bits_per_token': mean,
            'perplexity': 2**mean, 'surprisal': rows}


def compression(sentences):
    data = json.dumps(sentences, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    packed = zlib.compress(data, level=9)
    return {'input_bytes': len(data), 'compressed_bytes': len(packed),
            'compressed_bits_per_input_byte': 8 * len(packed) / len(data),
            'ratio': len(packed) / len(data), 'zlib_version': zlib.ZLIB_RUNTIME_VERSION}
