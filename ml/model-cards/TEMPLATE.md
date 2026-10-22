# Model card: name

- Session: E?
- Date: YYYY-MM-DD
- Status: draft | final

## Task

One or two sentences. What does the model predict, and where does the product use it?

## Data

- Source and license:
- Data version: sha256 and Last-Modified from `ml/data/<set>/manifest.json`
- Split: rule and version (for example puzzle split v1), with row counts per split
- Filters: what was removed and why

## Baseline

The simple method the model must beat. Same data, same split, same metric.

## Metric

The metric and why it fits the task.

## Results on the test split

| Method | Metric | Value |
|---|---|---|
| Baseline | | |
| Model | | |

## Reproduce

```
uv run --package premove-ml python -m premove_ml.<module>
```

- Git commit:
- MLflow run id:

## Limits

Where the model fails or was not tested. What a user of the number must know.
