# Part 3

## Results

| Config | I-refs | I-hits | I-hit-rate | D-refs | D-hits | D-hit-rate | Total-hit-rate | Perf(cycles) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DM 2×4 | 24 | 14 | 0.58 | 6 | 0 | 0.00 | 0.47 | 94 |
| DM 4×4 | 24 | 22 | 0.92 | 6 | 4 | 0.67 | 0.87 | 46 |
| DM 2×8 | 24 | 20 | 0.83 | 6 | 2 | 0.33 | 0.73 | 62 |

## Split SP Results (capacity-matched to DM)

| Config (I×lines, D×lines) | I-refs | I-hits | I-hit-rate | D-refs | D-hits | D-hit-rate | Total-hit-rate | Perf(cycles) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| I:2×2, D:2×2 | 24 | 12 | 0.50 | 6 | 2 | 0.33 | 0.47 | 94 |
| I:4×2, D:4×2 | 24 | 22 | 0.92 | 6 | 4 | 0.67 | 0.87 | 46 |
| I:2×4, D:2×4 | 24 | 20 | 0.83 | 6 | 2 | 0.33 | 0.73 | 62 |

## Analysis and Conclusions
- Small capacity (2×4): Unified DM has higher I-hit but D-hit=0 due to conflicts; SP splits I/D so D-hit improves while I-hit drops. Overall Total-hit-rate and Perf are similar (0.47 / 94).
- Larger block (4×4): Spatial locality dominates; both DM and SP reach the best numbers (Total≈0.87, Perf≈46).
- More lines (2×8): Fewer conflicts but less spatial locality than 4×4; results sit between 2×4 and 4×4.
- Takeaways: For this benchmark (sequential I and D), “bigger block” helps more than “more lines”. 4×4 is optimal. SP reduces I/D pollution and helps D at small capacity; with enough capacity or larger blocks, SP ≈ DM.

## Reproduction Commands
- DM 2×4: `python execute.py --cache=dm --words=2 --lines=4 --quiet=0 --cache-report=1 --cache-dump=1`
- DM 4×4: `python execute.py --cache=dm --words=4 --lines=4 --quiet=0 --cache-report=1 --cache-dump=1`
- DM 2×8: `python execute.py --cache=dm --words=2 --lines=8 --quiet=0 --cache-report=1 --cache-dump=1`
- SP 2×4-equivalent: `python execute.py --cache=split --i-words=2 --i-lines=2 --d-words=2 --d-lines=2 --quiet=0 --cache-report=1 --cache-dump=1`
- SP 4×4-equivalent: `python execute.py --cache=split --i-words=4 --i-lines=2 --d-words=4 --d-lines=2 --quiet=0 --cache-report=1 --cache-dump=1`
- SP 2×8-equivalent: `python execute.py --cache=split --i-words=2 --i-lines=4 --d-words=2 --d-lines=4 --quiet=0 --cache-report=1 --cache-dump=1`
