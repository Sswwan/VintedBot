# VintedBot · Feuille de route

**Priorité — finaliser les validations V1, V2 et V3.**

**État de la version** — Les modules A1 à B3 sont codés. Sur la [révision B3](https://github.com/Sswwan/VintedBot/commit/e1791c69cb02a1688a2ba68199e190ac77a2edac), les 47 tests automatisés passent et la configuration Docker Compose est valide. La validation en exploitation reste ouverte.

## 1. Fonctionnalités disponibles

Une page de catalogue est lue par recherche. Le premier relevé établit une référence silencieuse. Une annonce apparue puis disparue entre deux relevés peut être manquée.

| Livraison | Fonctionnement vérifié | Limite connue |
|---|---|---|
| [A1 · Reprise réseau](https://github.com/Sswwan/VintedBot/commit/07d7aed84b73dcb27578ab27d21c6d43b4596310) | Deux délais dépassés provoqués, puis 96 annonces lues sur Vinted. Tests locaux des réponses 429 et 403. | Un refus 403 arrête la surveillance et nécessite une relance manuelle. |
| [A2 · Liens](https://github.com/Sswwan/VintedBot/commit/e6caa753013a63a7b6465d8ec48219bd33fa08ac) | 96 liens comparés au catalogue et une fiche ouverte. | Une annonce sans lien valide reste visible sans lien. |
| [A3 · Discord](https://github.com/Sswwan/VintedBot/commit/fda04c38d889c84e3c9a7ab89d0d4a717cc0a086) | Un seul envoi simulé pour une annonce revue deux fois. | Réception réelle à vérifier en V1. |
| [A4 · File SQLite](https://github.com/Sswwan/VintedBot/commit/47944dd583ecefac6f5903cf149084ed4d67e0a9) | Après une panne Discord simulée et un redémarrage, une annonce disparue est livrée. | Une confirmation perdue peut entraîner un doublon. |
| [A5 · Prix maximal](https://github.com/Sswwan/VintedBot/commit/cef7f3d7ae3350114d71fb3717886212e4eca65f) | À 20 € de plafond, 20 € passe et 20,01 € est rejeté. Sans plafond, les deux passent. | Le prix hors frais est évalué à la première détection. Par défaut, les baisses ultérieures ne déclenchent aucune alerte. |
| [B1 · Recherches multiples](https://github.com/Sswwan/VintedBot/commit/78761ffaa225cd6abbce21effb5b5a15e80b39b0) | B1.1 configuration JSON, B1.2 intervalles indépendants, B1.3 déduplication par destination. Deux recherches réelles ont repris après redémarrage. | Les chevauchements et refus HTTP ont été testés par simulation. |
| [B2 · Filtres](https://github.com/Sswwan/VintedBot/commit/5e327e8443c31a4e20865516ea260d9d9a89dc58) | B2.1 mots-clés et exclusions, B2.2 marque et taille. Sur 96 annonces réelles, 91 marques et 96 tailles lues. | Une donnée absente bloque la correspondance si son filtre est actif. |
| [B3 · Exploitation](https://github.com/Sswwan/VintedBot/commit/e1791c69cb02a1688a2ba68199e190ac77a2edac) | B3.1 suivi par recherche, B3.2 Docker Compose. Une seule livraison simulée après deux relances du conteneur. Verrou vérifié entre processus locaux. | Le redémarrage de l’hôte reste à vérifier. Le dernier état enregistré peut être ancien. |

## 2. Validation avant la première version stable

- [ ] **V1 · Réception Discord** — Configurer un salon de test selon le [guide Discord](README.md#alertes-discord-a3). Vérifier que le premier relevé reste silencieux. Pour une nouvelle annonce admissible, contrôler sur téléphone le titre, le prix et la fiche ouverte. Après deux relevés supplémentaires où elle reste visible, compter un seul message pour cet identifiant.
- [ ] **V2 · Surveillance pendant 24 h** — Après V1, surveiller une recherche triée par date décroissante. Redémarrer une fois avec la même URL, la même base et le même webhook. Consigner les périodes sans relevé, les erreurs, les identifiants détectés, les alertes reçues et les doublons. Vérifier que le redémarrage ne renvoie pas les annonces déjà traitées et que la file se vide après rétablissement du canal.
- [ ] **V3 · Redémarrage de l’hôte** — Après V2, suivre le [guide Docker](README.md#suivi-et-hébergement-b3). Sur l’hôte cible, comparer les états avant et après redémarrage. Vérifier la reprise automatique, le volume SQLite, le retour des relevés et la présence d’un seul expéditeur.

Pour chaque validation, consigner la révision, la durée, les résultats et les écarts sans publier de secret. Garder V1 ouverte si aucune nouvelle annonce admissible ne se présente. Ne déclarer la version stable qu’après V1 à V3 et résolution des pertes ou doublons inexpliqués.

## 3. Fonctionnalités proposées

L’ordre ci-dessous est une recommandation. C1 à C4 sont livrés. D1 et D2 sont livrés.

| Priorité | Tâche et dépendances | Critère de validation |
|---|---|---|
| ✅ | **C1 · Prévisualisation des filtres** · B1, B2 | Une commande affiche par recherche les annonces retenues, les motifs de rejet et les données manquantes. Tester une annonce au plafond et une exclusion prioritaire. Aucun envoi Discord ni modification de l’historique ou de la file. |
| ✅ | **C2 · Débloquer les envois Discord** · A4, B3.1 | Respecter le délai indiqué sur 429. Isoler un message invalide sans bloquer le suivant. Suspendre la destination si le webhook est révoqué. Afficher les échecs et permettre une relance ciblée après correction. |
| ✅ | **C3 · Alertes de baisse de prix** · A5, B1.3 | Sur option, suivre aussi les articles vus au-dessus du plafond. Pour 30 € → 24 € → 24 € avec un plafond de 25 €, envoyer une seule alerte avec ancien et nouveau prix, même après redémarrage. Conserver le mode actuel par défaut. |
| ✅ | **C4 · Cartes Discord enrichies** · A2, A3, A4, B2 | Ajouter photo, marque, taille et nom de recherche. Vérifier le rendu sans photo et la conservation des champs après reprise de la file, y compris pour les anciennes alertes. |
| ✅ | **D1 · Tableau de bord local** · B3.1, C2 | Afficher en lecture seule le dernier succès, les recherches en retard et les files bloquées. Vérifier qu’aucun secret n’est affiché et que le tableau reste local par défaut. |
| ✅ | **D2 · Gestion des recherches** · C1, D1 | Créer, tester, suspendre et modifier une recherche depuis le tableau. Une configuration invalide conserve la version active. Renommer une recherche ne réinitialise pas son historique. |

## 4. C1 livré · Prévisualisation

[Guide de lancement](README.md#prévisualisation-des-filtres-c1). C1.1 partage le diagnostic des règles avec la surveillance. C1.2 accepte une URL ou un fichier JSON sans accès SQLite ni Discord. C1.3 affiche les totaux et les exemples. Les 52 tests passent. Une page réelle relue hors ligne a donné 45 annonces retenues sur 96 avec « veste », exclusion « lot » et plafond de 25 €.

**C2 livré** — [Guide de reprise](README.md#incidents-discord-c2). Les 55 tests passent. Les réponses Discord sont simulées, y compris les délais partagés, les rejets isolés et la réactivation.

**C3 livré** — [Suivi des baisses](README.md#baisses-de-prix-c3). 60 tests passent. Baisses simulées avec reprise SQLite, filtres, recherches multiples et envoi Discord simulé.
**C4 livré** — [Cartes Discord](README.md#cartes-discord-enrichies-c4). 64 tests passent. 96 URL de photo extraites sur 96 annonces en ligne, une image téléchargée. Envoi simulé et migration SQLite testés. Le rendu en salon reste à vérifier en V1.
**D1 livré** — [Tableau local](README.md#tableau-de-bord-local-d1). 68 tests passent. Affichage Chromium vérifié à 375 et 1 250 pixels, avec deux recherches enregistrées. Les incidents et les secrets ont été testés sur des données fictives.
**D2 livré** — [Gestion locale](README.md#gestion-locale-des-recherches-d2). Formulaires testés dans Chromium avec une prévisualisation Vinted réelle. Conservation de l’historique et refus des saisies invalides vérifiés par tests automatisés.
## 5. Règles de livraison


Suivre les [consignes du dépôt](AGENTS.md). Conserver les interfaces `Source`, `Rule` et `Notifier` entre modules. Pour chaque tâche, exécuter les tests ciblés puis `python3 -m unittest discover -s tests`. Ajouter le lien du commit et distinguer les essais simulés des observations réelles.
