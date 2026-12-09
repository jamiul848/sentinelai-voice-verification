# Table 3: Confusion Matrix for Unseen Speaker Verification (test-clean, θ* = 0.405898)

| Actual Ground Truth           | Predicted Genuine (Accept)   | Predicted Impostor (Reject)   |   Total Ground Truth Trials | Class Sensitivity / Specificity   | Class Error Rate          |
|:------------------------------|:-----------------------------|:------------------------------|----------------------------:|:----------------------------------|:--------------------------|
| Genuine (Target Speaker)      | 2,241 (TP)                   | 23 (FN)                       |                        2264 | 98.98% (Recall / TAR)             | 1.02% (Miss Rate / FRR)   |
| Impostor (Non-Target Speaker) | 1 (FP)                       | 359 (TN)                      |                         360 | 99.72% (Specificity / TNR)        | 0.28% (False Alarm / FAR) |
| Combined Total / Overall      | 2,242                        | 382                           |                        2624 | 99.09% (Overall Accuracy)         | 0.91% (Total Error Rate)  |
