---
layout: post
title: "Nostradabricks : prévoir la facture Databricks de fin de mois avec sept modèles et un backtest honnête"
date: 2026-12-08 19:46:00 -0500
lang: fr
tags: [machine-learning, forecasting, time-series, mlops, data-science, hackathon, finops, databricks]
description: "Comment j'ai bâti une prévision quotidienne des coûts Databricks par équipe : sept modèles, un backtest sans fuite, des feux et des limites assumées."
translation_url: /blog/2026/12/nostradabricks-forecasting-databricks-month-end-costs/
translation_label: "🇬🇧 Read this article in English"
---

> **En bref**
> - Chaque matin, un pipeline Databricks estime où chaque équipe va terminer son mois, compare ce chiffre à sa cible et allume un feu vert, jaune, rouge ou blanc.
> - Sept modèles s'affrontent dans un backtest sans fuite. Résultat honnête : le gain sur la simple règle de trois est d'un point de WAPE, et c'est le choix d'un champion par équipe qui le produit, pas un modèle miracle.
> - Ma force a été d'en faire un produit : contrôle de qualité bloquant, tests, Asset Bundle, dashboard versionné. Ma faiblesse : le ML, que j'ai dû apprendre en profondeur en cours de route.
{: .in-brief }

Il y a une question que j'entends chaque mois depuis que je gère des plateformes Databricks : « Est-ce qu'on va dépasser ? » Et chaque mois, la réponse arrive au même moment, c'est-à-dire trop tard. L'alerte de budget sonne quand l'argent est déjà dépensé.

Cette semaine, j'ai présenté **Nostradabricks** dans un hackathon interne. Le nom est un clin d'œil, la promesse est sérieuse : *prédire aujourd'hui, éviter les surprises demain*. Ce billet raconte ce qu'on a construit, comment, les chiffres réels du backtest, et surtout ce que j'ai appris en chemin, y compris les endroits où je me suis trompé.

Je précise une chose d'emblée, parce qu'elle colore tout le reste : je viens de l'infrastructure. Vingt-cinq ans de Linux, d'automatisation, de Terraform, d'Ansible et d'Azure. La data science, je l'apprends depuis peu, avec mon certificat à la TÉLUQ et des compétitions Kaggle. Ce projet est exactement à la frontière des deux mondes.

## Le problème : une alerte qui arrive trop tard

Une plateforme Databricks partagée par une dizaine d'équipes, c'est une facture commune et des responsabilités dispersées. Les outils natifs montrent très bien ce qui a été dépensé. Ce qu'un gestionnaire veut savoir, c'est autre chose :

1. Où mon équipe va-t-elle **terminer** le mois ?
2. Est-ce au-dessus de ma **cible** ?
3. Si oui, **quand** vais-je la franchir ?

Ces trois questions tiennent dans trois montants et un feu :

- le **cumul réel** depuis le début du mois;
- l'**atterrissage**, soit le réel plus la prévision des jours restants;
- la **cible**, soit le budget officiel de l'équipe s'il existe, sinon la médiane des trois derniers mois complets.

Le feu, c'est simplement atterrissage ÷ cible : vert sous 90 %, jaune entre 90 et 100 %, rouge au-delà. Et un quatrième état que je tenais absolument à avoir : **blanc**, quand les données sont insuffisantes ou douteuses. Mieux vaut un feu blanc qu'un faux rouge.

## L'architecture : un pipeline comme un autre

C'est ici que je suis chez moi. Un pipeline ML, au fond, c'est un pipeline CI/CD dont les artefacts sont des tables, des scores et des prévisions plutôt que des binaires.

```mermaid
flowchart LR
  A["Tables système<br/>billing.usage × list_prices"] --> B["Silver<br/>coût quotidien par équipe<br/>(attribution par tags)"]
  B --> C{"Contrôle de qualité<br/>OK / WARNING / BLOCKED"}
  C -- BLOCKED --> W["Feu blanc"]
  C -- OK --> D["7 modèles<br/>backtest + champion<br/>par équipe"]
  D --> E["Gold<br/>prévisions, historique publié,<br/>scores"]
  E --> F["Dashboard<br/>vue gestionnaire<br/>vue technique"]
```

**Les données.** Tout part des tables système de Databricks : `system.billing.usage` pour la consommation facturée, multipliée par le prix catalogue. Chaque coût est rattaché à une équipe par ses tags. Ce qui n'a aucun tag reste visible sous `NON_ATTRIBUE` au lieu d'être réparti au hasard. La gouvernance des tags, que je prêche depuis des années, est devenue ici une dépendance technique : sans elle, aucune prévision par équipe n'est possible.

**La qualité avant le calcul.** Avant qu'un seul modèle tourne, un contrôle donne un verdict à trois niveaux. `WARNING` ne change rien aux calculs, il informe. `BLOCKED` force le feu blanc. Une équipe qui a des coûts sans prix publié passe au blanc le temps que le prix arrive. Comme le pipeline recalcule tout chaque jour, il se guérit seul quand la donnée manquante finit par arriver. Détail qui compte : environ 9 % des lignes de facturation arrivent avec un jour de retard, alors le calcul du jour J porte sur les données de J-2.

**L'industrialisation.** Un Databricks Asset Bundle, un pipeline Azure DevOps, un wheel Python versionné, un job planifié à 3 h du matin en quatre tâches, et un dashboard dont la définition vit dans le dépôt Git, comme n'importe quelle autre ressource. La suite de tests compte 191 tests sur la pile épinglée. Si je devais résumer ma contribution en une phrase, ce serait celle-là : *un produit, pas un notebook*.

## Les sept modèles

C'est la partie où j'ai le plus appris, et où je me suis le plus trompé au départ.

| Modèle | L'intuition | Pourquoi il est là |
|:---|:---|:---|
| `BASELINE` | La règle de trois : moyenne quotidienne du mois en cours, prolongée jusqu'à la fin | Le point de référence que tout le monde fait déjà dans Excel |
| `SEASONAL_NAIVE` | Pour chaque jour à venir, la moyenne des quatre derniers jours de semaine identiques | Capte le cycle semaine et fin de semaine sans rien apprendre |
| `ETS` | Lissage exponentiel : le passé récent compte plus que le passé lointain | Un classique robuste des séries courtes |
| `THETA` | Une tendance amortie, sur une série désaisonnalisée sur 7 jours | Très bon élève de la compétition M4 |
| `PROPHET` | Tendance plus saisonnalités plus jours fériés, additionnés | Le seul qui connaît les jours fériés du Québec |
| `LIGHTGBM` | Arbres de gradient sur des variables tirées de la série (retards, jour de semaine, férié) | La famille gagnante de la compétition M5 |
| `ENSEMBLE` | La médiane des autres | Combiner réduit souvent l'erreur |

Mon intuition d'ingénieur, en commençant, c'était que LightGBM allait gagner. C'est le modèle « ML » du lot, celui qu'on voit partout sur Kaggle. J'avais tort, et le backtest me l'a dit sans ménagement. J'y reviens plus bas.

J'avais déjà écrit sur [ce que j'ai appris sur Prophet](/blog/2026/09/ce-que-jai-appris-sur-facebook-prophet/). Ce projet m'a appris la leçon suivante : connaître un modèle ne dit rien sur sa performance sur *vos* données.

## Le cœur du projet : le backtest

Avoir sept modèles ne sert à rien si on ne sait pas lequel croire. La réponse, c'est le **backtest** : rejouer le passé comme si on y était, avec seulement les données disponibles à l'époque, et comparer la prévision au réel qui a suivi.

Concrètement, pour chacun des quatre derniers mois complets, on se place aux jours 5, 10, 15, 20 et 25, on coupe la série à cette date, on fait prévoir chaque modèle, puis on compare l'atterrissage prévu au total réel du mois. Quatre mois × cinq jours × dix équipes × sept modèles : **1 400 cas**.

Le piège classique, c'est la **fuite** : un modèle qui, par une variable mal construite, voit un bout du futur. Le score devient magnifique et ne veut plus rien dire. Deux protections :

- un test unitaire, `test_backtest_never_sees_the_future`, qui verrouille le découpage avant tout modèle;
- une sonde que j'ai trouvée élégante : multiplier par 1 000 toutes les données postérieures à la coupure. Si une seule prévision bouge, il y a une fuite. Sur 140 prévisions rejouées, aucune n'a bougé. Seul le réel a changé.

C'est exactement la logique d'un test de non-régression en infrastructure : on ne fait pas confiance, on vérifie.

### Le WAPE : une erreur pesée en dollars

Pour noter les modèles, j'utilise le **WAPE** (*Weighted Absolute Percentage Error*). On additionne toutes les erreurs en dollars, puis on divise une seule fois par le réel total.

Un petit exemple. Deux équipes : A dépense 100 000 $ et la prévision rate de 5 000 $; B dépense 1 000 $ et la prévision rate de 500 $.

- MAPE, la moyenne des pourcentages : (5 % + 50 %) ÷ 2 = **27,5 %**. La petite équipe domine le jugement.
- WAPE : (5 000 + 500) ÷ 101 000 = **5,4 %**. L'erreur pèse ce qu'elle coûte.

Pour un outil FinOps, c'est la bonne question : combien de dollars me trompe-t-on ?

### Un champion par équipe, sans s'emballer

Chaque équipe a son profil de consommation, alors chaque équipe reçoit le modèle qui a le meilleur WAPE sur son propre backtest. Avec un garde-fou : le champion en place n'est détrôné que si un autre modèle fait mieux d'au moins **2 points**. Sur quatre mois de backtest, un écart plus petit, c'est du bruit, et changer de modèle chaque mois rendrait la prévision instable sans la rendre meilleure. C'est de l'hystérésis, exactement comme dans un thermostat ou une règle d'autoscaling.

Autres garde-fous : 60 jours d'historique minimum avant de prévoir, et si un modèle échoue, la règle de trois prend le relais.

## Les résultats réels, sans maquillage

Voici ce que donne le backtest sur nos données réelles, de juillet à octobre 2026 : 1 400 cas, tous admissibles, aucun échec.

[![WAPE selon le jour du mois : les champions retenus font 10,3 % le 5, 8,8 % le 10, 6,3 % le 15, 4,2 % le 20 et 1,9 % le 25, contre 12,1 %, 9,3 %, 7,9 %, 5,0 % et 2,1 % pour la règle de trois. Global : 6,3 % contre 7,3 %.](/assets/img/nostradabricks/wape-by-day-fr.svg)](/assets/img/nostradabricks/wape-by-day-fr.svg)

*WAPE toutes équipes confondues, pondéré en dollars. Cliquer pour agrandir.*

Ce que je retiens, et que j'ai dit tel quel en présentation :

**Le gain global est modeste.** 6,3 % contre 7,3 % : un point. Une partie s'explique par notre plus grosse équipe, près de 40 % des coûts, dont la consommation est assez régulière pour que la règle de trois reste la meilleure. Sur d'autres équipes, l'écart est net : l'une passe de 22 % à 14 %, une autre de 6 % à 3 %.

**Aucun modèle seul ne bat la règle de trois.** Appliqués à toutes les équipes, les modèles donnent : `BASELINE` 7,3 %, `ENSEMBLE` 7,5 %, `THETA` 8,1 %, `ETS` 8,2 %, `LIGHTGBM` 8,4 %, `SEASONAL_NAIVE` 8,8 %, `PROPHET` 10,9 %. Le gain vient entièrement du **choix par équipe**. C'est l'argument le plus solide en faveur de l'architecture, et ce n'était pas celui que j'attendais.

**LightGBM ne gagne nulle part.** Les champions sont ETS pour six équipes, la moyenne saisonnière pour deux, la règle de trois pour deux. Avec une série par équipe et huit mois d'historique, un modèle d'apprentissage machine n'a tout simplement pas assez d'exemples. La littérature le dit depuis la compétition M4. Moi, il a fallu que je le voie dans mes propres chiffres.

**L'erreur fond avec le mois.** 10 % le 5, moins de 2 % le 25. C'est normal : plus le mois avance, plus l'atterrissage est fait de réel. Le dashboard affiche donc l'erreur historique *selon le jour du mois* à côté de chaque feu. Un rouge à 101 % le 3 ne pèse pas comme un rouge à 115 % le 20.

### Un cas qui m'a convaincu

En novembre, une de nos équipes était au rouge dès les données du 1er, et sur chacun des 22 calculs du mois. Le pipeline annonçait un franchissement de la cible vers le 28. Le mois s'est déroulé comme prévu. L'information était là quatre semaines avant que la facture ne la confirme. C'est exactement la valeur que je cherchais : pas un modèle plus malin, mais un avertissement assez tôt pour agir.

Autre cas instructif : une équipe a reçu en septembre une charge de travail transférée d'une autre équipe. Avec une cible calculée en **moyenne**, son feu aurait viré au rouge à tort. Avec la **médiane** des trois derniers mois, il est resté jaune à 94 %. Un seul mois hors norme ne déplace pas une médiane. Quand la cible s'éloigne de plus de 40 % du dernier mois complet, le dashboard affiche « référence à revoir » plutôt que de se taire.

## Ce que le pilote ne fait pas encore

Je préfère annoncer les limites moi-même plutôt que de me les faire opposer.

- **Ce n'est pas la vraie facture.** Prix catalogue, consommation Databricks seulement, sans remises ni infrastructure Azure sous-jacente.
- **Les modèles sont univariés.** Ils constatent un changement, ils ne l'anticipent pas. En novembre, deux journées de dépense inhabituelle, environ le double de la normale, ont multiplié par cinq le dépassement annoncé d'une équipe en une semaine. Aucun modèle ne pouvait le voir venir sans qu'on lui dise qu'un projet démarrait.
- **Le score est en partie optimiste.** Les champions sont choisis sur les mêmes mois qui servent à les noter. Une vérification chronologique existe (choisir sur les mois précédents, noter sur le suivant), mais quatre mois ne font pas une preuve statistique.
- **La fourchette est indicative.** Elle additionne les bornes quotidiennes à 80 %, ce qui ne donne pas un intervalle à 80 % sur le total du mois, parce que les erreurs d'un jour à l'autre sont corrélées. Je ne l'avais pas vu au départ; je ne dis plus jamais « 80 % » à l'oral.
- **Un léger biais à la baisse.** Les champions sous-estiment de 2,4 % en moyenne. Pour un outil qui annonce des dépassements, c'est le mauvais sens : un jaune près du seuil peut en réalité être rouge.
- **Moins d'un an d'historique.** Aucune période des Fêtes jamais observée. Décembre sera un vrai test.

## Mes forces, mes faiblesses

Ce projet m'a renvoyé une image assez nette de mon profil actuel.

**Ce que j'ai bien fait.** Tout ce qui relève de l'ingénierie de plateforme : les contrôles de qualité bloquants, l'attribution par les tags, les garde-fous de publication, les tests, le déploiement par bundle, le dashboard versionné, l'exécution quotidienne sans intervention. Le réflexe de ne publier un chiffre que s'il est défendable vient directement de vingt-cinq ans de production. Je crois que c'est ce qui distingue un pilote crédible d'une démo de notebook.

**Ce qui m'a coûté.** Le machine learning lui-même. J'ai dû me construire un vrai parcours pour maîtriser ce qu'on avait mis en place : comprendre chaque modèle, ses hypothèses, la raison du WAPE plutôt que du MAPE, ce qu'est vraiment une fuite. J'ai utilisé un assistant IA comme formateur et comme auditeur critique, en trois niveaux (comprendre le système, suivre la donnée dans le code, défendre les choix), avec des questions de vérification à chaque étape. Ça m'a fait découvrir des choses inconfortables : ma documentation contredisait le code à trois endroits, ma fourchette ne voulait pas dire ce que j'affirmais, et mon modèle préféré perdait partout.

**Ce que je ferais autrement.** Mesurer avant d'élargir. J'ai mis sept modèles en compétition avant d'avoir un tableau propre « champion contre règle de trois » sur des mois jamais vus. Pour un gain d'un point, la question « est-ce que ça vaut sept modèles ? » est légitime, et je n'avais pas la réponse chiffrée aussi tôt que j'aurais dû.

## La suite

Dans l'ordre : **mesurer, élargir, enrichir.**

1. Mesurer la couverture réelle de la fourchette et l'erreur des prévisions réellement publiées, mois fermé après mois fermé.
2. Ajouter un huitième candidat dans le même backtest : un modèle de fondation pour séries temporelles (Chronos, TimesFM) ou la fonction `ai_forecast` de Databricks.
3. Entraîner un LightGBM **global**, sur toutes les équipes à la fois, comme les méthodes gagnantes de M5. Avec dix séries, le gain n'est pas garanti, et c'est justement pour ça qu'on a un backtest.
4. Corriger le biais à la baisse.
5. Laisser les équipes déclarer leurs changements à venir (un projet, une migration, l'arrêt d'un cluster) pour sortir des limites du modèle univarié.
6. Se rapprocher de la facture réelle, remises comprises.

## Ce que j'en retiens

La méthode n'a rien d'exotique. Les fournisseurs cloud alertent sur la dépense *prévue*, Databricks propose Prophet sur ses tables système, le cadre Many Model Forecasting choisit lui aussi un modèle par série, et la littérature répète depuis M4 que les méthodes statistiques simples et leurs combinaisons tiennent tête au ML sur des séries courtes. Ce que Nostradabricks ajoute, c'est l'honnêteté industrialisée : une erreur mesurée par équipe et par jour du mois, une baseline dans la même épreuve, et un pipeline qui préfère se taire plutôt que d'afficher un chiffre douteux.

La plus grande leçon pour moi n'est pas technique. Sans backtest, je n'aurais jamais su que pour notre plus grosse équipe, la règle de trois suffit. Savoir quand un modèle sophistiqué n'est *pas* nécessaire, c'est aussi de la data science.

Et vous, comment prévoyez-vous vos coûts cloud ? Les commentaires sont ouverts.

## Sources

1. Databricks. *Billing forecast from system tables* (démo). [notebooks.databricks.com](https://notebooks.databricks.com/demos/uc-04-system-tables/01-billing-tables/02-forecast-billing-tables.html)
2. Databricks. *A Framework for Multi-Model Forecasting on Databricks*. [databricks.com](https://www.databricks.com/blog/framework-multi-model-forecasting-databricks)
3. Databricks. *ai_forecast function*. [docs.databricks.com](https://docs.databricks.com/en/sql/language-manual/functions/ai_forecast)
4. FinOps Foundation. *Forecasting capability*. [finops.org](https://www.finops.org/framework/capabilities/forecasting/)
5. Makridakis, S. et al. *The M4 Competition: results, findings, conclusion and way forward*. International Journal of Forecasting, 2018. [pure.unic.ac.cy](https://pure.unic.ac.cy/en/publications/the-m4-competition-results-findings-conclusion-and-way-forward/)
6. Hewamalage, H., Ackermann, K. et Bergmeir, C. *Forecast evaluation for data scientists: common pitfalls and best practices*. 2022. [arxiv.org](https://arxiv.org/abs/2203.10716)
7. Hyndman, R. J. et Athanasopoulos, G. *Forecasting: Principles and Practice*, section « Prediction intervals for aggregates ». [otexts.com](https://otexts.com/fpp2/aggregates.html)
8. AWS. *Evaluating predictor accuracy* (WAPE). [docs.aws.amazon.com](https://docs.aws.amazon.com/forecast/latest/dg/metrics.html)
