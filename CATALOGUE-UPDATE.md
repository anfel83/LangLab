# Corpus catalogue

Use the **Corpus catalogue** in the local LangLab sidebar to find sources by name, language or access type. The list has 34 entries. Eight offer release-pinned UD 2.18 test splits, which import sentence text. Six Wikipedia editions from Hugging Face offer direct article selection in English, French, German, Spanish, Portuguese and Italian. Each Wikipedia article is saved as a separate document with its title and original URL in the attribution metadata. Other entries point to official access routes. Where allowed, choose **Import a permitted local text extract** to record its exact dataset URL, release and terms.

Sign in to import into your library. Review the linked terms before downloading. Choose **Download test split into library** for UD sources or set an article range and choose **Import Wikipedia articles**. Imported corpora appear in the header's corpus picker. Open one and expand **Original corpus source & licence** for its metadata. Original import checksums stay available after local editing. For term-by-term details see [METHODS.md](METHODS.md#corpus-catalogue-import).

The catalogue has no extra runtime dependencies. The source update adds one SQLite table for import provenance. Existing accounts, uploaded texts, and highlights use their previous tables.

## Verification

The Chrome catalogue workflow uses synthetic upstream fixtures and exercises source filtering, direct and manual import, saved provenance, and corpus analysis. Separate live import checks verified the eight UD test splits and the first ten real articles from each of the six Wikipedia editions.
