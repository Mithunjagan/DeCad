### Recognition (canonical; scope of the 24 Oct numbers)

| Sample | Scored pins exact | Recognizer pin connections | Catalog pin estimate | Parts found / real | Extra parts | Exact values / found | Exact values / real | Fully exact graph | 24 Oct pins | 24 Oct parts | 24 Oct values |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 48/56 | 287 | 286–414 + 3 parts unknown | 24/28 | 0 | 24/24 | 24/28 | no | 54/56 | 24/28 | 24/24 |
| S2 | n/a (no checkpoints) | 145 | 0 | 0/0 | 14 | 0/0 | 0/0 | n/a (no ground-truth parts) | 0/0 | 0/0 | 0/0 |
| S3 | 59/69 | 520 | 206 + 16 parts unknown | 30/34 | 1 | 29/30 | 29/34 | not determinable (partial ground truth) | 63/69 | 30/34 | 29/30 |
| S4 | 57/72 | 293 | 214 + 10 parts unknown | 25/30 | 0 | 23/25 | 23/30 | no | 69/72 | 25/30 | 23/25 |
| S5 | 40/48 | 264 | 284 + 6 parts unknown | 22/25 | 0 | 21/22 | 21/25 | not determinable (partial ground truth) | 42/48 | 22/25 | 21/22 |
| S4-scan300 | 42/72 | 282 | 214 + 10 parts unknown | 25/30 | 4 | 23/25 | 23/30 | no | 44/72 | 25/30 | 23/25 |
| S4-scan200 | 0/72 | 72 | 214 + 10 parts unknown | 18/30 | 2 | 17/18 | 17/30 | no | 0/72 | 18/30 | 17/18 |
| S4-blur300 | 0/72 | 49 | 214 + 10 parts unknown | 12/30 | 3 | 12/12 | 12/30 | no | 0/72 | 12/30 | 12/12 |

**Four clear sheets (S1, S3, S4, S5):** scored pins 204/245 (83.3%); parts 101/117 (86.3%); extra parts 1; exact values 97/101 (96.0%) of found, 97/117 (82.9%) of real; 24 Oct: pins 228/245, parts 101/117, values 97/101.

### Recognition + cached CAD library check

| Sample | Scored pins exact | Recognizer pin connections | Catalog pin estimate | Parts found / real | Extra parts | Exact values / found | Exact values / real | Fully exact graph | 24 Oct pins | 24 Oct parts | 24 Oct values |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 48/56 | 284 | 286–414 + 3 parts unknown | 24/28 | 0 | 24/24 | 24/28 | no | 54/56 | 24/28 | 24/24 |
| S2 | n/a (no checkpoints) | 128 | 0 | 0/0 | 14 | 0/0 | 0/0 | n/a (no ground-truth parts) | 0/0 | 0/0 | 0/0 |
| S3 | 55/69 | 511 | 206 + 16 parts unknown | 30/34 | 1 | 28/30 | 28/34 | not determinable (partial ground truth) | 63/69 | 30/34 | 28/30 |
| S4 | 57/72 | 293 | 214 + 10 parts unknown | 25/30 | 0 | 25/25 | 25/30 | no | 69/72 | 25/30 | 25/25 |
| S5 | 40/48 | 264 | 284 + 6 parts unknown | 22/25 | 0 | 21/22 | 21/25 | not determinable (partial ground truth) | 42/48 | 22/25 | 21/22 |
| S4-scan300 | 42/72 | 276 | 214 + 10 parts unknown | 25/30 | 4 | 25/25 | 25/30 | no | 44/72 | 25/30 | 25/25 |
| S4-scan200 | 0/72 | 67 | 214 + 10 parts unknown | 18/30 | 2 | 18/18 | 18/30 | no | 0/72 | 18/30 | 18/18 |
| S4-blur300 | 0/72 | 46 | 214 + 10 parts unknown | 12/30 | 3 | 12/12 | 12/30 | no | 0/72 | 12/30 | 12/12 |

**Four clear sheets (S1, S3, S4, S5):** scored pins 200/245 (81.6%); parts 101/117 (86.3%); extra parts 1; exact values 98/101 (97.0%) of found, 98/117 (83.8%) of real; 24 Oct: pins 228/245, parts 101/117, values 98/101.

### Native .DSN end-to-end (exported, reopened in Capture, scored)

| Sample | Scored pins exact | Recognizer pin connections | Catalog pin estimate | Parts found / real | Extra parts | Exact values / found | Exact values / real | Fully exact graph | 24 Oct pins | 24 Oct parts | 24 Oct values |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 48/56 | 287 | 286–414 + 3 parts unknown | 24/28 | 0 | 24/24 | 24/28 | no | — | — | — |
| S2 | n/a (no checkpoints) | 145 | 0 | 0/0 | 14 | 0/0 | 0/0 | n/a (no ground-truth parts) | — | — | — |
| S3 | 59/69 | 520 | 206 + 16 parts unknown | 30/34 | 1 | 29/30 | 29/34 | not determinable (partial ground truth) | — | — | — |
| S4 | 57/72 | 293 | 214 + 10 parts unknown | 25/30 | 0 | 23/25 | 23/30 | no | — | — | — |
| S5 | 40/48 | 264 | 284 + 6 parts unknown | 22/25 | 0 | 21/22 | 21/25 | not determinable (partial ground truth) | — | — | — |
| S4-scan300 | 42/72 | 282 | 214 + 10 parts unknown | 25/30 | 4 | 23/25 | 23/30 | no | — | — | — |
| S4-scan200 | 0/72 | 72 | 214 + 10 parts unknown | 18/30 | 2 | 17/18 | 17/30 | no | — | — | — |
| S4-blur300 | 0/72 | 49 | 214 + 10 parts unknown | 12/30 | 3 | 12/12 | 12/30 | no | — | — | — |

**Four clear sheets (S1, S3, S4, S5):** scored pins 204/245 (83.3%); parts 101/117 (86.3%); extra parts 1; exact values 97/101 (96.0%) of found, 97/117 (82.9%) of real; no 24 Oct run in this scope.
