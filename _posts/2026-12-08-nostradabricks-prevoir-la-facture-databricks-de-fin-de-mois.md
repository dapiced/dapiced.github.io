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
> - La démarche est traitée comme une expérience : hypothèse posée d'avance, baseline dans la même épreuve, backtest à origine glissante sans fuite, métrique pondérée en dollars, sélection validée dans l'ordre chronologique. Résultat honnête : un point de WAPE gagné sur la règle de trois, grâce au choix d'un modèle par équipe.
> - C'est un pilote, présenté comme tel. Ce que j'y ai surtout mis, c'est de la minutie : je suis encore en apprentissage en ML, alors chaque chiffre publié a été vérifié, y compris ceux qui ne m'arrangeaient pas.
{: .in-brief }

Il y a une question que j'entends chaque mois depuis que je gère des plateformes Databricks : « Est-ce qu'on va dépasser ? » Et chaque mois, la réponse arrive au même moment, c'est-à-dire trop tard. L'alerte de budget sonne quand l'argent est déjà dépensé.

Cette semaine, j'ai présenté **Nostradabricks** dans un hackathon interne. Le nom est un clin d'œil, la promesse est sérieuse : *prédire aujourd'hui, éviter les surprises demain*. Ce billet raconte ce que j'ai construit, mais surtout **comment je me suis assuré que les chiffres veulent dire quelque chose** : le protocole, les hypothèses, les métriques, les tests, et les endroits où la méthode atteint ses limites.

Je précise une chose d'emblée : je viens de l'infrastructure. Vingt-cinq ans de Linux, d'automatisation, de Terraform, d'Ansible et d'Azure. La data science, je suis en train de l'apprendre, avec un certificat universitaire en cours à la TÉLUQ et des compétitions Kaggle. Je le dis sans détour parce que ça explique la façon dont j'ai travaillé : quand on apprend, on ne tient rien pour acquis, alors on vérifie tout. Et j'ai découvert que la rigueur scientifique ressemble beaucoup à la rigueur d'exploitation : on ne croit pas un système sur parole, on le met à l'épreuve.

## Le problème : une alerte qui arrive trop tard

Une plateforme Databricks partagée par une dizaine d'équipes, c'est une facture commune et des responsabilités dispersées. Les outils natifs montrent très bien ce qui a été dépensé. Ce qu'un gestionnaire veut savoir, c'est autre chose :

1. Où mon équipe va-t-elle **terminer** le mois ?
2. Est-ce au-dessus de ma **cible** ?
3. Si oui, **quand** vais-je la franchir ?

Ces trois questions tiennent dans trois montants et un feu :

- le **cumul réel** depuis le début du mois;
- l'**atterrissage**, soit le réel plus la prévision des jours restants;
- la **cible**, soit le budget officiel de l'équipe s'il existe, sinon la médiane des trois derniers mois complets.

Le feu, c'est atterrissage ÷ cible : vert sous 90 %, jaune entre 90 et 100 %, rouge au-delà. Et un quatrième état que je tenais absolument à avoir : **blanc**, quand les données sont insuffisantes ou douteuses. Mieux vaut un feu blanc qu'un faux rouge.

[![Graphique illustratif : le cumul réel d'une équipe fictive monte jusqu'au 8 du mois, puis la prévision des jours restants prolonge la courbe jusqu'à un atterrissage de 107 % de la cible, franchie vers le 28. Le feu est rouge.](/assets/img/nostradabricks/landing-principle-fr.svg)](/assets/img/nostradabricks/landing-principle-fr.svg)

*Données simulées, équipe fictive, montants exprimés en % de la cible. Cliquer pour agrandir.*

## La démarche : traiter la prévision comme une expérience

Avant d'écrire une ligne de modèle, j'ai défini précisément ce que je prédis, contre quoi je me compare et comment je saurai si j'ai réussi. C'est la partie la moins visible du projet, et à mes yeux la plus importante.

**La quantité prédite.** Pour une équipe, un mois donné et un jour de calcul `t` :

```text
atterrissage(t) = Σ coûts réels du 1er au jour t  +  Σ coûts prévus du jour t+1 à la fin du mois
feu(t)          = atterrissage(t) / cible
```

On ne juge donc pas le modèle sur sa capacité à deviner le coût de mardi prochain, mais sur **la quantité qui sert à la décision** : le total du mois. Un modèle peut se tromper jour par jour et bien viser le total, et c'est le total qui allume le feu.

**L'hypothèse à tester.** Formulée d'avance : *un modèle choisi par équipe produit un atterrissage plus juste que la règle de trois, à jour du mois égal.* La règle de trois (moyenne quotidienne du mois en cours, prolongée jusqu'à la fin) n'est pas un homme de paille : c'est ce que tout le monde fait déjà dans Excel, et c'est une baseline étonnamment coriace sur des séries régulières. Sans elle, un WAPE de 6 % ne voudrait rien dire : bon ou mauvais par rapport à quoi ? Une méthode qui ne bat pas la règle de trois n'a pas sa place en production, peu importe sa sophistication.

**Les critères de réussite.** Une erreur mesurée en dollars, stratifiée par jour du mois, sur des données jamais vues au moment de la prévision. Tout le reste du projet découle de ces trois choix.

### Un principe : des chiffres réalistes plutôt que flatteurs

C'est un pilote, pas un produit fini, et je voulais que ses chiffres soient exactement ce qu'ils sont. En prévision, il est très facile d'obtenir un beau score qui ne tiendra pas en production : laisser filtrer un peu de futur dans l'entraînement, choisir le modèle sur les mêmes cas qui servent à le noter, comparer à rien, ou ne montrer que les modèles qui gagnent. Un score gonflé est pire qu'aucun score, parce qu'un gestionnaire va prendre des décisions dessus.

Concrètement, chaque précaution décrite plus bas vise un biais précis :

| Risque | Précaution |
|:---|:---|
| Fuite du futur dans l'entraînement | Découpage temporel avant toute variable, test unitaire, sonde par perturbation |
| Surajustement au backtest | Sélection refaite dans l'ordre chronologique, notée sur un mois jamais vu; hystérésis de 2 points contre le bruit |
| Absence de point de comparaison | Règle de trois évaluée dans la même épreuve, sur exactement les mêmes cas |
| Métrique qui flatte les petites équipes | WAPE pondéré en dollars, stratifié par jour du mois |
| Backtest plus facile que la réalité | Historique des prévisions réellement publiées, comparé au réel une fois le mois fermé |
| Résultats choisis après coup | Tous les modèles rapportés tels quels, y compris ceux qui perdent |
| Incertitude surestimée ou mal nommée | Fourchette qualifiée d'indicative, couverture à mesurer |
{: .table-wrap }

Aucune de ces précautions n'améliore le score. Plusieurs le dégradent. C'est précisément pour ça qu'elles comptent.

La même règle vaut pour la présentation. Dans la courte vidéo préparée pour le hackathon, chaque écran portait une pastille : bleue pour une règle lue dans le code, verte pour une mesure réelle, grise pour une série simulée traitée par le vrai code. Ce billet suit la même logique : chaque graphique dit s'il montre des données réelles agrégées ou une équipe fictive.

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

**Les données.** Tout part des tables système de Databricks : `system.billing.usage` pour la consommation facturée, multipliée par le prix catalogue. Chaque coût est rattaché à une équipe par ses tags. Ce qui n'a aucun tag reste visible sous `NON_ATTRIBUE` au lieu d'être réparti au hasard. La gouvernance des tags est ici une condition de validité : si l'attribution est fausse, la série temporelle de l'équipe est fausse, et aucun modèle ne le rattrapera.

**La qualité comme condition préalable.** Avant qu'un seul modèle tourne, un contrôle donne un verdict à trois niveaux. `WARNING` informe sans rien changer aux calculs. `BLOCKED` force le feu blanc. Une équipe qui a des coûts sans prix publié passe au blanc le temps que le prix arrive. Comme le pipeline recalcule tout chaque jour, il se guérit seul quand la donnée manquante finit par arriver. Environ 9 % des lignes de facturation arrivent avec un jour de retard, alors le calcul du jour J porte sur les données de J-2 : une série tronquée à la fin ressemblerait à une baisse de consommation, et un modèle l'apprendrait comme telle.

**L'industrialisation.** Un Databricks Asset Bundle, un pipeline Azure DevOps, un wheel Python versionné, un job planifié à 3 h du matin en quatre tâches, et un dashboard dont la définition vit dans le dépôt Git. La suite de tests compte 191 tests sur la pile épinglée. Pour la science aussi, ça compte : une expérience qu'on ne peut pas rejouer à l'identique n'est pas une expérience. Chaque prévision publiée porte la version du pipeline qui l'a produite. Je n'utilise pas MLflow pour ce pilote : l'autologging allongeait trop le job quotidien, et la traçabilité passe par les tables Gold (scores, cas du backtest, historique publié) et une empreinte du backtest. C'est un compromis assumé, pas un oubli.

**Trois statuts, jamais mélangés.** La qualité des données (`OK`, `WARNING`, `BLOCKED`), le statut de la cible (budget officiel, référence correcte, référence à revoir) et le feu sont trois colonnes indépendantes. Une colonne de statut contient un mot, jamais un montant. Ça paraît anodin; c'est ce qui permet de savoir, devant un feu blanc, s'il vient des données ou de la cible.

## Sept modèles, sept hypothèses sur le monde

C'est la partie où j'ai le plus appris, et où je me suis le plus trompé au départ. Ce que j'ai fini par comprendre, c'est qu'un modèle de prévision n'est pas une boîte magique : c'est une **hypothèse sur la façon dont la série se comporte**. Il est bon quand son hypothèse est vraie et trompeur quand elle casse.

| Modèle | Ce qu'il suppose | Quand ça casse |
|:---|:---|:---|
| `BASELINE` (règle de trois) | Le rythme moyen observé depuis le 1er va se maintenir jusqu'à la fin du mois | En tout début de mois, une fin de semaine pèse trop lourd; un pic ponctuel est prolongé sur tous les jours restants |
| `SEASONAL_NAIVE` | Chaque jour de semaine ressemble à la moyenne des quatre derniers mêmes jours | Quand le profil hebdomadaire change (nouvelle charge, migration) |
| `ETS` | Niveau, tendance et saison évoluent lentement; le passé récent compte plus, avec une pondération qui décroît exponentiellement | Sur une rupture brutale, il met du temps à s'ajuster |
| `THETA` | Après avoir retiré le cycle de 7 jours, la série suit une tendance qu'on peut amortir et lisser | Si la tendance récente n'est pas représentative du reste du mois |
| `PROPHET` | La série est une **somme** : tendance par morceaux, saisonnalités, jours fériés | Avec peu d'historique, il sur-interprète; sans saison annuelle observée, il ne peut pas l'apprendre |
| `LIGHTGBM` | La relation entre des variables tirées de la série (retards, jour de semaine, férié) et le coût du jour est stable et apprenable | Peu d'exemples par équipe; et un arbre ne sait pas **extrapoler** au-delà des valeurs déjà vues |
| `ENSEMBLE` (médiane) | Les erreurs des modèles ne sont pas parfaitement corrélées, donc la médiane neutralise un modèle qui déraille | Quand tous les modèles se trompent dans le même sens |
{: .table-wrap }

Deux remarques que j'ai apprises à mes dépens.

**Les arbres n'extrapolent pas.** Une équipe dont la consommation monte de mois en mois finira par dépasser tout ce que LightGBM a vu à l'entraînement, et ses prédictions resteront plafonnées. C'est une propriété mathématique des arbres de décision, pas un réglage.

**`SEASONAL_NAIVE` n'est pas tout à fait le « seasonal naive » des manuels.** Le classique répète la dernière valeur observée pour le même jour de semaine; le nôtre prend la moyenne des quatre dernières. C'est un choix délibéré (moins de variance), mais un puriste a raison de le relever, et la documentation doit le dire.

Mon intuition d'ingénieur, en commençant, c'était que LightGBM allait gagner. C'est le modèle « ML » du lot. J'avais tort, et le backtest me l'a dit sans ménagement. J'avais déjà écrit sur [ce que j'ai appris sur Prophet](/blog/2026/09/ce-que-jai-appris-sur-facebook-prophet/); ce projet m'a appris la leçon suivante : connaître un modèle ne dit rien sur sa performance sur *vos* données.

## Le protocole : un backtest à origine glissante

Avoir sept modèles ne sert à rien si on ne sait pas lequel croire. La réponse, c'est le **backtest** : rejouer le passé comme si on y était, avec seulement les données disponibles à l'époque, et comparer la prévision au réel qui a suivi. Dans la littérature, on parle d'**évaluation à origine glissante** (*rolling origin*).

### Le plan d'expérience

- **Origines** : pour chacun des quatre derniers mois complets, le backtest se place aux jours 5, 10, 15, 20 et 25.
- **Fenêtre d'entraînement** : tout l'historique disponible jusqu'à l'origine (fenêtre qui s'agrandit), avec un minimum de 60 jours.
- **Horizon** : les jours restants du mois, donc un horizon qui raccourcit à mesure que l'origine avance.
- **Cible évaluée** : l'atterrissage, comparé au total réel du mois.
- **Volume** : 4 mois × 5 jours × 10 équipes × 7 modèles = **1 400 cas**.
- **Jamais de tirage aléatoire.** Une validation croisée classique qui mélange les jours ferait apprendre au modèle des lundis de décembre pour prédire des lundis de novembre. Le temps ne se mélange pas.

[![Schéma du backtest à origine glissante : pour chaque origine (le 5, le 10, le 15, le 20 et le 25), l'historique avant la coupure sert à l'entraînement, les jours restants sont masqués, puis l'atterrissage prévu est comparé au total réel du mois.](/assets/img/nostradabricks/rolling-origin-fr.svg)](/assets/img/nostradabricks/rolling-origin-fr.svg)

### Contrôler la fuite temporelle

La fuite (*leakage*), c'est un modèle qui voit un bout du futur par une porte dérobée : une variable calculée sur toute la série, une normalisation faite avant le découpage. Le score devient magnifique et ne veut plus rien dire. Trois protections :

1. **Le découpage précède tout.** La série est coupée à `ds <= origine` avant la construction de la moindre variable. Les variables de LightGBM sont calculées sur la série tronquée seulement, et les jours fériés viennent d'un calendrier connu d'avance, donc légitime.
2. **Un test unitaire** verrouille ce comportement : `test_backtest_never_sees_the_future`.
3. **Une sonde par perturbation.** C'est mon test préféré, parce qu'il ne dépend pas de la lecture du code : on multiplie par 1 000 toutes les données postérieures à la coupure et on relance. Si une seule prévision bouge, le modèle voyait le futur. Résultat : 140 prévisions sur 140 identiques. Seul le réel a changé. C'est un test d'**invariance** : en infrastructure, on appellerait ça un test de chaos ciblé.

### Une limite du protocole que je n'avais pas vue

Le backtest relit l'historique **tel qu'il est aujourd'hui**, déjà complété par les lignes arrivées en retard. En production, le pipeline voit des données encore incomplètes. Le backtest est donc un peu plus facile que la réalité. La seule façon honnête de mesurer l'erreur de production, c'est de comparer les prévisions **réellement publiées** (elles sont conservées jour après jour dans une table d'historique) au réel final, une fois le mois fermé. Et pour qu'on ne puisse pas soupçonner une prévision d'avoir été refaite après coup, la comparaison prend toujours la **première** publication du jour visé, horodatage à l'appui.

## Les métriques : pourquoi le WAPE, et pourquoi pas seul

### Le WAPE : une erreur pesée en dollars

```text
WAPE = Σ |atterrissage prévu − total réel|  /  Σ total réel
```

On additionne toutes les erreurs en dollars, puis on divise une seule fois par le réel total. Un exemple avec deux équipes : A dépense 100 000 $ et la prévision rate de 5 000 $; B dépense 1 000 $ et la prévision rate de 500 $.

- MAPE, la moyenne des pourcentages : (5 % + 50 %) ÷ 2 = **27,5 %**. La petite équipe domine le jugement.
- WAPE : (5 000 + 500) ÷ 101 000 = **5,4 %**. L'erreur pèse ce qu'elle coûte.

Les autres candidats ont été écartés pour des raisons précises. Le **MAPE** explose quand le réel est proche de zéro et donne le même poids à une équipe de 1 000 $ qu'à une équipe de 100 000 $. Le **RMSE** est exprimé dans l'unité de chaque équipe, donc impossible à agréger entre des équipes de tailles différentes, et il punit au carré les grosses erreurs, ce qui donne une influence démesurée à un seul mois atypique. Pour un outil FinOps, la bonne question est : de combien de dollars me trompe-t-on ?

### Stratifier par jour du mois

Mélanger une prévision faite le 5 et une faite le 25 n'a pas de sens : le 25, l'atterrissage est déjà composé à plus de 80 % de réel. Toutes les erreurs sont donc calculées **par jour de contrôle**, et toutes les comparaisons se font **à jour égal** : c'est une comparaison appariée, sur exactement les mêmes cas, pour tous les modèles et pour la baseline.

### Le biais, en plus de l'erreur

Le WAPE dit de combien on se trompe, pas dans quel sens. J'ai donc mesuré aussi l'**erreur signée moyenne** : les champions sous-estiment de 2,4 % en moyenne, et 56 % des cas sont sous le réel. Pour un outil qui annonce des dépassements, c'est le mauvais sens : un jaune près du seuil peut en réalité être rouge. Sans cette deuxième métrique, je ne l'aurais pas vu.

## Le choix du champion, et le piège de la sélection

Chaque équipe a son profil, alors chaque équipe reçoit le modèle qui a le meilleur WAPE sur son propre backtest. C'est la même logique que le cadre *Many Model Forecasting* de Databricks. Mais choisir le meilleur parmi sept introduit un biais connu, et j'ai dû apprendre à le traiter.

**Le biais de sélection.** Si on choisit le meilleur de sept candidats sur une vingtaine de cas, puis qu'on annonce son score sur ces mêmes cas, on annonce un score optimiste : une partie de sa victoire est de la chance. C'est la malédiction du gagnant, l'équivalent statistique de régler un seuil d'alerte sur l'incident même qu'on veut détecter.

**La correction : une validation chronologique.** Le pipeline refait la sélection comme elle se serait passée dans le temps : champion choisi sur les mois *précédents*, noté sur le mois *suivant*, qu'il n'a jamais vu. C'est ce chiffre, hors échantillon, qui mesure vraiment la politique « un champion par équipe ». Il est comparé à la baseline sur exactement les mêmes mois.

**L'hystérésis contre le bruit.** Le champion en place n'est détrôné que si un autre modèle fait mieux d'au moins **2 points**. Sur quatre mois, un écart plus petit est dans le bruit : pour une équipe, ENSEMBLE fait 2,32 % contre 2,41 % pour ETS. Changer de modèle pour neuf centièmes de point rendrait la prévision instable sans la rendre meilleure. C'est exactement la logique d'un thermostat ou d'une règle d'autoscaling avec délai de refroidissement.

**Les replis.** 60 jours d'historique minimum avant de prévoir. Si un modèle échoue sur un cas, la baseline du même cas le remplace dans son score, ce qui le pénalise sans l'éliminer.

## Les résultats réels

Voici ce que donne le backtest sur nos données réelles, de juillet à octobre 2026 : 1 400 cas, tous admissibles, aucun échec.

[![WAPE selon le jour du mois : les champions retenus font 10,3 % le 5, 8,8 % le 10, 6,3 % le 15, 4,2 % le 20 et 1,9 % le 25, contre 12,1 %, 9,3 %, 7,9 %, 5,0 % et 2,1 % pour la règle de trois. Global : 6,3 % contre 7,3 %.](/assets/img/nostradabricks/wape-by-day-fr.svg)](/assets/img/nostradabricks/wape-by-day-fr.svg)

*WAPE toutes équipes confondues, pondéré en dollars. Cliquer pour agrandir.*

**L'hypothèse tient, modestement.** Les champions battent la règle de trois à chacun des cinq jours de contrôle, et 6,3 % contre 7,3 % au global. Un point. Une partie s'explique par notre plus grosse équipe, près de 40 % des coûts, dont la consommation est assez régulière pour que la règle de trois reste sa meilleure option. Sur d'autres équipes, l'écart est net : l'une passe de 22 % à 14 %, une autre de 6 % à 3 %.

**Aucun modèle seul ne bat la baseline.** Appliqués uniformément à toutes les équipes : `BASELINE` 7,3 %, `ENSEMBLE` 7,5 %, `THETA` 8,1 %, `ETS` 8,2 %, `LIGHTGBM` 8,4 %, `SEASONAL_NAIVE` 8,8 %, `PROPHET` 10,9 %. Le gain vient entièrement du **choix par équipe**. C'est le résultat le plus intéressant scientifiquement, et ce n'était pas celui que j'attendais.

Pourquoi garder Prophet s'il est dernier, et le plus coûteux à ajuster ? Parce que c'est le seul des sept qui connaît les jours fériés du Québec, et que la période des Fêtes n'a jamais été observée. Je le garde jusqu'à ce que décembre ait été mesuré, puis je le réévalue. Retirer un modèle est une décision qui se prend sur des données, pas sur une intuition.

[![WAPE global de chaque modèle appliqué à toutes les équipes : champion par équipe 6,3 %, BASELINE 7,3 %, ENSEMBLE 7,5 %, THETA 8,1 %, ETS 8,2 %, LIGHTGBM 8,4 %, SEASONAL_NAIVE 8,8 %, PROPHET 10,9 %.](/assets/img/nostradabricks/models-vs-baseline-fr.svg)](/assets/img/nostradabricks/models-vs-baseline-fr.svg)

*Données réelles agrégées, aucune équipe nommée. La ligne pointillée marque la règle de trois.*

**LightGBM ne gagne nulle part.** Champions : ETS pour six équipes, la moyenne saisonnière pour deux, la règle de trois pour deux. Avec une série par équipe et huit mois d'historique, un modèle d'apprentissage machine n'a pas assez d'exemples. C'est cohérent avec la compétition M4, où des méthodes statistiques simples et leurs combinaisons ont devancé les méthodes de ML pur. Moi, il a fallu que je le voie dans mes propres chiffres.

**L'erreur décroît avec le mois, comme prévu.** 10 % le 5, moins de 2 % le 25. Le dashboard affiche donc, à côté de chaque feu, l'erreur historique *pour ce jour du mois* : c'est une mesure empirique de l'incertitude, plus honnête qu'un intervalle théorique. Un rouge à 101 % le 3 ne pèse pas comme un rouge à 115 % le 20. L'instabilité du début de mois est bien réelle : pour notre plus grosse équipe, la règle de trois annonçait 57 % de la cible avec les données du 1er novembre, et 94 % avec celles du 3. Le 1er novembre était un dimanche : une moyenne calculée sur un seul jour de fin de semaine sous-estime tout le mois.

[![Graphique illustratif : l'atterrissage publié chaque jour pour une équipe fictive. La courbe du champion reste près du réel final de 106 %, alors que la règle de trois démarre à 81 % le 1er et oscille au rythme des fins de semaine avant de converger.](/assets/img/nostradabricks/convergence-fr.svg)](/assets/img/nostradabricks/convergence-fr.svg)

*Données simulées, équipe fictive. Le champion simulé connaît ici le vrai profil hebdomadaire, ce qui le rend plus stable qu'en réalité; le graphique illustre le mécanisme, pas une performance.*

**Un premier contrôle hors backtest.** Octobre est le premier mois fermé couvert par l'historique des prévisions réellement publiées. La prévision publiée avec les données du 26 était à 1,8 % du réel final toutes équipes confondues, celle du 28 à 0,7 %. C'est tard dans le mois, donc facile; novembre, publié chaque jour depuis le 1er, sera le vrai test.

### Ce que ces chiffres ne prouvent pas

Je tiens à cette section, parce que c'est elle qui sépare une démonstration d'une conclusion.

- **La taille d'échantillon est petite.** 1 400 cas, mais pas 1 400 observations indépendantes : les cinq prévisions d'un même mois pour une même équipe sont fortement corrélées. En pratique, c'est environ quatre observations indépendantes par équipe. L'écart d'un point est une **indication**, pas une démonstration.
- **Je n'ai pas fait de test de significativité.** Un test de Diebold-Mariano, qui compare deux séries d'erreurs de prévision, serait l'étape suivante. Avec quatre mois par équipe, sa puissance serait faible, et je préfère le dire que d'afficher une valeur p fragile.
- **Le score en échantillon est optimiste**, pour la raison expliquée plus haut. Le chiffre qui compte est celui de la validation chronologique.

### Trois cas réels

En novembre, une de nos équipes était au rouge dès les données du 1er, et sur chacun des 22 calculs du mois. Le pipeline annonçait un franchissement de la cible vers le 28, et le mois s'est déroulé comme prévu. L'information était là quatre semaines avant la facture. Pas un modèle plus malin : un avertissement assez tôt pour agir.

En septembre, une autre équipe a reçu une charge de travail transférée d'une équipe voisine. Avec une cible calculée en **moyenne**, son feu aurait viré au rouge à tort. Avec la **médiane** des trois derniers mois, il est resté jaune à 94 %. La médiane est un estimateur robuste : sur trois mois, il faut que deux mois soient atypiques pour la déplacer, alors qu'un seul suffit à tirer la moyenne. Quand la cible s'éloigne de plus de 40 % du dernier mois complet, le dashboard affiche « référence à revoir » plutôt que de se taire.

Le troisième cas concerne le dashboard lui-même. Mi-novembre, trois équipes dépassaient leur cible, alors que le compteur « Écart prévu » affichait une économie : c'est un écart **net**, et les économies des autres équipes compensaient les dépassements. Le chiffre était juste, mais il cachait l'information qui compte. J'ai remplacé le compteur des équipes au-dessus de leur cible par un tableau qui liste chaque dépassement, équipe par équipe, et le sous-titre de l'écart net dit maintenant ce qu'il additionne. Une agrégation peut être exacte et trompeuse à la fois.

## L'incertitude : ce que la fourchette veut dire, et ce qu'elle ne veut pas dire

Chaque modèle produit, jour par jour, une borne basse et une borne haute à 80 %. La fourchette mensuelle affichée est la **somme** de ces bornes quotidiennes. J'ai longtemps cru que ça donnait un intervalle à 80 % sur le total du mois. C'est faux.

La somme des quantiles n'est pas le quantile de la somme. Elle ne coïncide que si les erreurs de tous les jours vont parfaitement dans le même sens. Dans la réalité, les erreurs d'un jour à l'autre sont corrélées, mais pas parfaitement, et l'intervalle obtenu n'a pas de niveau de confiance défini. La bonne méthode, décrite par Hyndman et Athanasopoulos, consiste à **simuler** des trajectoires complètes du mois et à lire les quantiles de leurs totaux.

En attendant, trois décisions :

- le dashboard parle de **fourchette indicative**, et je ne dis plus jamais « 80 % » à l'oral;
- le feu est calculé sur la prévision centrale, pas sur la fourchette;
- la **couverture réelle** (la part des mois où le réel final est tombé dans la fourchette publiée) sera mesurée sur l'historique des prévisions publiées. C'est la seule façon de savoir ce que vaut la fourchette.

## Un audit : la méthode est-elle dans les standards ?

Avant de présenter, j'ai voulu savoir si j'avais réinventé une roue carrée. J'ai mené un audit méthodique : pour chaque choix du pilote, chercher ce que les fournisseurs cloud, Databricks, la FinOps Foundation et la littérature de prévision documentent **publiquement**. Je m'en tiens à ce qui est écrit dans leur documentation; je ne prétends rien savoir de leurs systèmes internes.

| Choix du pilote | Ce qui est documenté publiquement |
|:---|:---|
| Alerter sur l'atterrissage prévu, pas seulement sur la dépense réelle | AWS Budgets propose des alertes sur la dépense **prévue**; la FinOps Foundation recommande d'aviser quand la prévision menace le budget |
| Fourchette à 80 % | C'est le niveau de l'intervalle de prévision affiché par AWS Cost Explorer |
| WAPE comme métrique | Amazon Forecast calcule le WAPE sur chacune de ses fenêtres de backtest |
| Backtest à origine glissante, sans fuite | Pratique standard en évaluation de prévisions (Petropoulos et al.; Hewamalage et al.) |
| Prophet sur les tables système | C'est le modèle de la démo Databricks de prévision de la facturation |
| Plusieurs modèles en compétition, un champion par série | C'est le principe du cadre *Many Model Forecasting* de Databricks |
| ETS, Theta et combinaisons | Dans la compétition M4, la plupart des méthodes les plus précises combinaient des approches, surtout statistiques |
| LightGBM | La méthode gagnante de la compétition M5 repose sur LightGBM |
| Règle de trois comme repli | Le guide FinOps de Microsoft suggère de projeter manuellement au rythme quotidien ou mensuel quand la prévision est perturbée |
{: .table-wrap }

Deux constats m'ont rassuré, et un m'a rendu prudent. Rassuré : chaque brique du pilote correspond à une pratique documentée, et Azure Cost Management décrit sa propre prévision comme une régression linéaire sur série temporelle, ce qui situe la démarche au moins au niveau de l'outil natif. Rassuré encore : ni la démo Databricks de prévision de la facturation ni la documentation de la prévision native d'Azure ne décrivent de backtest ou de comparaison à une baseline. Mesurer sa propre erreur, par équipe, est là où le pilote apporte quelque chose, en reprenant la logique d'évaluation de *Many Model Forecasting*. Prudent : l'audit a aussi fait ressortir les limites que j'expose plus bas, à commencer par la fourchette et le biais de sélection. Un audit qui ne trouve que des confirmations n'est pas un audit.

## Ce que le pilote ne fait pas encore

- **Ce n'est pas la vraie facture.** Prix catalogue, consommation Databricks seulement, sans remises ni infrastructure Azure sous-jacente.
- **Les modèles sont univariés.** Ils constatent un changement, ils ne l'anticipent pas. En novembre, deux journées de dépense inhabituelle, environ le double de la normale, ont multiplié par cinq le dépassement annoncé d'une équipe en une semaine. Aucun modèle ne pouvait le voir venir sans qu'on lui dise qu'un projet démarrait.
- **Le pipeline de déploiement reste à vérifier.** La suite de tests passe sur la pile épinglée, mais le pipeline délègue au gabarit de déploiement partagé, et je n'ai pas encore confirmé que les tests y tournent à chaque livraison.
- **Moins d'un an d'historique.** Aucune saisonnalité annuelle ne peut être apprise, et aucune période des Fêtes n'a jamais été observée. Décembre sera un vrai test.
- **Un léger biais à la baisse**, mesuré mais pas encore corrigé.

## Mes forces, mes faiblesses

**Où je suis solide.** Tout ce qui relève de l'ingénierie : les contrôles de qualité bloquants, l'attribution par les tags, les garde-fous de publication, les tests, le déploiement par bundle, l'historique des prévisions publiées qui permet de vérifier après coup. Et, je crois, l'attitude : définir la mesure avant le modèle, garder la baseline dans l'épreuve, publier un chiffre seulement s'il est défendable. Ce réflexe vient directement de vingt-cinq ans de production.

**Où j'apprends encore.** Le machine learning lui-même. Je suis en transition vers la data science, et ce projet a été un terrain d'apprentissage autant qu'un livrable. Je me suis construit un vrai parcours pour maîtriser chaque pièce du pilote : les hypothèses de chaque modèle, la raison du WAPE plutôt que du MAPE, ce qu'est vraiment une fuite, pourquoi une somme de quantiles n'est pas un quantile. J'ai conçu et construit ce pilote avec l'aide d'un assistant de codage IA, et je le dis volontiers, parce que la façon dont on l'utilise fait toute la différence. Je ne lui ai pas délégué le projet : j'ai étudié mon cas, je l'ai questionné, j'ai contre-vérifié ses réponses dans le code, dans les données et dans la littérature, et j'ai gardé les décisions de méthode. Il a servi de tuteur, de relecteur critique et de partenaire pour l'audit de la méthode, dans un parcours en trois niveaux que je me suis donné (comprendre le système, suivre la donnée dans le code, défendre chaque choix), avec des questions de vérification à chaque étape. Utilisé comme ça, c'est un accélérateur d'apprentissage remarquable, et un relecteur qui ne laisse rien passer. Ce travail m'a fait découvrir des choses inconfortables : ma documentation contredisait le code à trois endroits, ma fourchette ne voulait pas dire ce que j'affirmais, et mon modèle préféré perdait partout.

**Ce que je ferais autrement.** Mesurer avant d'élargir. J'ai mis sept modèles en compétition avant d'avoir un tableau propre « champion contre règle de trois » sur des mois jamais vus. Pour un gain d'un point, la question « est-ce que ça vaut sept modèles ? » est légitime, et je n'avais pas la réponse chiffrée aussi tôt que j'aurais dû.

## La suite

Dans l'ordre : **mesurer, élargir, enrichir.**

1. **Mesurer** : erreur des prévisions réellement publiées et couverture réelle de la fourchette, mois fermé après mois fermé; fourchette par simulation de trajectoires; correction du biais à la baisse.
2. **Élargir** : un huitième candidat dans le même backtest, un modèle de fondation pour séries temporelles (Chronos, TimesFM) ou la fonction `ai_forecast` de Databricks; puis un LightGBM **global**, entraîné sur toutes les équipes à la fois, comme les méthodes gagnantes de la compétition M5. Avec dix séries, le gain n'est pas garanti, et c'est justement pour ça qu'on a un backtest.
3. **Enrichir** : laisser les équipes déclarer leurs changements à venir pour sortir du modèle univarié, et se rapprocher de la facture réelle, remises comprises.

## Ce que j'en retiens

La méthode n'a rien d'exotique, et c'est voulu. Les fournisseurs cloud alertent sur la dépense *prévue*, Databricks propose Prophet sur ses tables système, *Many Model Forecasting* choisit lui aussi un modèle par série, et la littérature répète depuis M4 que les méthodes statistiques simples tiennent tête au ML sur des séries courtes. Ce que Nostradabricks ajoute, c'est la mesure : une erreur par équipe et par jour du mois, une baseline dans la même épreuve, une sélection validée dans l'ordre du temps, et un pipeline qui préfère se taire plutôt que d'afficher un chiffre douteux.

La plus grande leçon pour moi n'est pas technique. Sans backtest, je n'aurais jamais su que, pour notre plus grosse équipe, la règle de trois suffit. Savoir quand un modèle sophistiqué n'est *pas* nécessaire, c'est aussi de la data science.

Et vous, comment validez-vous vos prévisions de coûts cloud ? Les commentaires sont ouverts.

## Sources

1. Databricks. *Billing forecast from system tables* (démo). [notebooks.databricks.com](https://notebooks.databricks.com/demos/uc-04-system-tables/01-billing-tables/02-forecast-billing-tables.html)
2. Databricks. *A Framework for Multi-Model Forecasting on Databricks*. [databricks.com](https://www.databricks.com/blog/framework-multi-model-forecasting-databricks)
3. Databricks. *ai_forecast function*. [docs.databricks.com](https://docs.databricks.com/en/sql/language-manual/functions/ai_forecast)
4. FinOps Foundation. *Forecasting capability*. [finops.org](https://www.finops.org/framework/capabilities/forecasting/)
5. Makridakis, S. et al. *The M4 Competition: results, findings, conclusion and way forward*. International Journal of Forecasting, 2018. [pure.unic.ac.cy](https://pure.unic.ac.cy/en/publications/the-m4-competition-results-findings-conclusion-and-way-forward/)
6. Petropoulos, F. et al. *Forecasting: theory and practice*. International Journal of Forecasting, 2022. [arxiv.org](https://arxiv.org/abs/2012.03854)
7. Hewamalage, H., Ackermann, K. et Bergmeir, C. *Forecast evaluation for data scientists: common pitfalls and best practices*. 2022. [arxiv.org](https://arxiv.org/abs/2203.10716)
8. Hyndman, R. J. et Athanasopoulos, G. *Forecasting: Principles and Practice*, section « Prediction intervals for aggregates ». [otexts.com](https://otexts.com/fpp2/aggregates.html)
9. AWS. *Evaluating predictor accuracy* (WAPE). [docs.aws.amazon.com](https://docs.aws.amazon.com/forecast/latest/dg/metrics.html)
10. AWS. *Forecasting with Cost Explorer*. [docs.aws.amazon.com](https://docs.aws.amazon.com/cost-management/latest/userguide/ce-forecast.html)
11. AWS. *Best practices for AWS Budgets*. [docs.aws.amazon.com](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-best-practices.html)
12. Microsoft. *Quickstart: Start using Cost Analysis*, section « Forecasting costs ». [learn.microsoft.com](https://learn.microsoft.com/azure/cost-management-billing/costs/quick-acm-cost-analysis)
13. Microsoft. *FinOps toolkit : Forecasting*. [learn.microsoft.com](https://learn.microsoft.com/cloud-computing/finops/framework/quantify/forecasting)
14. In, Y. et Jung, J.-Y. *Simple averaging of direct and recursive forecasts via partial pooling using machine learning* (méthode gagnante de M5 Accuracy). International Journal of Forecasting, 2022. [sciencedirect.com](https://www.sciencedirect.com/science/article/abs/pii/S0169207021001813)
