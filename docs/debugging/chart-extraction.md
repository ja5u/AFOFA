# When a percentage chart added up to 244%

[Debugging index](README.md) · [Extractor](../../data_scraping_pipeline_v2/capterra_pipeline/scraping/product_Details_fetch.js) · [Regression fixtures](../../data_scraping_pipeline_v2/tests/functional/js/test_who_uses.js)

## Symptom

The company-size graph reported 72%, 86% and 86% for three mutually exclusive groups. The regression fixture records the intended values as 72%, 14% and 14%.

| Company size | Expected fill | Empty section | Historical output |
| --- | ---: | ---: | ---: |
| Small business | 72% | 28% | 72% |
| Midsize businesses | 14% | 86% | 86% |
| Enterprise | 14% | 86% | 86% |

## Isolating the error

The total alone detects a problem. The stronger clue is that both incorrect values are exactly `100 − 14`. That points to the unfilled section of each bar. Rounding would not explain a 72-point difference.

The fixture models a full-height container with a grey remainder above a colored fill. A rule based on the tallest child would produce the observed numbers. The historical implementation is unavailable, so this is a reconstruction of the failure pattern.

## Current behavior

The geometry reader groups rectangles into columns, excludes near-full-height containers and checks which remaining rectangles meet the bottom edge within two pixels. It measures the bottom-aligned fill. A separate validation warns when the distribution fails the total check.

This distinction matters. Scaling the incorrect values to sum to 100 would hide the symptom while still assigning incorrect percentages.

## Verify with a saved fixture

After installing the [JavaScript test dependencies](../testing/run.md#collection-pipeline), run from the repository root.

```sh
npm --prefix data_scraping_pipeline_v2/tests/functional/js test
```

Inspect the `REGRESSION: grey top remainder + coloured bottom fill` case. It requires the exact labels and percentages and an empty warning list. A separate case deliberately passes 72/86/86 and expects a warning. Other cases exercise a missing outer container, a track with a single fill, and a zero-height value.

The suite uses controlled DOM measurements. It cannot certify every layout on a changing third-party website.
