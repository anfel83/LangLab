# LangLab

LangLab is a local research prototype for exploring text corpora, linguistic patterns and semantic relationships. It runs a Python server on your own computer and provides a browser interface. Counts and visualisations describe the data you supply; they are not validated claims about an entire language.

## Features

- Import text, manage local corpus libraries and search concordance lines, collocates, clusters and keywords.
- Examine word frequencies, rank–frequency distributions and lexical and information-theoretic measures.
- Train Word2Vec models, explore word similarities and compare contextual embeddings.
- Analyse learner-corpus documents and compare groups using user-provided metadata.
- Work with parallel corpora: pair corresponding lines or use automatic sentence alignment, search either side, review pairs and export results.
- Explore dependency annotations, IPA predictions and online research references.
- Export selected tables as CSV or Excel and preserve research sessions locally.

Feature and model coverage varies by language. Language detection is an offline heuristic and can return an uncertain result; check the label and tokenisation for your data. Automatic alignment, tagging and transcription are suggestions that require review.

## Requirements

- Python 3.13 (the version used in the existing development environment).
- A modern browser and a local terminal.
- On Linux, ICU development headers, `pkg-config` and a C++ compiler may be needed to install PyICU. For example, Debian/Ubuntu packages include `libicu-dev`, `pkg-config` and `build-essential`.
- Optional: eSpeak NG for IPA transcription; SimAlign for parallel word-correspondence suggestions.

Dependencies are pinned in `requirements.txt`. Model downloads and some corpus sources require internet access; the core server and local text analysis run on your machine.

## Installation

```bash
git clone https://github.com/anfel83/LangLab.git
cd LangLab
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

To use optional parallel **word** correspondence suggestions, install SimAlign separately:

```bash
python -m pip install 'simalign==0.4'
```

Automatic sentence alignment uses a multilingual sentence-transformer model; the first use may download model files. Line-paired passage search works without these model downloads. Fresh installation across platforms has not yet been verified.

## Run

```bash
PYTHONHASHSEED=0 python app.py
```

Open <http://127.0.0.1:8765> on the same computer. Stop the server with Ctrl+C. Use `python app.py --port 8766` if the default port is occupied. LangLab binds to loopback; it is not configured for public deployment.

## Getting started

1. In **Corpus library**, import a text file or choose a built-in sample. Check the detected language and tokenisation; select **Analyse corpus** if results have not yet been calculated.
2. Use **Corpus results** for frequencies and the rank–frequency graph, or **Search and concordance** for occurrences in context.
3. For learner corpora, select files under **Learner corpora** and analyse each document. Group comparisons accept a UTF-8 metadata CSV with a `file` column and a group column containing exact file names.
4. For parallel corpora, sign in and open **Parallel corpora**. Upload equal numbers of text files under Corpus 1 and Corpus 2, choose their languages and select **Create and align corpus**. Files are saved to your library and paired in alphabetical filename order. Automatic sentence alignment starts when a parallel corpus opens; you can also pair matching lines in already aligned files. Check each suggestion before treating it as a translation.
5. Use **Research question** to search online metadata. Crossref searches send the question to Crossref; external article access depends on the publisher or your institution.

Parallel search highlights the matching words in the source passage and, by default, suggested corresponding words in the paired passage. Word suggestions require SimAlign and its multilingual model; they are automatic suggestions and can be turned off for passage-only search.

Parallel line pairing requires one non-empty corresponding passage on each line and equal line counts, up to 400 lines per document. Prepared alignments are held in memory and must be prepared again after restarting or changing files. Search shows up to 100 matches; all prepared pairs can be exported.

## Accounts and local data

The library stores accounts, corpora and saved work in `data/library.sqlite3` by default. This directory is excluded from Git. Back up your own data separately and check corpus licences before importing, sharing or publishing material. Never commit passwords, SMTP credentials, API keys, model caches or private corpora.

For local administration, run `python setup_admin.py`. The default administrator username is `admin`; set `LANGLAB_ADMIN_USERNAME` before running both the setup command and server to choose another name. New user registration through email requires SMTP configuration: `LANGLAB_SMTP_HOST`, `LANGLAB_SMTP_PORT`, `LANGLAB_SMTP_FROM`, `LANGLAB_SMTP_USER` and `LANGLAB_SMTP_PASSWORD`. Supply secrets through your environment or a secure local mechanism, not the repository. Some features can be explored without signing in.

## Tests

With the virtual environment active:

```bash
PYTHONHASHSEED=0 python -m unittest discover -s tests -v
node tests/test_language_detection.js
node tests/test_language_sync.js
```

The HTTP integration tests need permission to create loopback sockets. Optional `tests/browser_*.py` checks require Playwright, a compatible browser and a running server; some require downloaded language models. Their presence does not imply they have passed on every platform.

## Data and attribution

The English, French, German and pre-segmented Chinese demonstration texts are synthetic. The optional bundled Alice text is from the NLTK Project Gutenberg selection; see `samples/gutenberg-README.txt` for source notes. External corpora, model weights, user databases, private files and credentials are not included.
