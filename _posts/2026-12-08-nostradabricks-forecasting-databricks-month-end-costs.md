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
> - The work is treated as an experiment: a hypothesis stated up front, a baseline in the same test, a leak-free rolling-origin backtest, a dollar-weighted metric, model selection validated in chronological order. The honest result: one point of WAPE gained over the run-rate rule, thanks to picking one model per team.
> - It is a pilot, presented as one. What I mostly put into it is care: I am still learning ML, so every published number was checked, including the ones that did not flatter me.
{: .in-brief }

There is a question I have heard every month since I started running Databricks platforms: "Are we going to go over?" And every month, the answer arrives at the same moment, which is too late. The budget alert fires when the money is already spent.

This week I presented **Nostradabricks** at an internal hackathon. The name is a wink; the promise is serious: *predict today, avoid surprises tomorrow*. This post covers what I built, but mostly **how I made sure the numbers mean something**: the protocol, the assumptions, the metrics, the tests, and the places where the method reaches its limits.

One thing up front: I come from infrastructure. Twenty-five years of Linux, automation, Terraform, Ansible and Azure. Data science is something I am learning right now, through a university certificate in progress at TÉLUQ and Kaggle competitions. I say it plainly because it explains how I worked: when you are learning, you take nothing for granted, so you check everything. And I found that scientific rigor looks a lot like operational rigor: you do not take a system at its word, you put it to the test.

## The problem: an alert that comes too late

A Databricks platform shared by about ten teams means one shared bill and scattered accountability. Native tools show very well what has been spent. What a manager wants to know is something else:

1. Where will my team **land** at the end of the month?
2. Is that above my **target**?
3. If so, **when** will I cross it?

Those three questions fit in three amounts and one light:

- the **actual to date** since the start of the month;
- the **landing**, which is actual spend plus the forecast for the remaining days;
- the **target**, which is the team's official budget if there is one, otherwise the median of the last three complete months.

The light is landing ÷ target: green under 90 percent, yellow between 90 and 100, red above. Plus a fourth state I absolutely wanted: **white**, when data is insufficient or doubtful. Better a white light than a false red.

[![Illustrative chart: a fictional team's actual cumulative spend rises until the 8th, then the forecast for the remaining days extends the curve to a landing of 107% of target, crossed around the 28th. The light is red.](/assets/img/nostradabricks/landing-principle-en.svg)](/assets/img/nostradabricks/landing-principle-en.svg)

*Simulated data, fictional team, amounts expressed as % of target. Click to enlarge.*

## The approach: treat forecasting as an experiment

Before writing a single line of model code, I defined exactly what I predict, what I compare against and how I would know whether I had succeeded. It is the least visible part of the project and, to me, the most important.

**The predicted quantity.** For one team, one month and a run day `t`:

```text
landing(t) = Σ actual costs from day 1 to day t  +  Σ forecast costs from day t+1 to month end
light(t)   = landing(t) / target
```

So a model is not judged on how well it guesses next Tuesday's cost, but on **the quantity the decision depends on**: the monthly total. A model can be off day by day and still hit the total, and it is the total that sets the light.

**The hypothesis to test.** Stated up front: *a model chosen per team produces a more accurate landing than the run-rate rule, at the same day of the month.* The run rate (the month's average daily spend so far, extended to month end) is not a straw man: it is what everyone already does in Excel, and it is a surprisingly tough baseline on regular series. Without it, a 6% WAPE would mean nothing: good or bad compared to what? A method that does not beat the run rate has no place in production, however sophisticated it is.

**The success criteria.** An error measured in dollars, stratified by day of the month, on data unseen at forecast time. Everything else in the project follows from those three choices.

### A principle: realistic numbers rather than flattering ones

This is a pilot, not a finished product, and I wanted its numbers to be exactly what they are. In forecasting it is very easy to get a nice score that will not hold in production: let a bit of the future leak into training, pick the model on the same cases used to score it, compare against nothing, or only show the models that win. An inflated score is worse than no score, because a manager will make decisions on it.

Concretely, each precaution described below targets a specific bias:

| Risk | Precaution |
|:---|:---|
| Future leaking into training | Time split before any feature, a unit test, a perturbation probe |
| Overfitting to the backtest | Selection replayed in chronological order and scored on an unseen month; 2-point hysteresis against noise |
| No point of comparison | Run-rate rule evaluated in the same test, on exactly the same cases |
| A metric that flatters small teams | Dollar-weighted WAPE, stratified by day of the month |
| Backtest easier than reality | History of the forecasts actually published, compared to actuals once the month closes |
| Results cherry-picked after the fact | Every model reported as is, including the ones that lose |
| Uncertainty overstated or misnamed | Range labeled indicative, coverage still to be measured |
{: .table-wrap }

None of these precautions improves the score. Several make it worse. That is exactly why they matter.

The same rule applies to the presentation. In the short video prepared for the hackathon, every screen carried a badge: blue for a rule read in the code, green for a real measurement, grey for a simulated series processed by the real code. This post follows the same logic: every chart says whether it shows real aggregated data or a fictional team.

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

**The data.** Everything starts from Databricks system tables: `system.billing.usage` for billed consumption, multiplied by list price. Each cost is attributed to a team through its tags. Anything without a tag stays visible as `NON_ATTRIBUE` (unattributed) instead of being spread around at random. Tag governance is a validity condition here: if attribution is wrong, the team's time series is wrong, and no model will fix that.

**Quality as a precondition.** Before a single model runs, a check returns a three-level verdict. `WARNING` informs without changing any computation. `BLOCKED` forces the white light. A team with costs that have no published price goes white until the price arrives. Since the pipeline recomputes everything every day, it heals itself when the missing data eventually lands. About 9 percent of billing rows arrive a day late, so the run on day D works on data up to D-2: a series truncated at the end would look like a drop in consumption, and a model would learn it as one.

**Industrialization.** A Databricks Asset Bundle, an Azure DevOps pipeline, a versioned Python wheel, a job scheduled at 3 a.m. in four tasks, and a dashboard whose definition lives in the Git repository. The test suite has 191 tests on the pinned stack. That matters for the science too: an experiment you cannot replay identically is not an experiment. Every published forecast carries the version of the pipeline that produced it. I do not use MLflow for this pilot: autologging made the daily job too long, and traceability goes through the Gold tables (scores, backtest cases, published history) and a backtest fingerprint. It is a deliberate trade-off, not an oversight.

**Three statuses, never mixed.** Data quality (`OK`, `WARNING`, `BLOCKED`), target status (official budget, reference OK, reference to review) and the light are three independent columns. A status column holds a word, never an amount. It sounds trivial; it is what lets you tell, in front of a white light, whether it comes from the data or from the target.

## Seven models, seven assumptions about the world

This is where I learned the most, and where I was most wrong at the start. What I came to understand is that a forecasting model is not a magic box: it is an **assumption about how the series behaves**. It does well when its assumption holds and misleads when it breaks.

| Model | What it assumes | When it breaks |
|:---|:---|:---|
| `BASELINE` (run rate) | The average pace since the 1st will hold until month end | Early in the month a weekend weighs too much; a one-off spike gets extended over every remaining day |
| `SEASONAL_NAIVE` | Each weekday looks like the average of the last four same weekdays | When the weekly profile changes (new workload, migration) |
| `ETS` | Level, trend and season evolve slowly; recent past counts more, with exponentially decaying weights | After a sudden break it takes time to adjust |
| `THETA` | Once the 7-day cycle is removed, the series follows a trend that can be damped and smoothed | When the recent trend is not representative of the rest of the month |
| `PROPHET` | The series is a **sum**: piecewise trend, seasonalities, holidays | With little history it over-reads; with no yearly season observed, it cannot learn one |
| `LIGHTGBM` | The relationship between series-derived features (lags, weekday, holiday) and the day's cost is stable and learnable | Few examples per team; and a tree cannot **extrapolate** beyond values it has seen |
| `ENSEMBLE` (median) | Model errors are not perfectly correlated, so the median neutralizes a model that goes off the rails | When every model is wrong in the same direction |
{: .table-wrap }

Two lessons I learned the hard way.

**Trees do not extrapolate.** A team whose consumption grows month after month will eventually exceed everything LightGBM saw in training, and its predictions will stay capped. That is a mathematical property of decision trees, not a tuning issue.

**Our `SEASONAL_NAIVE` is not quite the textbook seasonal naive.** The classic version repeats the last observed value for the same weekday; ours averages the last four. It is a deliberate choice (less variance), but a purist is right to point it out, and the documentation has to say so.

My engineer's intuition, going in, was that LightGBM would win. It is the "ML" model of the bunch. I was wrong, and the backtest told me so without any tact. I had already written about [what I learned about Prophet](/blog/2026/09/what-i-learned-about-facebook-prophet/); this project taught me the next lesson: knowing a model tells you nothing about how it performs on *your* data.

## The protocol: a rolling-origin backtest

Having seven models is useless if you do not know which one to believe. The answer is a **backtest**: replay the past as if you were there, with only the data available at the time, and compare the forecast to what actually happened. The literature calls it **rolling-origin evaluation**.

### The experimental design

- **Origins**: for each of the last four complete months, the backtest stands on days 5, 10, 15, 20 and 25.
- **Training window**: all history available up to the origin (an expanding window), with a 60-day minimum.
- **Horizon**: the remaining days of the month, so the horizon shrinks as the origin moves forward.
- **Evaluated target**: the landing, compared to the month's actual total.
- **Volume**: 4 months × 5 days × 10 teams × 7 models = **1,400 cases**.
- **Never a random split.** Classic cross-validation that shuffles days would let a model learn from December Mondays to predict November Mondays. Time does not shuffle.

[![Rolling-origin backtest diagram: for each origin (days 5, 10, 15, 20 and 25), history before the cutoff is used for training, the remaining days are hidden, then the predicted landing is compared to the month's actual total.](/assets/img/nostradabricks/rolling-origin-en.svg)](/assets/img/nostradabricks/rolling-origin-en.svg)

### Controlling temporal leakage

Leakage is a model seeing a piece of the future through a back door: a feature computed over the whole series, a normalization done before the split. The score becomes beautiful and means nothing. Three protections:

1. **The split comes first.** The series is cut at `ds <= origin` before any feature is built. LightGBM's features are computed on the truncated series only, and holidays come from a calendar known in advance, which is legitimate.
2. **A unit test** locks that behavior in: `test_backtest_never_sees_the_future`.
3. **A perturbation probe.** My favorite test, because it does not depend on reading the code: multiply every data point after the cutoff by 1,000 and run again. If a single forecast moves, the model was seeing the future. Result: 140 out of 140 forecasts identical. Only the actuals changed. It is an **invariance** test; in infrastructure we would call it a targeted chaos test.

### A limit of the protocol I had not seen

The backtest reads history **as it is today**, already filled in by late-arriving rows. In production, the pipeline sees data that is still incomplete. So the backtest is a little easier than reality. The only honest way to measure production error is to compare the forecasts **actually published** (kept day after day in a history table) to the final actual, once the month is closed. And so that nobody can suspect a forecast of having been redone after the fact, the comparison always takes the **first** publication for the target day, timestamp included.

## The metrics: why WAPE, and why not WAPE alone

### WAPE: an error weighed in dollars

```text
WAPE = Σ |predicted landing − actual total|  /  Σ actual total
```

Add up every error in dollars, then divide once by the total actual. An example with two teams: A spends $100,000 and the forecast misses by $5,000; B spends $1,000 and the forecast misses by $500.

- MAPE, the average of percentages: (5% + 50%) ÷ 2 = **27.5%**. The small team dominates the verdict.
- WAPE: (5,000 + 500) ÷ 101,000 = **5.4%**. The error weighs what it costs.

The other candidates were ruled out for specific reasons. **MAPE** blows up when the actual is close to zero and gives a $1,000 team the same weight as a $100,000 team. **RMSE** is expressed in each team's own scale, so it cannot be aggregated across teams of different sizes, and it squares large errors, which gives a single atypical month outsized influence. For a FinOps tool, the right question is: by how many dollars are we being misled?

### Stratifying by day of the month

Mixing a forecast made on the 5th with one made on the 25th makes no sense: on the 25th, the landing is already more than 80 percent actual spend. So every error is computed **per control day**, and every comparison is made **at the same day**: a paired comparison, on exactly the same cases, for every model and for the baseline.

### Bias, on top of error

WAPE tells you how far off you are, not in which direction. So I also measured the **mean signed error**: champions underestimate by 2.4 percent on average, and 56 percent of cases fall below the actual. For a tool that announces overruns, that is the wrong direction: a yellow near the threshold may actually be red. Without that second metric I would not have seen it.

## Picking the champion, and the selection trap

Every team has its own profile, so every team gets the model with the best WAPE on its own backtest. It is the same logic as Databricks' *Many Model Forecasting* framework. But picking the best of seven introduces a well-known bias, and I had to learn how to handle it.

**Selection bias.** If you pick the best of seven candidates on about twenty cases, then report its score on those same cases, you report an optimistic score: part of its win is luck. It is the winner's curse, the statistical equivalent of tuning an alert threshold on the very incident you want to detect.

**The fix: chronological validation.** The pipeline replays the selection as it would have happened over time: champion chosen on the *previous* months, scored on the *next* month, which it has never seen. That out-of-sample number is what actually measures the "one champion per team" policy. It is compared to the baseline on exactly the same months.

**Hysteresis against noise.** The incumbent champion is only dethroned if another model beats it by at least **2 points**. Over four months, a smaller gap is noise: for one team, ENSEMBLE scores 2.32% against 2.41% for ETS. Switching models for nine hundredths of a point would make the forecast unstable without making it better. It is exactly the logic of a thermostat, or an autoscaling rule with a cooldown.

**Fallbacks.** 60 days of history minimum before forecasting. If a model fails on a case, the baseline for that same case replaces it in its score, which penalizes it without eliminating it.

## The real results

Here is what the backtest gives on our real data, July to October 2026: 1,400 cases, all eligible, no failures.

[![WAPE by day of the month: the selected champions score 10.3% on the 5th, 8.8% on the 10th, 6.3% on the 15th, 4.2% on the 20th and 1.9% on the 25th, against 12.1%, 9.3%, 7.9%, 5.0% and 2.1% for the run-rate baseline. Overall: 6.3% against 7.3%.](/assets/img/nostradabricks/wape-by-day-en.svg)](/assets/img/nostradabricks/wape-by-day-en.svg)

*WAPE across all teams, weighted in dollars. Click to enlarge.*

**The hypothesis holds, modestly.** Champions beat the run rate on each of the five control days, and 6.3% against 7.3% overall. One point. Part of the explanation is our largest team, close to 40 percent of the costs, whose consumption is regular enough that the run rate stays its best option. On other teams the gap is clear: one goes from 22% to 14%, another from 6% to 3%.

**No single model beats the baseline.** Applied uniformly to every team: `BASELINE` 7.3%, `ENSEMBLE` 7.5%, `THETA` 8.1%, `ETS` 8.2%, `LIGHTGBM` 8.4%, `SEASONAL_NAIVE` 8.8%, `PROPHET` 10.9%. The whole gain comes from **choosing per team**. That is the most interesting result scientifically, and it was not the one I expected.

Why keep Prophet if it comes last and is the most expensive to fit? Because it is the only one of the seven that knows Québec's statutory holidays, and the holiday season has never been observed. I keep it until December has been measured, then I reassess. Removing a model is a decision to make on data, not on a hunch.

[![Overall WAPE of each model applied to every team: champion per team 6.3%, BASELINE 7.3%, ENSEMBLE 7.5%, THETA 8.1%, ETS 8.2%, LIGHTGBM 8.4%, SEASONAL_NAIVE 8.8%, PROPHET 10.9%.](/assets/img/nostradabricks/models-vs-baseline-en.svg)](/assets/img/nostradabricks/models-vs-baseline-en.svg)

*Real aggregated data, no team named. The dashed line marks the run rate.*

**LightGBM wins nowhere.** Champions: ETS for six teams, the seasonal average for two, the run rate for two. With one series per team and eight months of history, a machine learning model does not have enough examples. That is consistent with the M4 competition, where simple statistical methods and their combinations finished ahead of pure ML methods. I had to see it in my own numbers.

**Error shrinks through the month, as expected.** 10% on the 5th, under 2% on the 25th. So next to every light, the dashboard shows the historical error *for that day of the month*: an empirical measure of uncertainty, more honest than a theoretical interval. A red at 101% on the 3rd does not weigh like a red at 115% on the 20th. Early-month instability is very real: for our largest team, the run rate announced 57% of target with data through November 1, and 94% with data through the 3rd. November 1 was a Sunday: an average computed on a single weekend day underestimates the whole month.

[![Illustrative chart: the landing published every day for a fictional team. The champion's curve stays close to the final actual of 106%, while the run rate starts at 81% on the 1st and swings with the weekends before converging.](/assets/img/nostradabricks/convergence-en.svg)](/assets/img/nostradabricks/convergence-en.svg)

*Simulated data, fictional team. The simulated champion knows the true weekly profile here, which makes it steadier than in reality; the chart shows the mechanism, not a performance.*

**A first check outside the backtest.** October is the first closed month covered by the history of actually published forecasts. The forecast published with data through the 26th was 1.8% off the final actual across all teams, the one through the 28th 0.7%. That is late in the month, so easy; November, published every day since the 1st, will be the real test.

### What these numbers do not prove

I care about this section, because it is what separates a demonstration from a conclusion.

- **The sample is small.** 1,400 cases, but not 1,400 independent observations: the five forecasts for one team in one month are strongly correlated. In practice, that is about four independent observations per team. The one-point gap is an **indication**, not a proof.
- **I did not run a significance test.** A Diebold-Mariano test, which compares two series of forecast errors, would be the next step. With four months per team its power would be low, and I would rather say so than display a fragile p-value.
- **The in-sample score is optimistic**, for the reason explained above. The number that counts is the chronological validation.

### Three real cases

In November, one of our teams was red from the data of the 1st, and on every one of the month's 22 runs. The pipeline predicted it would cross its target around the 28th, and the month played out as forecast. The information was there four weeks before the bill. Not a smarter model: a warning early enough to act.

In September, another team received a workload transferred from a neighboring team. With a target computed as a **mean**, its light would have turned red by mistake. With the **median** of the last three months, it stayed yellow at 94%. The median is a robust estimator: over three months, two would have to be atypical to move it, while one is enough to drag the mean. When the target drifts more than 40 percent away from the last complete month, the dashboard says "reference to review" instead of staying silent.

The third case is about the dashboard itself. In mid-November, three teams were over their target while the "Forecast gap" counter showed a saving: it is a **net** gap, and the other teams' savings offset the overruns. The number was correct, but it hid the information that matters. I replaced the count of teams above target with a table that lists every overrun, team by team, and the net gap's subtitle now says what it adds up. An aggregate can be accurate and misleading at the same time.

## Uncertainty: what the range means, and what it does not

Each model produces, day by day, an 80 percent lower and upper bound. The monthly range shown is the **sum** of those daily bounds. For a long time I believed that gave an 80 percent interval on the monthly total. It does not.

The sum of quantiles is not the quantile of the sum. They only coincide if every day's error moves in perfect lockstep. In reality, errors from one day to the next are correlated, but not perfectly, and the resulting interval has no defined confidence level. The right method, described by Hyndman and Athanasopoulos, is to **simulate** full month trajectories and read the quantiles of their totals.

Meanwhile, three decisions:

- the dashboard calls it an **indicative range**, and I never say "80 percent" out loud anymore;
- the light is computed on the point forecast, not on the range;
- the **actual coverage** (the share of months where the final actual fell inside the published range) will be measured on the history of published forecasts. It is the only way to know what the range is worth.

## An audit: is the method in line with standard practice?

Before presenting, I wanted to know whether I had reinvented a square wheel. I ran a methodical audit: for each choice in the pilot, look up what cloud providers, Databricks, the FinOps Foundation and the forecasting literature document **publicly**. I stick to what their documentation says; I do not claim to know anything about their internal systems.

| Pilot choice | What is publicly documented |
|:---|:---|
| Alert on the forecast landing, not only on actual spend | AWS Budgets offers alerts on **forecasted** spend; the FinOps Foundation recommends notifying stakeholders when the forecast threatens the budget |
| 80 percent range | It is the level of the prediction interval shown by AWS Cost Explorer |
| WAPE as the metric | Amazon Forecast computes WAPE on each of its backtest windows |
| Leak-free rolling-origin backtest | Standard practice in forecast evaluation (Petropoulos et al.; Hewamalage et al.) |
| Prophet on system tables | It is the model in Databricks' billing forecast demo |
| Several models competing, one champion per series | It is the principle of Databricks' *Many Model Forecasting* framework |
| ETS, Theta and combinations | In the M4 competition, most of the most accurate methods combined approaches, mostly statistical |
| LightGBM | The winning method of the M5 competition is built on LightGBM |
| Run rate as a fallback | Microsoft's FinOps guide suggests projecting manually from the daily or monthly run rate when the forecast is disturbed |
{: .table-wrap }

Two findings reassured me, and one made me careful. Reassured: every building block of the pilot matches a documented practice, and Azure Cost Management describes its own forecast as a time series linear regression, which puts the approach at least at the level of the native tool. Reassured again: neither Databricks' billing forecast demo nor the documentation of Azure's native forecast describes a backtest or a comparison with a baseline. Measuring its own error, per team, is where the pilot adds something, borrowing the evaluation logic of *Many Model Forecasting*. Careful: the audit also surfaced the limits I lay out below, starting with the range and selection bias. An audit that only finds confirmations is not an audit.

## What the pilot does not do yet

- **It is not the real bill.** List prices, Databricks consumption only, no discounts and no underlying Azure infrastructure.
- **The models are univariate.** They observe a change; they do not anticipate it. In November, two days of unusual spending, roughly double the norm, multiplied one team's announced overrun by five in a week. No model could have seen it coming without being told a project was starting.
- **The deployment pipeline still needs checking.** The test suite passes on the pinned stack, but the pipeline delegates to the shared deployment template, and I have not yet confirmed that the tests run there on every release.
- **Less than a year of history.** No yearly seasonality can be learned, and no holiday season has ever been observed. December will be a real test.
- **A slight downward bias**, measured but not yet corrected.

## My strengths, my weaknesses

**Where I am solid.** Everything that belongs to engineering: blocking quality checks, tag attribution, publication safeguards, tests, bundle deployment, the history of published forecasts that lets anyone check after the fact. And, I believe, the attitude: define the measure before the model, keep the baseline in the test, only publish a number you can defend. That reflex comes straight from twenty-five years of production.

**Where I am still learning.** The machine learning itself. I am moving into data science, and this project was a learning ground as much as a deliverable. I built myself a real curriculum to master every piece of the pilot: each model's assumptions, why WAPE rather than MAPE, what leakage really is, why a sum of quantiles is not a quantile. I designed and built this pilot with the help of an AI coding assistant, and I am glad to say so, because how you use one makes all the difference. I did not hand the project over to it: I studied my own case, questioned it, cross-checked its answers against the code, the data and the literature, and kept the methodological decisions. It served as a tutor, a critical reviewer and a partner for the method audit, in a three-level curriculum I set for myself (understand the system, follow the data through the code, defend every choice), with check questions at every step. Used that way, it is a remarkable learning accelerator, and a reviewer that lets nothing slide. That work surfaced uncomfortable things: my documentation contradicted the code in three places, my range did not mean what I claimed, and my favorite model lost everywhere.

**What I would do differently.** Measure before widening. I put seven models in competition before having a clean "champion versus run rate" table on months the selection had never seen. For a one-point gain, "is it worth seven models?" is a fair question, and I did not have the numbers as early as I should have.

## What comes next

In order: **measure, widen, enrich.**

1. **Measure**: error of the forecasts actually published and actual coverage of the range, one closed month at a time; a range built by simulating trajectories; a correction for the downward bias.
2. **Widen**: an eighth candidate in the same backtest, a time series foundation model (Chronos, TimesFM) or Databricks' `ai_forecast` function; then a **global** LightGBM trained on all teams at once, like the winning M5 methods. With ten series the gain is not guaranteed, which is exactly why we have a backtest.
3. **Enrich**: let teams declare upcoming changes to get past univariate models, and get closer to the real bill, discounts included.

## What I take away

The method is nothing exotic, and that is on purpose. Cloud providers alert on *forecast* spend, Databricks demonstrates Prophet on its system tables, *Many Model Forecasting* also picks one model per series, and the literature has repeated since M4 that simple statistical methods hold their own against ML on short series. What Nostradabricks adds is measurement: an error per team and per day of the month, a baseline in the same test, a selection validated in time order, and a pipeline that would rather stay quiet than show a doubtful number.

The biggest lesson for me is not technical. Without a backtest, I would never have known that for our largest team, the run rate is enough. Knowing when a sophisticated model is *not* needed is data science too.

How do you validate your cloud cost forecasts? The comments are open.

## Sources

1. Databricks. *Billing forecast from system tables* (demo). [notebooks.databricks.com](https://notebooks.databricks.com/demos/uc-04-system-tables/01-billing-tables/02-forecast-billing-tables.html)
2. Databricks. *A Framework for Multi-Model Forecasting on Databricks*. [databricks.com](https://www.databricks.com/blog/framework-multi-model-forecasting-databricks)
3. Databricks. *ai_forecast function*. [docs.databricks.com](https://docs.databricks.com/en/sql/language-manual/functions/ai_forecast)
4. FinOps Foundation. *Forecasting capability*. [finops.org](https://www.finops.org/framework/capabilities/forecasting/)
5. Makridakis, S. et al. *The M4 Competition: results, findings, conclusion and way forward*. International Journal of Forecasting, 2018. [pure.unic.ac.cy](https://pure.unic.ac.cy/en/publications/the-m4-competition-results-findings-conclusion-and-way-forward/)
6. Petropoulos, F. et al. *Forecasting: theory and practice*. International Journal of Forecasting, 2022. [arxiv.org](https://arxiv.org/abs/2012.03854)
7. Hewamalage, H., Ackermann, K. and Bergmeir, C. *Forecast evaluation for data scientists: common pitfalls and best practices*. 2022. [arxiv.org](https://arxiv.org/abs/2203.10716)
8. Hyndman, R. J. and Athanasopoulos, G. *Forecasting: Principles and Practice*, section "Prediction intervals for aggregates". [otexts.com](https://otexts.com/fpp2/aggregates.html)
9. AWS. *Evaluating predictor accuracy* (WAPE). [docs.aws.amazon.com](https://docs.aws.amazon.com/forecast/latest/dg/metrics.html)
10. AWS. *Forecasting with Cost Explorer*. [docs.aws.amazon.com](https://docs.aws.amazon.com/cost-management/latest/userguide/ce-forecast.html)
11. AWS. *Best practices for AWS Budgets*. [docs.aws.amazon.com](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-best-practices.html)
12. Microsoft. *Quickstart: Start using Cost Analysis*, section "Forecasting costs". [learn.microsoft.com](https://learn.microsoft.com/azure/cost-management-billing/costs/quick-acm-cost-analysis)
13. Microsoft. *FinOps toolkit: Forecasting*. [learn.microsoft.com](https://learn.microsoft.com/cloud-computing/finops/framework/quantify/forecasting)
14. In, Y. and Jung, J.-Y. *Simple averaging of direct and recursive forecasts via partial pooling using machine learning* (winning method of M5 Accuracy). International Journal of Forecasting, 2022. [sciencedirect.com](https://www.sciencedirect.com/science/article/abs/pii/S0169207021001813)
