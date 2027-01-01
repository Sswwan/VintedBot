# Feuille de route de VintedBot

**Objectif de la première version** — Recevoir sur son téléphone une alerte
avec le prix et le lien d’une nouvelle annonce pertinente, même après une
coupure réseau temporaire.

## Point de départ

- [x] Lire une page publique Vinted France avec Chromium.
- [x] Surveiller une URL à intervalle configurable, avec un premier relevé silencieux.
- [x] Retenir les identifiants par URL dans SQLite et reprendre après redémarrage.
- [x] Afficher les résultats en console. Le filtre de prix existe dans la démo.

Une nouveauté est un identifiant jamais vu pour cette URL. Le bot peut
manquer une annonce sortie de la page entre deux relevés. Une erreur de
lecture arrête actuellement la boucle. C’est le premier risque à traiter.

## Première version proposée

Chaque ligne correspond à une tâche indépendante à demander par son identifiant.
Les fichiers cités complètent les interfaces de `contracts.py` et les tests associés.

| Tâche | Travail et fichiers principaux | Dépend de | Critère de validation |
|---|---|---|---|
| A1 · Reprise réseau | Distinguer les erreurs temporaires dans `modules/vinted.py`. Gérer les délais dans `orchestrator.py`. | Socle | Deux délais dépassés puis un succès donnent une seule alerte. Respecter Retry-After sur 429 et suspendre sur 403 avec un diagnostic. |
| A2 · Lien de l’annonce | Ajouter une URL facultative à `Listing`, la lire dans `modules/vinted.py` et l’afficher dans `modules/console.py`. | Socle | Un lien ouvre la fiche du bon identifiant. Les annonces fictives sans URL restent valides. |
| A3 · Alerte mobile | Ajouter un seul `Notifier` dans `modules/discord.py` et le sélectionner dans `watch.py`. Discord est proposé, Telegram reste une option. | A2 | Sur un canal de test, recevoir titre, prix et lien une seule fois après deux relevés identiques suivant la première détection. Garder le secret hors du dépôt et des journaux. |
| A4 · Envoi différé | Enregistrer les alertes en attente dans SQLite avant de confirmer leur traitement. Isoler l’envoi dans un module dédié. | A3 | Couper le canal, redémarrer puis rétablir le canal. Livrer les alertes en attente même si les annonces ont quitté la page. Documenter le risque de répétition si la confirmation se perd. |
| A5 · Prix maximal | Brancher `modules/price.py` dans `watch.py` avec un plafond facultatif par recherche. | Socle | Pour 20 €, accepter 20 € et écarter 20,01 €. Sans plafond, conserver le comportement actuel. |

**Validation de la version** — Exécuter les tests hors ligne à chaque changement.
Puis surveiller une recherche triée par date décroissante pendant 24 h avec
un redémarrage planifié. Relever les erreurs, les identifiants détectés,
les alertes confirmées et les doublons. Vérifier la première alerte réelle
sur le téléphone. Si aucune nouveauté ne paraît, laisser ce contrôle ouvert.

## Après la première version

- [ ] **B1 · Recherches multiples** — Configurer URL, intervalle et plafond par recherche. Une recherche suspendue doit laisser les autres progresser. Décider si une même annonce sur deux URL mérite une ou deux alertes.
- [ ] **B2 · Filtres supplémentaires** — Ajouter des règles par mots inclus ou exclus, puis marque et taille si les données sont disponibles. Tester chaque règle isolément et en combinaison.
- [ ] **B3 · Hébergement continu** — Prévoir un volume SQLite persistant, des journaux limités en taille et un état du dernier relevé réussi par recherche. Vérifier la reprise après redémarrage de l’hôte.

## Méthode de travail

Pour chaque tâche, lire le contrat utile, le module concerné et son test.
Modifier le câblage uniquement si nécessaire. Cocher la tâche après validation
et joindre le lien du commit. Voir les [consignes du dépôt](AGENTS.md).
