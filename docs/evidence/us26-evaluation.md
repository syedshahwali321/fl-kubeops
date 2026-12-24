# US-26 real-data engineering evaluation evidence

## Dataset and label contract

- Dataset: `paultimothymooney/chest-xray-pneumonia`.
- Binary mapping: `0=no_pneumonia/NORMAL`; `1=pneumonia/PNEUMONIA`.
- Train split: 1,341 NORMAL and 3,875 PNEUMONIA (5,216 total).
- Validation split: 8 NORMAL and 8 PNEUMONIA (16 total).
- Test split: 234 NORMAL and 390 PNEUMONIA (624 total).

## Run configuration and aggregate results

EfficientNet-B0 was initialized from scratch and trained on CPU for 2 epochs.

| Epoch | Training loss | Training accuracy |
| --- | ---: | ---: |
| 1 | 0.31701794705507946 | 0.8669478527607362 |
| 2 | 0.17297123014881202 | 0.937691717791411 |

Test loss was `1.1148101039817004`; test accuracy was `0.7307692307692307`.

Confusion matrix (rows: true NORMAL, PNEUMONIA; columns: predicted NORMAL, PNEUMONIA):

```text
[[69, 165],
 [ 3, 387]]
```

## Scope and caveats

This is an **engineering evaluation only**, not clinical validation and not evidence of Sprint 2 closure. Patient-level independence of the supplied train, validation, and test splits has not been established. Source provenance and terms must retain attribution: the Kaggle description states CC BY 4.0, while the structured license field says `Other(specified)`; this discrepancy is unresolved here. Downloaded data and the model checkpoint remain outside this repository. No filenames, identifiers, images, or credentials are included, and these results make no clinical claims.
