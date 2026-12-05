"""Descriptive counts over user-segmented pronunciation data."""
from collections import Counter
import hashlib
import math

from engine import InputError


def analyse(payload):
    text = payload.get('text')
    if not isinstance(text, str) or not text.strip() or len(text) > 500_000:
        raise InputError('Enter pronunciation data of up to 500,000 characters.')
    phonemes = Counter()
    syllables = Counter()
    entries = []
    weighted_entries = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        columns = line.split('\t')
        if len(columns) not in (2, 3):
            raise InputError(f'Line {number}: use word, pronunciation and optional frequency separated by tabs.')
        word, pronunciation = columns[0].strip(), columns[1].strip()
        tokens = pronunciation.split()
        if not word or not tokens:
            raise InputError(f'Line {number}: provide a word and space-separated phonemes.')
        if len(columns) == 3:
            try:
                frequency = int(columns[2])
            except ValueError as error:
                raise InputError(f'Line {number}: frequency must be a positive whole number.') from error
            if not 1 <= frequency <= 1_000_000_000:
                raise InputError(f'Line {number}: frequency must be between 1 and 1,000,000,000.')
        else:
            frequency = 1
        if tokens[0] == '.' or tokens[-1] == '.' or any(a == b == '.' for a, b in zip(tokens, tokens[1:])):
            raise InputError(f'Line {number}: put a single syllable separator between phonemes.')
        current = []
        has_syllables = '.' in tokens
        for token in tokens:
            if token == '.':
                syllables[tuple(current)] += frequency
                current = []
            else:
                phonemes[token] += frequency
                current.append(token)
        if has_syllables:
            syllables[tuple(current)] += frequency
        entries.append({'word': word, 'pronunciation': pronunciation, 'frequency': frequency,
                        'explicit_syllables': has_syllables})
        weighted_entries += frequency
    if not entries:
        raise InputError('Enter at least one pronunciation.')
    total = sum(phonemes.values())
    entropy = -sum((count / total) * math.log2(count / total) for count in phonemes.values())
    return {
        'source_sha256': hashlib.sha256(text.encode()).hexdigest(),
        'entries': entries, 'entry_count': len(entries), 'weighted_entries': weighted_entries,
        'phoneme_tokens': total, 'phoneme_types': len(phonemes), 'entropy_bits': entropy,
        'inventory': [{'phoneme': phoneme, 'count': count} for phoneme, count in phonemes.most_common()],
        'syllables': [{'sequence': ' '.join(sequence), 'count': count} for sequence, count in syllables.most_common()],
        'frequency_interpretation': 'Each entry has weight one unless a frequency is supplied.',
        'syllable_interpretation': 'Only entries with explicit dot separators contribute to syllable counts.',
    }
