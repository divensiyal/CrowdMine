# Image subject check: tuning and test results

362 Wikimedia Commons photos of 45 subjects, split in half by file contents. Each subject plays the requested subject in turn. Settings were chosen on the tune half (best balance of other photos caught minus the subject's own photos flagged); the numbers below are on the test half only.

| Model | Prompts | Variant | Subject's own photos flagged | Other photos caught | Setting |
|---|---|---|---|---|---|
| B/32 | one prompt | settings before tuning | 10.9% | 99.2% | min 0.05, dominant 0.3, ratio 4.0 |
| B/32 | one prompt | text only | 4.6% | 97.9% | min 0.03, dominant 1.01, ratio 2.0 |
| B/32 | one prompt | + trust photos like the collected ones | 3.4% | 92.2% | min 0.03, dominant 1.01, ratio 2.0 |
| B/32 | one prompt | + also flag photos unlike the collected ones | 21.8% | 93.1% | min 0.03, dominant 1.01, ratio 2.0 |
| B/32 | 8 prompts | text only | 3.4% | 96.9% | min 0.02, dominant 1.01, ratio 2.0 |
| B/32 | 8 prompts | + trust photos like the collected ones | 2.9% | 91.4% | min 0.02, dominant 1.01, ratio 2.0 |
| B/32 | 8 prompts | + also flag photos unlike the collected ones | 21.8% | 92.7% | min 0.02, dominant 1.01, ratio 2.0 |
| B/16 | one prompt | text only | 4.0% | 98.6% | min 0.02, dominant 0.3, ratio 4.0 |
| B/16 | one prompt | + trust photos like the collected ones | 3.4% | 92.8% | min 0.02, dominant 0.3, ratio 4.0 |
| B/16 | one prompt | + also flag photos unlike the collected ones | 20.1% | 93.5% | min 0.02, dominant 0.3, ratio 4.0 |
| B/16 | 8 prompts | text only | 5.2% | 98.4% | min 0.02, dominant 0.3, ratio 4.0 |
| B/16 | 8 prompts | + trust photos like the collected ones | 4.6% | 92.7% | min 0.02, dominant 0.3, ratio 4.0 |
| B/16 | 8 prompts | + also flag photos unlike the collected ones | 20.7% | 93.5% | min 0.02, dominant 0.3, ratio 4.0 |
| L/14 | one prompt | text only | 2.9% | 99.1% | min 0.02, dominant 0.5, ratio 4.0 |
| L/14 | one prompt | + trust photos like the collected ones | 2.9% | 93.1% | min 0.02, dominant 0.5, ratio 4.0 |
| L/14 | one prompt | + also flag photos unlike the collected ones | 20.7% | 93.4% | min 0.02, dominant 0.5, ratio 4.0 |
| L/14 | 8 prompts | text only | 2.9% | 99.1% | min 0.02, dominant 0.5, ratio 8.0 |
| L/14 | 8 prompts | + trust photos like the collected ones | 2.9% | 93.0% | min 0.02, dominant 0.5, ratio 8.0 |
| L/14 | 8 prompts | + also flag photos unlike the collected ones | 20.7% | 93.4% | min 0.02, dominant 0.5, ratio 8.0 |
