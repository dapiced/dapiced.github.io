---
layout: portfolio
title: "Nostradabricks : prévoir la facture Databricks de fin de mois, équipe par équipe"
date: 2026-12-08 20:00:00 -0500
lang: fr
tags: [machine-learning, forecasting, time-series, mlops, finops, databricks, hackathon]
description: >-
  Un pilote présenté dans un hackathon interne : une prévision quotidienne des coûts
  Databricks de fin de mois pour une dizaine d'équipes, bâtie sur les tables système.
  Sept modèles en compétition, un backtest de 1 400 cas sans fuite, des feux de couleur
  et des limites assumées. Résultat honnête : 6,3 % de WAPE contre 7,3 % pour la règle de trois.
translation_url: /portfolio/nostradabricks-databricks-cost-forecast/
translation_label: "🇬🇧 Read this article in English"
---

Sur une plateforme Databricks partagée, l'alerte de budget sonne quand l'argent est déjà dépensé. **Nostradabricks** répond plus tôt à trois questions qu'un gestionnaire se pose chaque mois : où mon équipe va-t-elle terminer le mois, est-ce au-dessus de ma cible, et si oui, quand vais-je la franchir ?

Ce dossier résume le projet. Le récit complet, avec le protocole, les métriques, l'audit et les sources, se trouve dans le billet [Nostradabricks : un projet pour prévoir la facture Databricks de fin de mois avec sept modèles et un backtest honnête](/blog/2026/12/nostradabricks-prevoir-la-facture-databricks-de-fin-de-mois/).

## Ce que j'ai construit

- Une prévision quotidienne par équipe, à partir des tables système `billing` et `usage` : **atterrissage = réel à date + prévision des jours restants**, comparé à une cible (budget officiel, sinon médiane des trois derniers mois complets);
- Un feu par équipe : vert, jaune, rouge, et **blanc** quand les données sont insuffisantes ou douteuses. Mieux vaut un feu blanc qu'un faux rouge;
- **Sept modèles en compétition**, de la simple règle de trois à LightGBM, en passant par ETS, Theta, Prophet, un saisonnier naïf et un ensemble, avec un champion choisi par équipe;
- Une industrialisation complète : Databricks Asset Bundle, pipeline CI/CD, wheel Python versionné, job quotidien en quatre tâches, contrôles de qualité bloquants, 191 tests et un dashboard dont la définition vit dans Git.

## La rigueur avant le modèle

Je viens de l'infrastructure et j'apprends encore le ML. J'ai donc traité la prévision comme une expérience : mesure définie avant le modèle, baseline dans la même épreuve, chiffres publiés tels quels.

- **Backtest à origine glissante** : jours 5, 10, 15, 20 et 25 du mois, sur 4 mois, 10 équipes et 7 modèles, soit 1 400 cas;
- **Contrôle de la fuite temporelle** : un test unitaire, puis une sonde qui multiplie les données futures par 1 000. Les 140 prévisions sont restées identiques;
- **WAPE** pondéré en dollars plutôt que MAPE, accompagné du biais signé et d'une stratification par jour du mois;
- **Choix du champion** avec une hystérésis de 2 points et une validation chronologique, pour limiter le biais de sélection.

## Les résultats, tels quels

[![WAPE selon le jour du mois : les champions retenus font 10,3 % le 5, 8,8 % le 10, 6,3 % le 15, 4,2 % le 20 et 1,9 % le 25, contre 12,1 %, 9,3 %, 7,9 %, 5,0 % et 2,1 % pour la règle de trois. Global : 6,3 % contre 7,3 %.](/assets/img/nostradabricks/wape-by-day-fr.svg)](/assets/img/nostradabricks/wape-by-day-fr.svg)

| Approche | WAPE global |
| --- | ---: |
| Champion par équipe | **6,3 %** |
| Règle de trois (baseline) | 7,3 % |
| Meilleur modèle unique appliqué partout (ensemble) | 7,5 % |
| Prophet appliqué partout | 10,9 % |
{: .table-wrap }

Le gain est d'un point de WAPE, et il vient du choix d'un modèle par équipe, pas d'un modèle miracle. Appliqué uniformément, aucun des six autres modèles ne bat la règle de trois. Le biais global est de -2,4 % : la prévision sous-estime légèrement. Un premier contrôle hors backtest, sur les prévisions réellement publiées en octobre, montre un écart de 1,8 % avec le réel final le 26 et de 0,7 % le 28. C'est tard dans le mois, donc facile : novembre sera le vrai test.

## Les limites assumées

C'est un pilote. Quatre mois d'historique, c'est court; la fourchette affichée est indicative, pas un intervalle de confiance calibré; et le début de mois reste instable. Le 1er novembre tombait un dimanche, et la règle de trois annonçait 57 % de la cible pour notre plus grosse équipe, puis 94 % deux jours plus tard. Le dashboard affiche donc, à côté de chaque feu, l'erreur historique pour ce jour du mois.

## Ce que j'en retiens

**Un modèle simple bien mesuré vaut mieux qu'un modèle sophistiqué mal évalué.** La partie la plus utile du projet n'est pas le meilleur modèle : c'est le protocole qui permet de dire, chiffres à l'appui, quand un modèle mérite d'être cru.
