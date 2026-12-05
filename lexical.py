"""Descriptive lexical metrics over an explicitly tokenised corpus."""
from collections import Counter
import math

import numpy as np
import regex
from scipy.stats import hypergeom

GRAPHEME = regex.compile(r'\X')


def frequency_rows(counts):
    total = sum(counts.values())
    return [
        {'item': item, 'count': count, 'per_million': count * 1e6 / total}
        for item, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    ]


def mtld_direction(tokens, threshold):
    types, length, factors = set(), 0, 0
    for word in tokens:
        types.add(word)
        length += 1
        if len(types) / length <= threshold:
            factors += 1
            types.clear()
            length = 0
    if length:
        factors += (1 - len(types) / length) / (1 - threshold)
    return len(tokens) / factors if factors else None


def mattr(tokens, window):
    if len(tokens) < window:
        return None
    counts = Counter(tokens[:window])
    distinct_sum = len(counts)
    for i in range(window, len(tokens)):
        outgoing = tokens[i - window]
        counts[outgoing] -= 1
        if not counts[outgoing]:
            del counts[outgoing]
        counts[tokens[i]] += 1
        distinct_sum += len(counts)
    return distinct_sum / (window * (len(tokens) - window + 1))


def length_distribution(counts):
    size = sum(counts.values())
    mean = sum(length * count for length, count in counts.items()) / size
    return {
        'mean': mean,
        'sample_sd': math.sqrt(sum(n * (x - mean)**2 for x, n in counts.items()) / (size - 1)) if size > 1 else None,
        'rows': [{'length': length, 'count': n} for length, n in sorted(counts.items())],
    }


def growth_curve(tokens):
    # Evaluate at every token; export up to 256 evenly spaced checkpoints including endpoints.
    checkpoints = set(np.linspace(1, len(tokens), min(256, len(tokens)), dtype=int).tolist())
    types, points = set(), []
    for i, word in enumerate(tokens, 1):
        types.add(word)
        if i in checkpoints:
            points.append({'tokens': i, 'types': len(types)})
    fit = None
    if len(points) >= 3 and points[-1]['types'] > points[0]['types']:
        x = np.log10([p['tokens'] for p in points])
        y = np.log10([p['types'] for p in points])
        slope, intercept = np.linalg.lstsq(np.column_stack((x, np.ones_like(x))), y, rcond=None)[0]
        fitted = intercept + slope * x
        for row, estimate in zip(points, fitted):
            row['fitted_types'] = float(10 ** estimate)
        fit = {'beta': float(slope), 'K': float(10 ** intercept),
               'rmse_log10': float(np.sqrt(np.mean((y - fitted)**2)))}
    return {'points': points, 'fit': fit}


def analyse(corpus, report, *, window, draw_size, threshold, order):
    tokens = [word for sentence in corpus.sentences for word in sentence]
    n = len(tokens)
    counts = corpus.counts
    unique_graphemes = {word: GRAPHEME.findall(word) for word in counts}
    characters, word_lengths = Counter(), Counter()
    for word, count in counts.items():
        graphemes = unique_graphemes[word]
        word_lengths[len(graphemes)] += count
        for grapheme in graphemes:
            characters[grapheme] += count
    token_grams = Counter(tuple(s[i:i + order]) for s in corpus.sentences for i in range(len(s) - order + 1))
    gram_rows = frequency_rows(token_grams)
    forward = mtld_direction(tokens, threshold)
    backward = mtld_direction(tokens[::-1], threshold)
    frequencies = np.asarray(list(counts.values()))
    hdd = None
    if n >= draw_size:
        # Evaluate once per distinct frequency instead of once per vocabulary type.
        levels, multiplicity = np.unique(frequencies, return_counts=True)
        hdd = float(np.dot(hypergeom.sf(0, n, levels, draw_size), multiplicity))
    coverage, cumulative = [], 0
    ranks = {k for k in (1, 10, 50, 100, 500, 1000, len(counts)) if k <= len(counts)}
    required = {f'{int(level * 100)}%': None for level in (.5, .8, .9, .95, .99)}
    residuals = []
    fit = report['fit']
    for row in report['rows']:
        rank = row['rank']
        cumulative += row['count']
        share = cumulative / n
        if rank in ranks:
            coverage.append({'rank': rank, 'token_share': share})
        for goal in required:
            if required[goal] is None and share >= int(goal[:-1]) / 100:
                required[goal] = rank
        if fit:
            x = math.log10(rank)
            residuals.append({'rank': rank, 'log_rank': x, 'residual': math.log10(row['count']) - fit['intercept'] - fit['slope'] * x})
    return {
        'tokens': n, 'types': len(counts), 'segments': len(corpus.sentences),
        'ttr': len(counts) / n, 'mattr': mattr(tokens, window),
        'mtld': (forward + backward) / 2 if forward is not None and backward is not None else None,
        'mtld_directions': {'forward': forward, 'reverse': backward},
        'hdd': hdd, 'hdd_ttr': hdd / draw_size if hdd is not None else None,
        'hapax': report['hapax'], 'dis_legomena': sum(count == 2 for count in counts.values()),
        'concentration_hhi': float(np.sum((frequencies / n)**2)),
        'coverage': coverage, 'coverage_required_types': required,
        'word_frequencies': report['rows'],
        'character_frequencies': frequency_rows(characters),
        'ngrams': {'order': order, 'types': len(token_grams), 'total': sum(token_grams.values()), 'rows': gram_rows},
        'word_lengths': length_distribution(word_lengths),
        'segment_lengths': length_distribution(Counter(map(len, corpus.sentences))),
        'zipf': {'fit': fit, 'residuals': residuals},
        'heaps': growth_curve(tokens),
    }
