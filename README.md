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

## Resource Manager

Open **Resource Manager** in the analysis-area navigation, sign in, and select **Refresh resource status**. The corpus button opens the existing catalogue and licence-aware import tools. The local administrator can explicitly preload the models used by the existing GloVe, sentence encoder, Stanza and SimAlign workflows. Word2Vec is trained from the active corpus as before. eSpeak NG and optional SimAlign still require their existing installation procedures. The inventory reports installed package versions and models loaded in the current process; it does not certify cached weights, disk usage on other volumes, or offline operation. Downloads can take substantial storage and time; review provider terms first. No additional corpus provider or new embedding algorithm is introduced.

**Backups:** the administrator can make a consistent SQLite snapshot, including all users and saved corpora, under `backups/` next to the active database (normally `data/backups/`). The directory must be private (0700 on Linux) and backups are created with mode 0600. These files are not encrypted; protect them and never commit or share them. To restore without overwriting existing data, stop the server and run:

```bash
python resource_manager.py data/backups/library-EXAMPLE.sqlite3 data/restored.sqlite3
LANGLAB_DB_PATH="$PWD/data/restored.sqlite3" PYTHONHASHSEED=0 python app.py --port 8765
```

Substitute the real backup filename. The destination must not exist. This leaves the original database intact; reverting means stopping the server and starting with the original database setting. Backups cover the database, not external model caches, environment credentials, or files outside the library.

**Credentials:** use the existing `LANGLAB_SMTP_*` environment variables (see `.env.example` for names only). The example is not automatically loaded; configure them using your local shell or secret manager. The resource screen reports whether each field is set, not whether authentication works. It does not store API credentials or add keyring integration. Keep private datasets and model caches outside the Git checkout or in ignored directories. Existing database initialisation remains unchanged.


## Language compatibility

Automatic Unicode tokenisation uses ICU dictionary boundaries on segments containing Han, Japanese kana, Thai, Lao, Khmer or Myanmar script. Other segments retain the original Unicode word-run rules. Manual pre-segmented input is unchanged. This affects new analyses of these scripts; recompute older statistics/models before comparing across tokeniser versions. The report identifies the tokenisation detail. Whole-word search uses ICU boundaries for these scripts, with original character offsets. ICU boundaries are approximate, not a linguistic gold standard; see [ICU word boundary documentation](https://unicode-org.github.io/icu/userguide/boundaryanalysis/).

English GloVe is restricted to English-labelled corpora; train Word2Vec on other languages. Stanza and eSpeak use the installed language catalogues and require explicit selection when there is no match; unsupported languages never silently select English. Automatic language detection remains a heuristic, not universal; verify the declared corpus language. Contextual comparisons ask for each passage's language. MiniLM uses its [documented training coverage](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html); mBERT word alignment uses the [documented training languages](https://github.com/google-research/bert/blob/master/multilingual.md#list-of-languages), with passage-only search available outside that list. Other locally configured encoders are explicitly unverified. These checks do not prove model accuracy, dialect coverage or correct language declarations. Manual alignment and imported CoNLL-U remain available independently of pretrained model coverage.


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
