# LangLab corpus batch import

This update is based on the `langlab-source.zip` snapshot provided on 2026-12-09. It does not contain a replacement library database or redistribute corpus text. The importer downloads directly on the user's own machine or reads matching ZIP archives already there. It adds corpora to the signed-in local account in the existing SQLite library, under **Downloaded corpora**. No new Python dependencies or changes to the analysis engine are introduced.

## Run on your existing installation

From the installed project, use its existing Python virtual environment:

```bash
.venv/bin/python corpus_batch.py --starter --downloaded --samples --archive-dir "$HOME/Downloads" --lex-encoding cp850
```

If the app uses a different interpreter, use that interpreter instead. If it uses a non-default database path, set the same `LANGLAB_DB_PATH` as the running server. The importer prints the database path, source list, and terms before requesting permission. Type `YES` only if you are permitted to import those sources, then enter your existing LangLab credentials locally (password is hidden). Do not send credentials to ChatGPT. Avoid editing corpora in the browser while this command imports. Each dataset is committed separately; errors roll back the failing dataset and other sources continue. Refresh the library afterwards and choose a saved volume from the folder. Restart the app normally to see the expanded catalogue.

## Initial coverage

`--starter`: 12 languages, 24 distinct source entries, not 24 guaranteed successful downloads. Each language gets a Wikipedia article selection (10 articles by default) and a release-pinned UD r2.18 test split. English EWT, French GSD, German GSD, Spanish AnCora, Portuguese Bosque, Italian ISDT, Dutch Alpino, Swedish Talbanken, Finnish TDT, Arabic PADT, Chinese GSD (Traditional Chinese), Japanese GSD. UD uses original sentence text, not its annotation columns. Existing analysis tokenises and annotates the imported text; Japanese/Chinese require the existing PyICU dependency, grammatical analyses require the corresponding installed Stanza models. This is not comprehensive coverage of all languages LangLab can analyse. Use `--languages en es pt` to limit the starter set, `--articles 30` to request more articles. The existing provider response-size limit still applies.

`--samples`: COCA, GloWbE, COHA, Coronavirus, English-Corpora Wikipedia, TV, Movies, SOAP, Corpus del Español and Corpus do Português. Downloads sample datasets, not purchased full-text products. NOW and iWeb are not in the default batch because of their very large sample sets. The source page is https://www.corpusdata.org/formats.asp; check https://www.corpusdata.org/restrictions.asp and https://www.corpusdata.org/limitations.asp. Preserve provider restrictions on local use and redistribution; masked text stays masked. The data are not republished here.

`--downloaded`: prefers local, explicitly named COCA, SOAP, TV and Movies database/lexicon pairs when both names exist in the archive directory. If `--samples` is also selected, a failed named pair falls back to the provider's downloadable linear-text sample. Archive names alone do not prove that the lexicon is from the matching release. The uploaded English lexicons include legacy bytes; e.g., byte 0x82 in *cliché* and 0xA4 in *jalapeño* in TV are consistent with CP850/CP437 rather than CP1252. The example uses CP850 as an explicit working assumption for named English pairs, not a certified source encoding. Strict UTF-8/UTF-16 is the default for other files. If a linear source fails decoding, verify its encoding and retry that source with `--sample ID --encoding cp1252` (or the correct encoding). `--legacy-encoding` enables an explicit fallback for linear text; no replacement characters are inserted.

Files named `database.zip`, `database(1).zip`, etc. cannot be safely matched to lexicons by their names or overlapping integer word IDs. For a known matching pair:

```bash
.venv/bin/python corpus_batch.py --pair "Corpus del Español sample" es "$HOME/Downloads/database(1).zip" "$HOME/Downloads/span-samples-lexicon.zip" --lex-encoding cp1252
```

**Replace `database(1).zip` with the actual matching Spanish database archive**; this is a command syntax example, not a claim that the file is Spanish. A UTF-16 BOM is recognised in `auto` mode (e.g. the uploaded Portuguese-looking lexicon). `--local-sample span /path/to/text.zip` reads an already downloaded linear-text archive. `--list` lists the configured sources. See `--help` for all options.

## Storage and analysis limits

Each source is saved atomically in complete-document volumes: at most 200 documents, 1.5 million characters, 200,000 tokens and 30,000 casefolded types, with final validation by the existing engine. This keeps individual working volumes usable for the existing tools, but is not a new disk-backed whole-corpus query engine: pooled queries over every volume simultaneously are not implemented. Some existing specialised tools have smaller limits. A single oversized or unanalysable document aborts that source rather than silently truncating it. UD test split is kept as one document, as in the original importer. Temporary disk space is needed for large lexicon indexes and ZIP downloads. Corpus-data sources use documented numeric text IDs, offsets and surface forms; whitespace reconstructed from database rows is not original formatting. Blank surface fields become boundaries; documented standalone @ masks stay visible with boundaries; paragraph tags become boundaries. Original lemma/POS and source metadata tables are not imported, so this is not a replacement for the provider's original database or a verified grammatical annotation. The provider may contain other markers and noisy data. Inspect text and tokenisation before research use.

Deduplication is scoped to the same owner's matching dataset and source representation. A repeated document ID with the same normalised content is skipped; a repeated ID with different content aborts the import. Distinct source documents are preserved even when their text is identical, and a document occurring in two datasets is retained in each so each dataset's counts remain complete. This uses additional storage. Existing skipped records are not automatically restored; rerun the source import to recover records absent from that source. Original files are not changed. Corpus-source metadata stores links, archive hashes where applicable, transformations, and individual document checksums. Existing manual catalogue import behaviour is unchanged.

## Verification

The new batch tests exercise real temporary SQLite persistence, volume splitting, duplicate skipping, owner isolation, rollback, source metadata, actual engine counts and collocates, fixtures for the provider format and encoding, and the catalogue import path. Live source downloads failed due to network restrictions in the update environment; new endpoints, full sample parsing, installed browser operation, and the user's actual library remain unverified. No actual user database was available or modified. PyICU and Stanza are missing from the test sandbox; the unchanged original suite and the updated suite showed the same 19 missing-dependency errors. Do not treat test fixtures as corpus data.

### Duplicate lexicon ID hotfix
Repeated word IDs with exactly the same decoded surface form are accepted once; conflicting surface forms abort the source. Full uploaded COCA lexicon indexed successfully; full database reconstruction remains unverified. Run `--downloaded --lex-encoding cp850` to retry named local pairs without fetching the starter corpora or remote linear samples. Do not run two import processes concurrently.

### COCA linear-text record hotfix

The supplied COCA sample archive (SHA-256 `e253c04817f03b8124ac852e9c18591c2b73f4b6ab2ce7309b9f5ff1e70c4a9f`) contains 4,736 unique numbered documents in eight members. `text_blog.txt` line 262 starts with an unnumbered `@@`. The content and neighbouring IDs suggest it is a continuation of line 261 (textID 5134241), but that interpretation is not confirmed by the provider. The importer accepts this exact pair of decoded lines only (both SHA-256 values checked), retains the literal `@@` and line boundary, and records the interpretation and original line hashes in the document source metadata. Other malformed records are rejected atomically; the exception does not apply across members. Existing paragraph/masking transformations remain unchanged.

Full supplied-archive test: 4,736 documents, 49 volumes, 56,104,903 stored characters including volume separators, repeat import skips 4,736. Tested on a fresh temporary LangLab database, not the user's local database. No original POS or lemma annotations are imported by this linear-text path. Select volumes for analysis within the existing engine limits.

Local import (no download required):

```sh
.venv/bin/python corpus_batch.py --local-sample coca "$HOME/Downloads/coca-samples-text.zip"
```
