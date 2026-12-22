# PopCorn · Visual excitement

**Sleeping AI** · 98,177 parameters · Experimental

A small, self-contained image model for apparent visual energy and drama. It
supports an optional **Exciting** topic on PopCorn without changing HF datasets
or original source categories. Video estimates average three sampled full frames;
they do not measure motion.

## Measured result

Evaluated once on a fresh **800-image** EmoSet test sample, using a threshold
selected only on 800 validation images:

| Measure | Result |
| --- | ---: |
| Total parameters, including encoder | 98,177 |
| AUROC | 0.834 |
| Average precision | 0.553 |
| Positive-class prevalence | 15.75% |
| Precision at selected threshold | 66% (33 / 50) |
| Recall | 26.2% (33 / 126) |
| Relative score threshold | 85.4 / 100 |
| Refinement training time on Mac MPS | 158 seconds |

Scores are **relative model indices, not calibrated probabilities**. At the
selected threshold, 17 of 50 flagged benchmark images were false positives,
and 93 of 126 benchmark positives were missed. This favors a smaller discovery
category over broad coverage. Benchmark performance does not establish accuracy
on Threads/Yappy; those collections have no held-out human excitement labels.

## Model and training

The complete inference network retains the first six ImageNet-initialized
MobileNetV3-small feature stages (81,488 parameters), pools their 40 channels,
and applies a 40 → 256 → 24 → 1 classifier (16,689 parameters). No external
encoder, embedding API or larger model is required at inference.

A larger MobileNet binary teacher is used **only during local training**. Labels
are EmoSet's human-consensus `excitement` class versus its seven other emotion
classes. This is an imperfect proxy for general energetic, dramatic or stimulating
content; some drama/fear/anger examples can receive negative labels.

The initial pilot used 2,400 training images and failed the predeclared precision
gate. A single refinement added 1,600 varied training negatives, expanded validation
to 800 images and used 800 fresh test images. The first test set was excluded from
the refinement entirely. Exact source-content hashes are disjoint across splits;
perceptually similar images may remain. Model selection uses validation AP.

| Run | Test images | AUROC | Precision | Recall | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| Initial | 400 | 0.813 | 57.9% | 18.6% | Failed |
| Refined | 800 | 0.834 | 66.0% | 26.2% | Passed |

These are different test samples, not a paired comparison. Both complete reports
are retained in [results/](results/). The release gate requires AUROC ≥ .65,
AP ≥ 1.5 × prevalence, precision ≥ .60 and recall ≥ .15. It is an exploratory
engineering check, not a certification of human-rated excitement.

## Use and limits

Use the model for experimental media discovery. It does not infer a person's
feelings, identity or preferences, and does not assess technical quality,
attractiveness or safety. BRISQUE remains a separate technical-quality model.
No temporal action understanding, scene-level duplicate control, social-media
human validation or demographic fairness evaluation has been established.

Training images and weights are excluded from public code releases. Upstream
[EmoSet terms](https://github.com/JingyuanYY/EmoSet) specify non-commercial
research use and prohibit dataset/altered-image redistribution. Do not treat
this artifact as commercially licensed. No training images are published here.

Checkpoint SHA-256: `9862a151f3287c8d59e689344e3a25e1fed27b931b67ff86ddb9980eb2105e86`.

Jingyuan Yang et al., *EmoSet: A Large-scale Visual Emotion Dataset with Rich
Attributes*, ICCV 2023. [Paper](https://arxiv.org/abs/2307.07961).
