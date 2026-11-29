# Evaluation report (synthetic data only)

Generated 2026-11-29 by `scripts/evaluate.py`. Local components only; **Gemini output quality was not evaluated**.
These figures measure the prototype against its own synthetic data and **do not indicate production accuracy**.

## Workflow and extraction

| Measure | Result |
|---|---|
| Workflow final status matches expected | 104/104 |
| Labelled-field extraction (synthetic text templates) | 1252/1252 |

## Retrieval

`dev` questions were used to calibrate the relevance gate. `held-out` questions were written before the gate was changed. `everyday` questions use casual wording and were written before the phase 3 search changes. Neither is used for tuning, but all three sets were written by the same author as the system, so treat them as indicative.

The synonym list was written after the `everyday` questions and shares words with them. Re-measured on 2026-11-29 with synonyms switched off, hybrid search with the broad check still found 12/12 in the top 5 (7/12 first); the strict check fell to 1/12. The broad check is expected to let unanswerable insurance questions through: the model reads the passages and has to say they do not answer.

### Strict check (offline answers, which quote passages directly)

| Measure | lexical, dev | lexical, held-out | lexical, everyday | hybrid, dev | hybrid, held-out | hybrid, everyday |
|---|---|---|---|---|---|---|
| Expected passage in top 5 | 12/12 | 8/8 | 5/12 | 12/12 | 8/8 | 6/12 |
| Expected passage ranked first | 11/12 | 6/8 | 3/12 | 10/12 | 7/8 | 3/12 |
| Off-topic questions refused | 5/5 | - | 2/2 | 5/5 | - | 2/2 |
| Unanswerable insurance questions refused | 5/5 | 5/6 | 4/4 | 5/5 | 5/6 | 4/4 |

### Broad check (with Gemini, which reads the passages and can say they do not answer)

| Measure | lexical, dev | lexical, held-out | lexical, everyday | hybrid, dev | hybrid, held-out | hybrid, everyday |
|---|---|---|---|---|---|---|
| Expected passage in top 5 | 12/12 | 8/8 | 8/12 | 12/12 | 8/8 | 12/12 |
| Expected passage ranked first | 11/12 | 6/8 | 6/12 | 10/12 | 6/8 | 8/12 |
| Off-topic questions refused | 5/5 | - | 2/2 | 5/5 | - | 2/2 |
| Unanswerable insurance questions refused | 5/5 | 5/6 | 4/4 | 0/5 | 1/6 | 0/4 |


The sets are small, so one question moves a figure by 10 to 20 points.

## Failures in this run

- lexical/held-out/strict not refused: What is the surrender value of a whole life policy after ten years?
- lexical/everyday/strict retrieval miss: Someone broke into my flat and took my laptop. What paperwork do I send in?
- lexical/everyday/strict retrieval miss: My motorbike got hit and somebody was hurt. Do the police need to be involved?
- lexical/everyday/strict retrieval miss: Who gets the money when a life policyholder passes away?
- lexical/everyday/strict retrieval miss: The tenant wrecked the kitchen. What do I need to claim as the owner?
- lexical/everyday/strict retrieval miss: How old can a roof be for the quick approval route?
- lexical/everyday/strict retrieval miss: My windscreen cracked. Which papers are usual?
- lexical/everyday/strict retrieval miss: What happens to lost rent if the house cannot be lived in after a fire?
- lexical/held-out/broad not refused: What is the surrender value of a whole life policy after ten years?
- lexical/everyday/broad retrieval miss: Someone broke into my flat and took my laptop. What paperwork do I send in?
- lexical/everyday/broad retrieval miss: My motorbike got hit and somebody was hurt. Do the police need to be involved?
- lexical/everyday/broad retrieval miss: My windscreen cracked. Which papers are usual?
- lexical/everyday/broad retrieval miss: What happens to lost rent if the house cannot be lived in after a fire?
- hybrid/held-out/strict not refused: What is the surrender value of a whole life policy after ten years?
- hybrid/everyday/strict retrieval miss: Someone broke into my flat and took my laptop. What paperwork do I send in?
- hybrid/everyday/strict retrieval miss: My motorbike got hit and somebody was hurt. Do the police need to be involved?
- hybrid/everyday/strict retrieval miss: Who gets the money when a life policyholder passes away?
- hybrid/everyday/strict retrieval miss: The tenant wrecked the kitchen. What do I need to claim as the owner?
- hybrid/everyday/strict retrieval miss: How old can a roof be for the quick approval route?
- hybrid/everyday/strict retrieval miss: My windscreen cracked. Which papers are usual?
- hybrid/dev/broad not refused: What is the monthly premium price for flood cover in Alaska?
- hybrid/dev/broad not refused: Does the policy cover damage from a volcanic eruption on a boat?
- hybrid/dev/broad not refused: What commission does an agent earn on a life policy?
- hybrid/dev/broad not refused: What is the reinsurance treaty retention for hurricane losses?
- hybrid/dev/broad not refused: Can I pay my premium with cryptocurrency?
- hybrid/held-out/broad not refused: What discount do military veterans receive on auto premiums?
- hybrid/held-out/broad not refused: Is earthquake damage to a swimming pool covered in Japan?
- hybrid/held-out/broad not refused: What is the surrender value of a whole life policy after ten years?
- hybrid/held-out/broad not refused: How long does it take to receive a premium refund by cheque?
- hybrid/held-out/broad not refused: Does renters insurance include pet veterinary bills?
- hybrid/everyday/broad not refused: What is the premium for insuring a drone for aerial photography?
- hybrid/everyday/broad not refused: Does travel insurance cover a cancelled cruise to Norway?
- hybrid/everyday/broad not refused: What commission does an agent earn on a life policy?
- hybrid/everyday/broad not refused: Can I insure my cryptocurrency wallet against hacking?
