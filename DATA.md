# Data dictionary and study design

The study estimates all ten pairwise accuracy differences in a five-classifier panel from one sample. Each review costs one label. The recorded outcomes treat the published benchmark labels as correct. Fields with empty CSV cells have no applicable value or no measurement for that method. UTF-8 text, decimal points and comma separators are used throughout.

## Tabular records

[Development](records/dev/) contains three datasets with three seeds each. [Evaluation](records/test/) contains seven different datasets with seeds 11, 29, 47, 71 and 97. Each numeric filename is a UCI ID. Each JSON file contains an ordered array of splits. The index supplies metadata, dataset order and the SHA-256 of the original aggregate JSON. Insert the concatenated arrays into the empty `metadata.items` field in that order and serialize with Python's default `json.dumps` to reproduce the original bytes. The five MAGIC splits carried over after a line-ending fix to the HTRU2 loader are included once. No partial run should be added.

For each seed, the first two fifths of a shuffled dataset, rounded down, formed the training sample. For Landsat, Optical Digits and Pen Digits the original train and test files were concatenated before shuffling. Scaling used training observations only. Logistic regression, a decision tree, seven-nearest neighbors, a random forest and extremely randomized trees formed the panel. The simulations used 512 repetitions in development and 2,048 in the main study. The original numerical environment used Python 3.12.13, NumPy 2.5.1, SciPy 1.18.0 and scikit-learn 1.7.2. The table checks use only the Python standard library.

| Field | Meaning |
| --- | --- |
| `desc` | Dataset, seed, dimensions, split size, fit time and digests. Each split has 19 entries under `records`. |
| `pool`, `test` or `N` | Number of evaluation examples before dropping agreements |
| `disagreements` or `n` | Cases with at least two different votes. Agreements contribute zero to every gap. |
| `state` | `clean` uses the mean probability vector mixed with 5% uniform mass. `tree` uses the smoothed tree alone. `shift` puts 90% of the mass on a least probable voted class and retains 10% of the ordinary vector. This artificial proxy differs from actual time drift. |
| `frac`, `B` | Budget fraction and resulting integer count of distinct labels, based on disagreements |
| `scale` or `rho` | Allowed worst-risk factor. The cap is the factor times `L`. |
| `L`, `W`, `P` | Lower benchmark, risk upper bound and proxy-predicted loss, all on the centered total scale |
| `MSE` or `R` | Squared Euclidean error of the centered total averaged over the sampling design or simulations |
| `pair_mse` or `mse` | Mean squared error per accuracy gap, equal to total-scale error divided by 2N² for five classifiers. Some printed tables multiply this quantity by one million. |
| `strategy` | Pairs of probability and design. Each design gives the grouping, integer quotas in `take` and correction weights in tenths in `steps`. The guarantee averages over the lottery and the subsequent sample. |
| `W_L`, `feasible`, `support`, `calls`, `gap` | Bound divided by L, feasibility flag, number of plans in the mixture, optimization calls and numerical gap. In the transfer calibration fields, `gap` instead denotes confidence minus accuracy. |
| `setup`, `selection_seconds`, `seconds`, `fit` | Timings in seconds. Timings vary by hardware. |

Each main split has nine ordinary and nine adverse settings crossing fractions 0.05, 0.10 and 0.20 with factors 1.10, 1.25 and 1.50. The tree uses the primary setting only. The primary comparisons fix 0.10 and 1.10. [Pool metadata](results/pools.csv) gives sizes and budgets. [Sensitivity](results/sensitivity.csv) aggregates all 19 conditions. In [risk.csv](results/risk.csv) each method column is a pairwise MSE. In the sensitivity table the method columns are geometric mean ratios with the constrained design in the numerator.

## Comparators and inference

| Identifier | Design |
| --- | --- |
| `guarded` / `full` | Constrained audit with correction and a possible lottery between two plans |
| `proxy` / `active` | Minimize the predicted loss without the constraint |
| `worst` / `safe` | Minimize the risk upper bound |
| `ppi` / `fsr` | Fixed stratified residual comparator with optimized quotas |
| `center`, `no_offset` / `center_mix` | One center-only group, or a constrained center-only mixture across groupings |
| `one_cell`, `no_clustering` | Restrict the library to a single group or exclude clustering |
| `safer_end` | Endpoint of the full design’s lottery with the smaller W |
| `kmeans`, `kmeans_diff` / `prop` | Proportional allocation with center or residual correction |
| `uniform`, `disagree`, `difference` | Simple random sampling on the whole pool, on disagreements, or on disagreement residuals |
| `oracle_diff` | Diagnostic coefficient fitted with true labels |
| `ams`, `residual`, `ppat`, `ppat_half` | Matched without-replacement importance sampling with the levelled unbiased risk estimator. The PPAT adaptations use coefficients 1 and 0.5. |

[Per-dataset results](results/by_dataset.csv) average MSE over the five splits **before** dividing the constrained error by each alternative. A ratio below one favors the constrained audit. [Overall results](results/performance.csv) give the geometric mean (`gm`) and range of these ratios across datasets. A value of 1 in `analytic` identifies exact design risks. The [sign tests](results/summary.json) use dataset-level signs after dropping exact ties and adjust the two one-sided probabilities with Holm's procedure. Additional settings and overlapping folds do not enlarge that sample.

[Simulations](results/mc.csv) report averages and standard errors (`_se`) over repeated audits. `hit` is the probability of choosing a true leader and `regret` is its expected accuracy shortfall, averaging over estimated ties. These standard errors describe simulation noise on a fixed pool. In [bounds](results/bounds.csv) the endpoints and widths are divided by L. A large upper bound alone cannot establish a violation. The `exceeds_minimax_factor` flag requires a lower endpoint above 1.10 times the minimum feasible library bound, allowing for numerical tolerance.

## Separate evidence

- **Text.** [Fold records](text/transfer.json) and [method rows](text/by_domain.csv) use UCI 331. Each source is held out in turn. Exact normalized overlaps with that target are removed from the other two training sources. The three 1,000-example targets share training domains. The ordinary proxy is called `ordinary` here. The CSV uses the analytic MSE when available and lists simulated values separately.
- **Diagnostics.** The [simple blends](diagnostics/tables/blend_records.csv) mix a candidate with the minimum-bound plan up to the allowed risk limit. [Local intervals](diagnostics/tables/local_records.csv) use [profiles](diagnostics/profiles.json) for 108 tabular and text settings, three methods and six percentages of potentially changed disagreement labels. `k` is the allowed count and `used` the count in the selected lower-bound example. `covered`, `breach` and `open` distinguish guaranteed coverage, certified failure and unresolved cases. These are retrospective calculations.
- **Transfer.** Wine was used only to check data processing. Training used Gas batches 1–3 and the official HAR training subjects. Gas batches 4–10 and the unseen HAR subjects form eight evaluation pools. In the [pool table](shift/by_pool.csv) each pool has seven conditions. At temperature 1 the factors are 1.10, 1.15, 1.25, 1.50 and 2.00. Temperatures 0.5 and 2 use factor 1.10. The supplied probability vector is raised to the reciprocal temperature and normalized. Calibration uses disagreements only. `ece` uses ten equal-width bins, `brier` is the multiclass Brier score, and bound endpoints in this table are on the centered total scale.
- **Transfer methods.** `single` commits to one safe center-only plan. `cert_mix` combines the fixed residual comparator with the minimum-bound plan when needed. `sis` samples residuals by importance within strata. `path0.0`, `path0.5` and `path1.0` move from a residual proposal toward uniform sampling. These four adaptations use 4,096 simulations per pool at factor 1.10. The 600 CSV rows are method measurements across 56 settings. The [family summaries](shift/summary.json) use geometric means within each source, with no pooling across sources. The three decision flags record the 5% single/full margin, the 10% single/FSR margin and stability of the 5% margin under both temperature changes.
- **Plots and calculations.** In [figure data](figures/values.json), `original` gives ratios against difference, FSR and the center mixture in that order. `cases` gives predicted and measured ratios to the center mixture for single and full. `curves` gives the risk factor, measured full/FSR and single/FSR, then the same two predicted ratios. Figure 1 illustrates the process. The [theory directory](theory/) and [balance check](shift/balance_check.json) contain separate synthetic calculations.

## What the hashes cover

[SHA256SUMS](SHA256SUMS) covers every distributed file except itself. The original run metadata also records historical digests for inputs, programs and plans. The [plan manifest](shift/results/plans/seal.json) preserves the digest chain for the recorded aggregate plans. It also names arrays that are intentionally omitted to avoid sharing benchmark row-level predictions. The offline verifier checks the manifest digest and every distributed plan. The original records were locked locally without an independent timestamp.
