---
layout: post
title: "Nostradabricks: Forecasting Month-End Databricks Costs with Seven Models and an Honest Backtest"
date: 2026-12-08 19:46:00 -0500
lang: en
tags: [machine-learning, forecasting, time-series, mlops, data-science, hackathon, finops, databricks]
description: "How I built a daily month-end cost forecast per team on Databricks system tables: seven models, a leak-free backtest, traffic lights and honest limits."
translation_url: /blog/2026/12/nostradabricks-prevoir-la-facture-databricks-de-fin-de-mois/
translation_label: "🇫🇷 Lire cet article en français"
---

> **In brief**
> - Every morning, a Databricks pipeline estimates where each team will land at month end, compares that number to its target and turns on a green, yellow, red or white light.
> - Seven models compete in a leak-free backtest. The honest result: the gain over a simple run-rate rule is one point of WAPE, and it comes from picking a champion per team, not from a miracle model.
> - My strength was turning it into a product: blocking quality checks, tests, an Asset Bundle, a versioned dashboard. My weakness: the machine learning itself, which I had to learn in depth along the way.
{: .in-brief }

There is a question I have heard every month since I started running Databricks platforms: "Are we going to go over?" And every month, the answer arrives at the same moment, which is too late. The budget alert fires when the money is already spent.

This week I presented **Nostradabricks** at an internal hackathon. The name is a wink; the promise is serious: *predict today, avoid surprises tomorrow*. This post covers what we built, how, the real backtest numbers and, above all, what I learned along the way, including the places where I was wrong.

One thing up front, because it colors everything else: I come from infrastructure. Twenty-five years of Linux, automation, Terraform, Ansible and Azure. Data science is recent for me, through my certificate at TÉLUQ and Kaggle competitions. This project sits right on the border between the two worlds.

## The problem: an alert that comes too late

A Databricks platform shared by about ten teams means one shared bill and scattered accountability. Native tools show very well what has been spent. What a manager wants to know is something else:

1. Where will my team **land** at the end of the month?
2. Is that above my **target**?
3. If so, **when** will I cross it?

Those three questions fit in three amounts and one light:

- the **actual to date** since the start of the month;
- the **landing**, which is actual spend plus the forecast for the remaining days;
- the **target**, which is the team's official budget if there is one, otherwise the median of the last three complete months.

The light is simply landing ÷ target: green under 90 percent, yellow between 90 and 100, red above. Plus a fourth state I absolutely wanted: **white**, when data is insufficient or doubtful. Better a white light than a false red.

## The architecture: a pipeline like any other

This is where I am at home. An ML pipeline is, at heart, a CI/CD pipeline whose artifacts are tables, scores and forecasts instead of binaries.

```mermaid
flowchart LR
  A["System tables<br/>billing.usage × list_prices"] --> B["Silver<br/>daily cost per team<br/>(tag attribution)"]
  B --> C{"Quality check<br/>OK / WARNING / BLOCKED"}
  C -- BLOCKED --> W["White light"]
  C -- OK --> D["7 models<br/>backtest + champion<br/>per team"]
  D --> E["Gold<br/>forecasts, published history,<br/>scores"]
  E --> F["Dashboard<br/>manager view<br/>technical view"]
```

**The data.** Everything starts from Databricks system tables: `system.billing.usage` for billed consumption, multiplied by list price. Each cost is attributed to a team through its tags. Anything without a tag stays visible as `NON_ATTRIBUE` (unattributed) instead of being spread around at random. Tag governance, which I have preached for years, became a hard technical dependency here: without it, no per-team forecast is possible.

**Quality before computation.** Before a single model runs, a check returns a three-level verdict. `WARNING` changes nothing in the computation, it informs. `BLOCKED` forces the white light. A team with costs that have no published price goes white until the price arrives. Since the pipeline recomputes everything every day, it heals itself when the missing data eventually lands. A detail that matters: about 9 percent of billing rows arrive a day late, so the run on day D works on data up to D-2.

**Industrialization.** A Databricks Asset Bundle, an Azure DevOps pipeline, a versioned Python wheel, a job scheduled at 3 a.m. in four tasks, and a dashboard whose definition lives in the Git repository like any other resource. The test suite has 191 tests on the pinned stack. If I had to sum up my contribution in one sentence, it would be this one: *a product, not a notebook*.

## The seven models

This is where I learned the most, and where I was most wrong at the start.

| Model | The intuition | Why it is there |
|:---|:---|:---|
| `BASELINE` | Run rate: the month's average daily spend so far, extended to month end | The reference point everyone already computes in Excel |
| `SEASONAL_NAIVE` | For each upcoming day, the average of the last four same weekdays | Captures the weekday and weekend cycle without learning anything |
| `ETS` | Exponential smoothing: the recent past counts more than the distant past | A robust classic for short series |
| `THETA` | A damped trend on a series deseasonalized over 7 days | A star pupil of the M4 competition |
| `PROPHET` | Trend plus seasonalities plus holidays, added together | The only one that knows Québec's statutory holidays |
| `LIGHTGBM` | Gradient-boosted trees on features derived from the series (lags, weekday, holiday) | The family that won the M5 competition |
| `ENSEMBLE` | The median of the others | Combining often reduces error |

My engineer's intuition, going in, was that LightGBM would win. It is the "ML" model of the bunch, the one you see everywhere on Kaggle. I was wrong, and the backtest told me so without any tact. More on that below.

I had already written about [what I learned about Prophet](/blog/2026/09/what-i-learned-about-facebook-prophet/). This project taught me the next lesson: knowing a model tells you nothing about how it performs on *your* data.

## The heart of the project: the backtest

Having seven models is useless if you do not know which one to believe. The answer is a **backtest**: replay the past as if you were there, with only the data available at the time, and compare the forecast to what actually happened.

Concretely, for each of the last four complete months, we stand on days 5, 10, 15, 20 and 25, cut the series at that date, have every model forecast, then compare the predicted landing to the month's actual total. Four months × five days × ten teams × seven models: **1,400 cases**.

The classic trap is **leakage**: a model that, through a badly built feature, sees a piece of the future. The score becomes beautiful and means nothing. Two protections:

- a unit test, `test_backtest_never_sees_the_future`, that locks the cut before any model runs;
- a probe I found elegant: multiply by 1,000 every data point after the cutoff. If a single forecast moves, there is a leak. Out of 140 replayed forecasts, none moved. Only the actuals changed.

That is exactly the logic of a regression test in infrastructure: you do not trust, you verify.

### WAPE: an error weighed in dollars

To score the models I use **WAPE** (*Weighted Absolute Percentage Error*). Add up every error in dollars, then divide once by the total actual.

A small example. Two teams: A spends $100,000 and the forecast misses by $5,000; B spends $1,000 and the forecast misses by $500.

- MAPE, the average of percentages: (5% + 50%) ÷ 2 = **27.5%**. The small team dominates the verdict.
- WAPE: (5,000 + 500) ÷ 101,000 = **5.4%**. The error weighs what it costs.

For a FinOps tool, that is the right question: by how many dollars are we being misled?

### One champion per team, without overreacting

Every team has its own consumption profile, so every team gets the model with the best WAPE on its own backtest. With a safeguard: the incumbent champion is only dethroned if another model beats it by at least **2 points**. Over four months of backtest, a smaller gap is noise, and switching models every month would make the forecast unstable without making it better. It is hysteresis, exactly like a thermostat or an autoscaling rule.

Other safeguards: 60 days of history minimum before forecasting, and if a model fails, the run-rate rule takes over.

## The real results, no makeup

Here is what the backtest gives on our real data, July to October 2026: 1,400 cases, all eligible, no failures.

[![WAPE by day of the month: the selected champions score 10.3% on the 5th, 8.8% on the 10th, 6.3% on the 15th, 4.2% on the 20th and 1.9% on the 25th, against 12.1%, 9.3%, 7.9%, 5.0% and 2.1% for the run-rate baseline. Overall: 6.3% against 7.3%.](/assets/img/nostradabricks/wape-by-day-en.svg)](/assets/img/nostradabricks/wape-by-day-en.svg)

*WAPE across all teams, weighted in dollars. Click to enlarge.*

What I take away, and said as is in the presentation:

**The overall gain is modest.** 6.3% against 7.3%: one point. Part of the explanation is our largest team, close to 40 percent of the costs, whose consumption is regular enough that the run rate stays the best model. On other teams the gap is clear: one goes from 22% to 14%, another from 6% to 3%.

**No single model beats the run rate.** Applied to every team, the models score: `BASELINE` 7.3%, `ENSEMBLE` 7.5%, `THETA` 8.1%, `ETS` 8.2%, `LIGHTGBM` 8.4%, `SEASONAL_NAIVE` 8.8%, `PROPHET` 10.9%. The whole gain comes from **choosing per team**. That is the strongest argument for the architecture, and it was not the one I expected.

**LightGBM wins nowhere.** The champions are ETS for six teams, the seasonal average for two, the run rate for two. With one series per team and eight months of history, a machine learning model simply does not have enough examples. The literature has said so since the M4 competition. I had to see it in my own numbers.

**The error melts as the month goes by.** 10% on the 5th, under 2% on the 25th. That is expected: the further into the month, the more the landing is made of actual spend. So the dashboard shows the historical error *by day of the month* next to every light. A red at 101% on the 3rd does not weigh like a red at 115% on the 20th.

### A case that convinced me

In November, one of our teams was red from the data of the 1st, and on every one of the month's 22 runs. The pipeline predicted it would cross its target around the 28th. The month played out as forecast. The information was there four weeks before the bill confirmed it. That is exactly the value I was after: not a smarter model, but a warning early enough to act.

Another instructive case: in September, one team received a workload transferred from another. With a target computed as a **mean**, its light would have turned red by mistake. With the **median** of the last three months, it stayed yellow at 94%. A single unusual month does not move a median. When the target drifts more than 40 percent away from the last complete month, the dashboard says "reference to review" instead of staying silent.

## What the pilot does not do yet

I would rather state the limits myself than have them thrown at me.

- **It is not the real bill.** List prices, Databricks consumption only, no discounts and no underlying Azure infrastructure.
- **The models are univariate.** They observe a change; they do not anticipate it. In November, two days of unusual spending, roughly double the norm, multiplied one team's announced overrun by five in a week. No model could have seen it coming without being told a project was starting.
- **The score is partly optimistic.** Champions are picked on the same months used to score them. A chronological check exists (pick on the previous months, score on the next one), but four months are not statistical proof.
- **The range is indicative.** It adds up daily 80 percent bounds, which does not give an 80 percent interval on the monthly total, because errors from one day to the next are correlated. I missed that at first; I never say "80 percent" out loud anymore.
- **A slight downward bias.** Champions underestimate by 2.4 percent on average. For a tool that announces overruns, that is the wrong direction: a yellow near the threshold may actually be red.
- **Less than a year of history.** No holiday season ever observed. December will be a real test.

## My strengths, my weaknesses

This project gave me a fairly sharp picture of where I stand today.

**What I did well.** Everything that belongs to platform engineering: blocking quality checks, tag attribution, publication safeguards, tests, bundle deployment, the versioned dashboard, a daily run with no human in the loop. The reflex of only publishing a number you can defend comes straight from twenty-five years of production. I believe that is what separates a credible pilot from a notebook demo.

**What cost me.** The machine learning itself. I had to build myself a real curriculum to master what we had put in place: understanding each model and its assumptions, why WAPE rather than MAPE, what leakage really is. I used an AI assistant as a tutor and as a critical auditor, in three levels (understand the system, follow the data through the code, defend the choices), with check questions at every step. It surfaced uncomfortable things: my documentation contradicted the code in three places, my range did not mean what I claimed, and my favorite model lost everywhere.

**What I would do differently.** Measure before widening. I put seven models in competition before having a clean "champion versus run rate" table on months the selection had never seen. For a one-point gain, "is it worth seven models?" is a fair question, and I did not have the numbers as early as I should have.

## What comes next

In order: **measure, widen, enrich.**

1. Measure the actual coverage of the range and the error of the forecasts actually published, one closed month at a time.
2. Add an eighth candidate to the same backtest: a time series foundation model (Chronos, TimesFM) or Databricks' `ai_forecast` function.
3. Train a **global** LightGBM on all teams at once, like the winning M5 methods. With ten series the gain is not guaranteed, which is exactly why we have a backtest.
4. Correct the downward bias.
5. Let teams declare upcoming changes (a project, a migration, a cluster shutdown) to get past the limits of univariate models.
6. Get closer to the real bill, discounts included.

## What I take away

The method is nothing exotic. Cloud providers alert on *forecast* spend, Databricks demonstrates Prophet on its system tables, the Many Model Forecasting framework also picks one model per series, and the literature has repeated since M4 that simple statistical methods and their combinations hold their own against ML on short series. What Nostradabricks adds is industrialized honesty: an error measured per team and per day of the month, a baseline in the same test, and a pipeline that would rather stay quiet than show a doubtful number.

The biggest lesson for me is not technical. Without a backtest, I would never have known that for our largest team, the run rate is enough. Knowing when a sophisticated model is *not* needed is data science too.

How do you forecast your cloud costs? The comments are open.

## Sources

1. Databricks. *Billing forecast from system tables* (demo). [notebooks.databricks.com](https://notebooks.databricks.com/demos/uc-04-system-tables/01-billing-tables/02-forecast-billing-tables.html)
2. Databricks. *A Framework for Multi-Model Forecasting on Databricks*. [databricks.com](https://www.databricks.com/blog/framework-multi-model-forecasting-databricks)
3. Databricks. *ai_forecast function*. [docs.databricks.com](https://docs.databricks.com/en/sql/language-manual/functions/ai_forecast)
4. FinOps Foundation. *Forecasting capability*. [finops.org](https://www.finops.org/framework/capabilities/forecasting/)
5. Makridakis, S. et al. *The M4 Competition: results, findings, conclusion and way forward*. International Journal of Forecasting, 2018. [pure.unic.ac.cy](https://pure.unic.ac.cy/en/publications/the-m4-competition-results-findings-conclusion-and-way-forward/)
6. Hewamalage, H., Ackermann, K. and Bergmeir, C. *Forecast evaluation for data scientists: common pitfalls and best practices*. 2022. [arxiv.org](https://arxiv.org/abs/2203.10716)
7. Hyndman, R. J. and Athanasopoulos, G. *Forecasting: Principles and Practice*, section "Prediction intervals for aggregates". [otexts.com](https://otexts.com/fpp2/aggregates.html)
8. AWS. *Evaluating predictor accuracy* (WAPE). [docs.aws.amazon.com](https://docs.aws.amazon.com/forecast/latest/dg/metrics.html)
