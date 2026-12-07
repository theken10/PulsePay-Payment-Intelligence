# PulsePay synthetic retry model card

## Intended use

Demonstrate an end-to-end applied ML engineering workflow for payment-retry prediction using generated example records. It is suitable for coursework, software-engineering demonstrations and interview discussion.

## Out-of-scope use

- Real payment retry decisions.
- Fraud adjudication, credit decisions or customer eligibility.
- Financial or operational decisions involving real customers.
- Claims about real payment-provider performance.

## Data

The simulator creates synthetic features and labels from a transparent, programmed probability mechanism. It does not use real bank data, card-network data or public customer records.

## Model

Scikit-learn `HistGradientBoostingClassifier` with numeric standardisation and categorical one-hot encoding. The training split is chronological 80/20.

## Evaluation

The training script reports ROC-AUC, average precision, accuracy, balanced accuracy, precision, recall, F1 and Brier score on the synthetic chronological holdout set. Metrics are written to `models/metrics.json` and must be regenerated from the documented command.

## Limitations

Synthetic data can make the task easier or more regular than real-world payment systems. Reported metrics are not estimates of production performance. No external validation, calibration study, fairness audit or real-world concept-drift analysis is performed.

## Human oversight and safety

The prediction and deterministic policy are separated. Certain failure codes are never recommended for retry, repeated attempts require manual review, and no payment action is executed. The API and dashboard are local demo components without authentication; they must not be exposed to the public internet or connected to real customer data.
