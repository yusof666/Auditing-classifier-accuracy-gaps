# Auditing classifier accuracy gaps

**Research data, version 1.0** for *Auditing classifier accuracy gaps with fallible predictions and a fixed labeling budget*.

How should a team spend a fixed number of labels when its classifiers disagree? These records let readers compare the error of each sampling design on the observed labels with its worst-case risk bound. The unit of the main comparison is a dataset. Five overlapping splits measure variation within that dataset.

## Start with the results

| Question | Data | Coverage |
| --- | --- | --- |
| What happened on each benchmark? | [Per-dataset errors](results/by_dataset.csv) and [overall estimates](results/performance.csv) | Seven evaluation datasets |
| How do budget and risk limits affect the result? | [Split-level risks](results/risk.csv), [bounds](results/bounds.csv), [simulations](results/mc.csv) | 35 splits, 665 settings, including 105 primary settings |
| Does the comparison travel across review sources? | [Text transfer](text/by_domain.csv) | Amazon, IMDb and Yelp held out in turn |
| What changes if the auditor must choose one allocation? | [Pool-level results](shift/by_pool.csv) and [family summaries](shift/summary.json) | Seven later sensor batches and one held-out participant pool, 56 settings |
| How sensitive are the results to label changes or simple mixtures? | [Local intervals](diagnostics/tables/local_records.csv) and [blend comparisons](diagnostics/tables/blends.csv) | Retrospective analyses on the same records |
| Which numbers generated the plots? | [Figure values](figures/values.json) | Figures 2–4 |

Under ordinary predictions the constrained design had 0.566 times the geometric mean error of the unstratified prediction-difference estimator. The fixed stratified residual comparator was more precise on all seven datasets. Its worst risk provably exceeded the target on 20 of the 35 splits. In the separate transfer study the single-plan alternative missed its 5% margin on the sensor data.

## Verify the tables offline

From the repository root, use Python 3.10 or later with assertions enabled. No package installation, network connection or GPU is needed.

```sh
python -B verify.py
```

The script checks [file digests](SHA256SUMS), reconstructs both tabular runs byte for byte, recalculates the main tables and two Holm-adjusted tests, verifies the recorded quota totals and transfer summaries, and checks the sensitivity tables and plot values. To keep the reconstructed files, use `python -B verify.py --out regenerated` with a directory that does not yet exist.

The checks start from the study's recorded aggregate outputs. They do not train models, recover individual labels, rerun the original simulations or prove the theoretical results. See the [data dictionary and study design](DATA.md) for units, method names and limitations.

## Sources and reuse

The [source index](sources/uci.csv) lists the 14 UCI records, their creators, DOIs, roles in the study, download links, archive sizes and SHA-256 digests. The underlying benchmarks remain with the [UCI Machine Learning Repository](https://archive.ics.uci.edu/). No source archives, individual reviews, participant records or row-level model outputs for the benchmarks are redistributed here.

Please cite the original datasets separately when using them. Their providers' terms apply. In particular, the description of [UCI 224](https://archive.ics.uci.edu/dataset/224/gas+sensor+array+drift+dataset) specifies research use only, while its license section displays CC BY 4.0. Consult the source before any redistribution. The repository's [software license](LICENSE) does not grant rights to third-party datasets.

When citing these derived results, give the study title, the dataset version and the GitHub URL of the specific commit used. The study authors used OpenAI Codex for programming, analysis and preparation of the research materials.
