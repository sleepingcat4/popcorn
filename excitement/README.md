# PopCorn · Visual excitement

A local research model for **energetic, dramatic or stimulating content**. This
is separate from BRISQUE and technical quality. It does not assess anyone's
feelings, identity, attractiveness or personal preferences.

The complete student has **98,177 parameters**, including every encoder and
classifier parameter. Its first six MobileNetV3-small feature stages and compact classifier take a letterboxed 192 × 192 RGB image.
No larger encoder is required at inference. A frozen ImageNet MobileNet and a
supervised binary head provide training-only distillation targets; these are
explicitly outside the student and never ship with it.

Training uses EmoSet's human-consensus `excitement` label versus the other seven
classes. That visual-emotion benchmark is an imperfect proxy for the requested
definition. A bounded balanced training sample preserves original benchmark
splits and removes exact content duplicates across splits. Validation/test use
natural class prevalence. This is a convenience sample, not the full benchmark.
No Threads/Yappy human excitement labels exist in this experiment.

```sh
# From the repository root, using the existing local quality virtual environment:
quality/.venv/bin/python -m excitement.prepare
quality/.venv/bin/python -m excitement.train
quality/.venv/bin/python -m pytest excitement/test_model.py -q
```

Reports, images and checkpoints stay in ignored `excitement/data/` and
`excitement/runs/`. Existing HF datasets and original local source caches remain
unchanged. Training refuses to overwrite a saved checkpoint.

The report includes held-out AUROC, average precision, natural class prevalence,
and precision/recall at a threshold selected solely on validation. A release gate
requires test AUROC ≥ .65, AP ≥ 1.5 × prevalence, precision ≥ .60 and recall ≥ .15.
Passing this exploratory gate does not establish transfer to social media. Failed
experiments remain local and must not silently enable a public “Exciting” label.
Scores are relative indices, not calibrated probabilities. Video scores aggregate
sampled full frames; there is no temporal action understanding.

## Data terms and citation

The [official EmoSet project](https://github.com/JingyuanYY/EmoSet) specifies
**non-commercial research use** and prohibits redistribution of the dataset and
altered versions. Those upstream terms take precedence over mirror metadata.
Do not upload training images or treat the trained artifact as commercially
licensed. Training samples and weights are excluded from public code releases. Site inference remains experimental and requires the held-out release gate.

Jingyuan Yang et al., *EmoSet: A Large-scale Visual Emotion Dataset with Rich
Attributes*, ICCV 2023. [Paper](https://arxiv.org/abs/2307.07961).
Public dataset mirror: [Woleek/EmoSet-118K](https://huggingface.co/datasets/Woleek/EmoSet-118K).

## Refined pilot

See [MODEL_CARD.md](MODEL_CARD.md) for both measured runs. The 98,177-parameter
refinement passed the exploratory gate on 800 fresh test images: AUROC .834,
precision .66, recall .262. Reproduce the refinement after preparing the first run:

```sh
quality/.venv/bin/python -m excitement.refine_data
quality/.venv/bin/python -m excitement.train --data excitement/data/emoset-v2 --run excitement/runs/pilot-v2 --epochs 30 --initialize excitement/runs/pilot-v1/best.pt --min-precision .7
quality/.venv/bin/python -m excitement.export --run excitement/runs/pilot-v2
quality/.venv/bin/python -m excitement.score --model excitement/runs/pilot-v2
```
