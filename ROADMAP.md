# VintedBot · Feuille de route

**A1 à A5 et B1 à B3 sont codés.** Les 47 tests automatisés passent. La première version reste à valider sur Discord et sur une durée de 24 h.

**Prochain test recommandé** — V1, réception sur téléphone.  
**Déploiement** — Valider V1 et V2 puis contrôler le redémarrage de l’hôte cible. Voir le [guide Docker](README.md#suivi-et-hébergement-b3).

## 1. Fonctionnalités disponibles

Le bot surveille une page de résultats Vinted France par recherche. Le premier relevé est silencieux. SQLite mémorise les identifiants par URL, y compris après redémarrage. Voir le [guide de lancement](README.md).

| Livraison | Fonctionnement vérifié | Limite connue |
|---|---|---|
| [A1 · Reprise réseau](https://github.com/Sswwan/VintedBot/commit/07d7aed84b73dcb27578ab27d21c6d43b4596310) | Deux délais dépassés provoqués, puis 96 annonces lues sur Vinted. Tests locaux des réponses 429 et 403. | Un refus 403 arrête la surveillance et nécessite une relance manuelle. |
| [A2 · Liens](https://github.com/Sswwan/VintedBot/commit/e6caa753013a63a7b6465d8ec48219bd33fa08ac) | 96 liens comparés au catalogue et une fiche ouverte. | Une annonce sans lien valide reste visible sans lien. |
| [A3 · Discord](https://github.com/Sswwan/VintedBot/commit/fda04c38d889c84e3c9a7ab89d0d4a717cc0a086) | Un seul envoi simulé pour une annonce revue deux fois. | Réception réelle à vérifier en V1. |
| [A4 · File SQLite](https://github.com/Sswwan/VintedBot/commit/47944dd583ecefac6f5903cf149084ed4d67e0a9) | Après une panne Discord simulée et un redémarrage, une annonce disparue est livrée. | Une confirmation perdue peut entraîner un doublon. Un rejet permanent bloque la file concernée. |
| [A5 · Prix maximal](https://github.com/Sswwan/VintedBot/commit/cef7f3d7ae3350114d71fb3717886212e4eca65f) | À 20 € de plafond, 20 € passe et 20,01 € est rejeté. Sans plafond, les deux passent. | Le prix hors frais est évalué à la première détection. Les baisses ultérieures ne déclenchent aucune alerte. |

## 2. Validation avant la première version stable

- [ ] **V1 · Réception Discord** — Configurer un salon de test selon le [guide Discord](README.md#alertes-discord-a3). Vérifier que le premier relevé reste silencieux. Pour une nouvelle annonce admissible, contrôler sur téléphone le titre, le prix et la fiche ouverte. Après deux relevés supplémentaires où elle reste visible, compter un seul message pour cet identifiant.
- [ ] **V2 · Surveillance pendant 24 h** — Après V1, surveiller une recherche triée par date décroissante. Redémarrer une fois avec la même URL, la même base et le même webhook. Consigner les périodes sans relevé, les erreurs, les identifiants détectés, les alertes reçues et les doublons. Vérifier que le redémarrage ne renvoie pas les annonces déjà traitées et que la file se vide après rétablissement du canal.

Pour clôturer V1 et V2, joindre un bilan sans secret avec la révision testée, la durée et les écarts observés. Laisser le contrôle ouvert si aucune nouveauté admissible n’apparaît ou si une perte ou un doublon reste inexpliqué. Une annonce disparue entre deux relevés peut échapper au bot.

## 3. Développements et priorités

Les identifiants B1 à B3 restent valables. Chaque sous-tâche peut être demandée séparément.

| Priorité et tâche | Dépend de | Travail et critère de fin |
|---|---|---|
| ✅ B1.1 Configuration | A5 | Charger plusieurs recherches nommées avec URL, intervalle et plafond facultatif. Rejeter une entrée invalide avant tout accès réseau. Conserver la commande actuelle pour une URL. |
| ✅ B1.2 Planification | B1.1 | Planifier chaque recherche indépendamment. Simuler deux intervalles distincts et vérifier qu’un 403 ou un délai de reprise sur l’une ne suspend pas l’autre. |
| ✅ B1.3 Historique et alertes | B1.2 | Tester deux recherches qui se recoupent, puis redémarrer. Vérifier les plafonds, la séparation des files et le nombre d’alertes par identifiant. |
| ✅ B2.1 Mots-clés | B1.1 | Ajouter des règles d’inclusion et d’exclusion par recherche. Tester les variantes de casse, les conflits et le cumul avec le prix maximal. |
| ✅ B2.2 Marque et taille | A2, B1.1 | Vérifier les champs disponibles sur Vinted avant d’étendre `Listing`. Tester les champs absents et les annonces sans filtre actif. |
| ✅ B3.1 Suivi des incidents | B1.2 | Afficher par recherche le dernier succès, la prochaine tentative et le nombre d’alertes en attente. Signaler une file bloquée sans exposer de secret. |
| B3.2 · Docker prêt, validation hôte en attente | V2, B1.3, B3.1 | Conserver SQLite sur un volume persistant, limiter la taille des journaux et tester un redémarrage de l’hôte sans lancer deux expéditeurs pour la même file. |

**B1 livré** — [Guide de configuration](README.md#recherches-multiples-b1). Une seule alerte par identifiant et par destination en mode fichier, après filtrage. Les essais de chevauchement et de refus HTTP sont simulés. Deux recherches Vinted réelles ont initialisé leurs historiques en parallèle.

**B2 livré** — [Guide des filtres](README.md#filtres-facultatifs-b2). Sur 96 annonces réelles, 91 marques et 96 tailles ont été lues.

**B3** — État observé sur deux recherches réelles. Deux relances du conteneur avec le même volume ont livré une alerte simulée une seule fois. Le verrou a été vérifié avec deux processus locaux. Le redémarrage de l’hôte et V1/V2 restent à valider.

## 4. Règles de livraison

Suivre les [consignes du dépôt](AGENTS.md). Conserver les interfaces `Source`, `Rule` et `Notifier` entre modules. Pour chaque tâche, exécuter les tests ciblés puis `python3 -m unittest discover -s tests`. Ajouter le lien du commit et distinguer les essais simulés des observations réelles.
