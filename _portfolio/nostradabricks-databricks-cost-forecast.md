---
layout: portfolio
title: "Nostradabricks: Forecasting Month-End Databricks Costs, Team by Team"
date: 2026-12-08 20:00:00 -0500
lang: en
tags: [machine-learning, forecasting, time-series, mlops, finops, databricks, hackathon]
description: >-
  A pilot presented at an internal hackathon: a daily month-end Databricks cost forecast
  for about ten teams, built on system tables. Seven competing models, a leak-free
  1,400-case backtest, traffic lights and stated limits. Honest result: 6.3% WAPE against
  7.3% for the run-rate baseline.
translation_url: /portfolio/nostradabricks-prevision-couts-databricks/
translation_label: "🇫🇷 Lire cet article en français"
---

On a shared Databricks platform, the budget alert fires once the money is already spent. **Nostradabricks** answers three questions earlier, the ones a manager asks every month: where will my team end the month, is that above my target, and if so, when will I cross it?

This page summarizes the project. The full story, with the protocol, the metrics, the audit and the sources, is in the post [Nostradabricks: A Project to Forecast Month-End Databricks Costs with Seven Models and an Honest Backtest](/blog/2026/12/nostradabricks-forecasting-databricks-month-end-costs/).

## What I built

- A daily forecast per team from the `billing` and `usage` system tables: **landing = actual to date + forecast for the remaining days**, compared with a target (the official budget, otherwise the median of the last three full months);
- A light per team: green, yellow, red, and **white** when the data is insufficient or suspect. A white light beats a false red;
- **Seven competing models**, from a simple run-rate rule to LightGBM, with ETS, Theta, Prophet, a seasonal naive and an ensemble in between, and a champion chosen per team;
- Full industrialization: a Databricks Asset Bundle, a CI/CD pipeline, a versioned Python wheel, a four-task daily job, blocking data quality checks, 191 tests and a dashboard whose definition lives in Git.

## Rigor before the model

I come from infrastructure and I am still learning ML. So I treated the forecast as an experiment: the measure is defined before the model, the baseline runs in the same test, and the numbers are reported as they came out.

- **Rolling-origin backtest**: days 5, 10, 15, 20 and 25 of the month, over 4 months, 10 teams and 7 models, for 1,400 cases;
- **Temporal leakage control**: a unit test, then a probe that multiplies future data by 1,000. All 140 forecasts stayed identical;
- **Dollar-weighted WAPE** rather than MAPE, along with the signed bias and a breakdown by day of the month;
- **Champion selection** with a 2-point hysteresis and chronological validation, to limit selection bias.

## The results, as they came out

[![WAPE by day of the month: the selected champions score 10.3% on the 5th, 8.8% on the 10th, 6.3% on the 15th, 4.2% on the 20th and 1.9% on the 25th, against 12.1%, 9.3%, 7.9%, 5.0% and 2.1% for the run-rate baseline. Overall: 6.3% against 7.3%.](/assets/img/nostradabricks/wape-by-day-en.svg)](/assets/img/nostradabricks/wape-by-day-en.svg)

| Approach | Overall WAPE |
| --- | ---: |
| Champion per team | **6.3%** |
| Run-rate rule (baseline) | 7.3% |
| Best single model applied everywhere (ensemble) | 7.5% |
| Prophet applied everywhere | 10.9% |
{: .table-wrap }

The gain is one point of WAPE, and it comes from choosing a model per team, not from a miracle model. Applied uniformly, none of the other six models beats the run-rate rule. The overall bias is -2.4%: the forecast slightly underestimates. A first out-of-backtest check, on the forecasts actually published in October, shows a gap of 1.8% from the final actual on the 26th and 0.7% on the 28th. That is late in the month, so easy: November will be the real test.

## Stated limits

This is a pilot. Four months of history is short; the displayed range is indicative, not a calibrated confidence interval; and the start of the month remains unstable. November 1 fell on a Sunday, and the run-rate rule projected 57% of the target for our largest team, then 94% two days later. The dashboard therefore shows, next to each light, the historical error for that day of the month.

## What I take away

**A simple model measured well beats a sophisticated model evaluated poorly.** The most useful part of the project is not the best model: it is the protocol that lets me say, with numbers, when a model deserves to be believed.
