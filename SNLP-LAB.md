# Statistical NLP Lab

New workspace with 17 calculators. Open it from the normal LangLab navigation. Manual numerical arrays can be edited directly for small matrices, or as JSON for larger arrays and label/text data. Active corpus and current model modes use existing LangLab settings; unsupported parallel corpus selections are rejected rather than silently selecting one language. The old semantic map links to independent PCA diagnostics.

## Methods and limits

- Probability: adjacent-token contingency tables, joint/marginal/conditional probabilities, Bayes reversal. Distribution plots include empirical PMF/CDF, Bernoulli, binomial, Poisson, normal, beta, Student t, category/multinomial/Dirichlet moments. Undefined moments are displayed as undefined, not zero.
- Linear algebra: numeric matrices only, partial-pivot row reduction, inverse, LU, determinant via eigensolver panel, complex eigenvalues as text, rank, norms, multiplication, addition/subtraction, dot products, projection, SVD, pseudoinverse and low-rank reconstruction. Not a symbolic algebra system; row-operation descriptions are shown, not every intermediate augmented matrix. Eigenvector signs are arbitrary.
- Least squares: SciPy `lstsq`, optional intercept; manual trial slope; residuals, correlation/covariance for one predictor, Gaussian MLE, in-sample fit. Word lengths in corpus regression are Python code-point lengths, not grapheme counts. No causal inference. No-intercept centred R² may be negative.
- Optimisation: batch gradient descent with configurable learning rate, step count, initial weights, loss curve and analytic comparison. Bernoulli/categorical/Gaussian MLE; Beta prior MAP with shapes ≥1. No general symbolic optimisation or Bayesian posterior sampling.
- Distributional semantics: bounded top vocabulary, word-context window, raw counts, finite PMI/PPMI, segment TF-IDF, SVD and cosine similarity. Zero-vector neighbours omitted. These are exploratory methods; no external model or language-specific dictionary required. TF-IDF is based on segments, not library document boundaries. PMI unseen entries represented as zero for finite matrix operations. New independent PCA diagnostic can use a manually entered matrix or current word model; axes selected in JSON or small array editor. Original semantic map retained; diagnostic map uses collision-aware labels and point tooltips, with no change to original cosine geometry.
- Edit distance: unit-cost grapheme Levenshtein and restricted adjacent-transposition optimal string alignment, no unrestricted Damerau–Levenshtein. DP matrix exposed.
- N-grams: ordered held-out 80/20 split, additive and interpolated smoothing; interpolated continuation-count (Kneser–Ney-style) variant with additive base, not standard modified KN. No sentence-end event, no cross-segment counts. Compare perplexity only under equivalent tokenisation and vocabulary policy.
- Classification: labelled text supplied manually, multinomial NB and L2-regularised softmax regression. Training vocabulary fitted only on training documents. Explicit language and tokenisation settings; unseen words ignored. Stratified document cross-validation with independent-document assumption; no automatic group detection. User must avoid leakage across related documents.
- HMM: manual start/transition/emission probabilities, log-space Viterbi; no HMM training or pretrained POS tagger. UAS/LAS require aligned token indices/relations; BLEU is unsmoothed single-reference corpus BLEU on whitespace-separated tokens. Classification metrics use macro F1 across observed labels and zero for undefined class precision/recall. Bootstrap estimates mean percentile interval over supplied sampling units; corpus mode resamples segments, not documents. Supply independent document summaries for document-level analysis.
- All calculations are local and use existing NumPy, SciPy, regex and LangLab tokenisation. No external API or new model downloads. Numerical input is bounded; some tables are previewed/truncated and documented. JSON exports contain input text and should not be shared unintentionally. Inputs are never saved to the library automatically.

## Tests

`PYTHONHASHSEED=0 .venv/bin/python -m unittest discover -s tests -v`

`node --check static/snlp.js`

Optional browser: `.venv/bin/python -m unittest discover -s tests -p browser_snlp.py -v`

Known lecture fixtures: eigenvalues 3 and 6 for [[7,1],[-4,2]], no-intercept regression weight 0.4 and SSE 1.8, multiple-regression coefficients −0.5, 2.5, 1.5, inverse and LU reconstruction, probability .08, Huas/Haus distance 2, MLE 0.6. Scope is numerical and browser workflow verification, not universal linguistic accuracy or research validity.
