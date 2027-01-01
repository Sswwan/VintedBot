# VintedBot

[Feuille de route et priorités](ROADMAP.md)

Squelette modulaire en Python 3.10+.
Sans argument, la démo utilise des annonces fictives et des prix en centimes d’euro.

```sh
python3 demo.py
python3 -m unittest discover -s tests
```

## Un cycle de surveillance

`orchestrator.py` demande les annonces à Source, applique chaque Rule,
puis appelle Notifier pour chaque annonce retenue. Une erreur interrompt
le cycle. En mode surveillance, Monitor conserve les identifiants dans SQLite.

| Besoin | Interface dans contracts.py | Exemple |
|---|---|---|
| Filtrer le titre, la marque et la taille | Rule | modules/filters.py |
| Gérer les recherches | Editor | modules/editor.py |
| Tableau local en lecture seule | snapshot | modules/dashboard.py et modules/dashboard.html |
| État local et verrou de processus | Status | modules/status.py |
| Prévisualiser les filtres | DiagnosticRule | modules/preview.py |
| Charger des recherches nommées | Search | modules/config.py |
| Dédupliquer les alertes entre recherches | Notifier | modules/dedup.py |
| Surveiller les nouveaux identifiants | Source | modules/monitor.py |
| Lire une recherche Vinted France | Source | modules/vinted.py |
| Collecter les annonces | Source | modules/catalog.py |
| Détecter un nouveau prix minimal | Source | modules/monitor.py |
| Filtrer par prix | Rule | modules/price.py |
| Conserver les alertes Discord | Notifier | modules/outbox.py |
| Alerter sur Discord | Notifier | modules/discord.py |
| Envoyer une alerte | Notifier | modules/console.py |

Seul `demo.py` choisit les implémentations. Pour ajouter un filtre de marque,
créer `modules/brand.py` avec une méthode `accepts`, tester ce filtre seul
puis l’ajouter au tuple des règles dans la démo. Si la marque manque dans
Listing, étendre ce contrat et vérifier les producteurs d’annonces.

## Recherche Vinted France

Installer les dépendances avant les tests ou la lecture en ligne.

```sh
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

Par défaut, Playwright ouvre une session Chromium temporaire sans compte
et la ferme après lecture. Le module utilise le binaire chromium du PATH
si disponible, sinon celui de Playwright. La vérification TLS reste active.
Une vérification interactive ou un refus HTTP interrompt la lecture.
Le mode HTTP simple reste accessible via `VintedSource(url, browser=False)`.
La démo fictive et la lecture HTML fonctionnent sans Playwright.

```sh
python3 demo.py 'https://www.vinted.fr/catalog?search_text=veste'
python3 demo.py --html recherche.html
```

La console affiche le titre, le prix et le lien direct de la fiche. Si le lien
est absent, externe ou associé à un autre identifiant, l’annonce reste
visible sans lien (`Listing.url` vaut alors `None`).

Copier l’URL complète du catalogue HTTPS entre guillemets. La source conserve
les filtres et lit uniquement la page demandée. Aucun plafond supplémentaire
ne s’applique. Le prix exclut la protection acheteur et le port.

`VintedSource(url).fetch()` renvoie une liste de Listing. Une liste vide
indique une recherche réussie sans résultat. Une erreur HTTP (403, 429…)
ou un format non reconnu déclenche VintedError sans nouvelle tentative.
La lecture dépend des données Next.js intégrées au HTML public. Pour tester
hors ligne, utiliser le HTML source UTF-8 d’une page de résultats contenant
ces données. Ne pas publier de page enregistrée avec des données personnelles.

## Surveillance

Après installation de Playwright, lancer depuis la racine du projet.

```sh
python3 -u watch.py 'https://www.vinted.fr/catalog?search_text=veste&order=newest_first' --interval 60
```

Le premier relevé réussi initialise la référence sans alerte, même si elle
est vide. Ensuite, seuls les identifiants jamais vus pour cette URL sont
affichés par défaut sur la sortie standard. Les compteurs vont sur la sortie d’erreur.
Par défaut, un changement de prix ou une réapparition ne déclenche aucune alerte.

- Pause de 60 secondes par défaut après chaque relevé. Arrêt avec Ctrl+C.
- Pour un essai limité, ajouter `--cycles 3` (premier relevé compris).
- `--db vinted.sqlite3` désigne le fichier local par défaut. Réutiliser le
  même fichier et la même URL sans fragment pour reprendre après redémarrage.
  Les URL et identifiants restent dans le fichier sans expiration.
- Une erreur permanente interrompt la boucle. Relancer avec la même base pour reprendre.
  Une alerte interrompue entre l’envoi et la validation SQLite peut être répétée.

Seule la page demandée est surveillée. Privilégier la première page triée
par date décroissante. Une annonce apparue puis disparue entre deux relevés
peut être manquée. Une ancienne annonce jamais observée peut être signalée.

### Reprise réseau (A1)

En surveillance, une erreur temporaire de connexion, un délai dépassé ou
un statut HTTP 408, 429, 500, 502, 503 ou 504 déclenche une nouvelle lecture.
La pause commence à l’intervalle choisi puis double jusqu’à 300 secondes,
sans jamais descendre sous l’intervalle configuré ou un délai Retry-After
valide (secondes ou date HTTP). Un succès réinitialise la pause.
Seuls les relevés réussis comptent pour `--cycles`. Les tentatives peuvent
donc continuer indéfiniment jusqu’à Ctrl+C. Un 403 suspend la surveillance
avec un diagnostic. Vérifier l’accès puis relancer avec la même base.
La lecture ponctuelle avec `demo.py` conserve une seule tentative.

## Alertes Discord (A3)

Dans les paramètres d’un salon texte Discord, ouvrir Intégrations puis
Webhooks. Créer un webhook et copier son URL. Dans Bash, saisir les commandes
suivantes en collant l’URL quand la première commande le demande.

```bash
read -rsp 'Webhook Discord : ' DISCORD_WEBHOOK_URL
echo
export DISCORD_WEBHOOK_URL
python3 -u watch.py 'https://www.vinted.fr/catalog?search_text=veste&order=newest_first' --discord
unset DISCORD_WEBHOOK_URL
```

Garder cette URL secrète. Le programme lit la variable d’environnement,
sans charger de fichier .env. Sans `--discord`, les alertes restent en console.
Le premier relevé d’une nouvelle recherche reste silencieux. Le salon reçoit
ensuite une carte par nouveauté avec son prix et son titre cliquable si
le lien est disponible. Les mentions sont désactivées.

### Envoi différé (A4)

Avec `--discord`, SQLite enregistre l’alerte et son identifiant vu dans
la même transaction. Aucun réglage supplémentaire n’est nécessaire.
La file conserve le titre, le prix et le lien observés, sans jeton Discord.

En cas d’échec, la surveillance continue. Les alertes attendent dans l’ordre
d’arrivée jusqu’à confirmation. Les erreurs temporaires sont réessayées au
prochain traitement. Les rejets et suspensions sont détaillés dans la section C2.

Pour reprendre après redémarrage, utiliser le même fichier SQLite, la même
URL de recherche et le même identifiant de webhook. La file est traitée avant
la première lecture, même si les articles ont disparu. Lancer un seul
expéditeur par file. Si Discord accepte une alerte puis que sa confirmation
ou la suppression locale échoue, un doublon reste possible.

### Prix maximal (A5)

```sh
python3 watch.py 'https://www.vinted.fr/catalog?search_text=veste&order=newest_first' --max-price 20
```

Le plafond en euros inclut 20 € et exclut 20,01 € dans cet exemple.
Le prix ne comprend ni le port ni la protection acheteur. Les formats
`19,99` et `19.99` sont équivalents. Sans cette option, aucun plafond local
ne s'applique. Ajouter `--discord` pour filtrer avant la mise en file.

Par défaut, le filtre s’applique à la première détection. Modifier le plafond ne rejoue
pas les annonces déjà vues et ne supprime pas les alertes déjà en file.

## Recherches multiples (B1)

Copier le [fichier d’exemple](searches.example.json), adapter les recherches
puis lancer la surveillance.

```sh
cp searches.example.json searches.json
python3 -u watch.py --config searches.json
```

Ajouter `--discord` pour utiliser le webhook configuré ou `--cycles 2` pour
deux relevés réussis par recherche. Utiliser une base SQLite sur disque.
L’appel historique avec une seule URL reste disponible.

| Champ JSON | Valeur |
|---|---|
| name | Nom unique utilisé dans les journaux |
| url | URL de catalogue Vinted France unique, fragment ignoré |
| interval | Pause entière en secondes après lecture, 60 par défaut |
| max_price | Plafond inclus en euros, par exemple 20.50 ou "20,50". Facultatif |

Le fichier entier est validé avant la première requête. En mode fichier,
les options globales `--interval` et `--max-price` sont désactivées.
Chaque recherche utilise son propre thread et peut lancer un Chromium
simultanément aux autres. Adapter le nombre de recherches à la mémoire
disponible. Un 403 suspend uniquement la recherche concernée. Relancer
le programme après vérification de l’accès pour la réactiver.

L’historique et les files restent séparés par URL. En mode fichier, le
premier filtre qui accepte une nouveauté réserve son identifiant dans
SQLite pour la destination (console ou identifiant du webhook). Une autre
recherche peut donc signaler une annonce rejetée par le premier filtre.
La réservation survit au redémarrage. Si une alerte est encore en attente,
conserver sa recherche d’origine dans le fichier pour permettre sa livraison.
Les alertes de l’ancien mode mono-URL ne sont pas importées dans ce registre.

## Filtres facultatifs (B2)

```sh
python3 watch.py 'https://www.vinted.fr/catalog?search_text=veste' --include veste --include doudoune --exclude lot --brand Nike --size M --size L --max-price 25
```

En mode fichier, ajouter les listes à chaque recherche comme dans
[searches.example.json](searches.example.json). Les quatre champs sont
facultatifs. Une liste vide désactive le filtre correspondant.

| JSON | Option répétable | Condition |
|---|---|---|
| include | --include | Le titre contient au moins un mot ou groupe de mots indiqué. |
| exclude | --exclude | Toute correspondance dans le titre est éliminatoire, même en cas d’inclusion. |
| brands | --brand | La marque correspond à une des valeurs. |
| sizes | --size | La taille correspond à un libellé complet, par exemple "L" ou "EU 32". |

Les critères se cumulent avec le plafond avant déduplication et envoi.
La casse est ignorée et les accents sont conservés. Dans les titres, la
ponctuation sépare les mots. « Air Max » reconnaît « Air-Max », « air »
ne reconnaît pas « paire ». Les tailles numériques sont aussi des chaînes.
Une marque ou taille absente du libellé Vinted échoue seulement si ce
critère est actif. Les règles s’appliquent aux nouvelles détections.

## Suivi et hébergement (B3)

`python3 watch.py --status --db vinted.sqlite3` lit le dernier état enregistré
sans ouvrir Chromium ni contacter Discord. Pour chaque recherche, contrôler
le dernier succès, la prochaine tentative prévue en UTC et le nombre
d’alertes en attente, tous webhooks confondus. En mode URL seule, le nom
affiché est « Recherche unique ». Préférer les recherches nommées.

« FILE BLOQUÉE » indique un envoi refusé ou non confirmé. Vérifier le salon
et le webhook. Le signal disparaît après vidage de la file concernée.
Un instantané peut être ancien, notamment après un arrêt brutal ou le retrait
d’une recherche. Vérifier aussi le processus et les journaux.

### Docker Compose sur un hôte Linux

Prérequis : Docker Engine avec démarrage au boot et Compose v2.
Utiliser un dossier privé. Préparer `searches.json` à partir de l’exemple
et enregistrer uniquement l’URL du webhook dans `webhook.txt`. Sous Linux,
le fichier monté doit être lisible par l’utilisateur pwuser du conteneur.
Ne jamais le publier. Les deux fichiers sont exclus de Git et de l’image.

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail 50 bot
docker compose exec bot python watch.py --status --db /data/vinted.sqlite3
```

Le volume local `state` conserve SQLite et son verrou. Une nouvelle
installation démarre avec un historique vide. Conserver le même projet
Compose et le même volume. Éviter `docker compose down -v`, qui supprime
les données. Le pilote local limite les journaux à trois fichiers de 5 Mo.
Un seul processus de surveillance peut ouvrir la même base à la fois.

Docker redémarre le service après un arrêt imprévu ou un redémarrage de
l’hôte, sauf arrêt manuel. Quand la commande s’arrête avec le code 2
(configuration invalide ou toutes les recherches suspendues), le conteneur
reste en pause pour éviter une boucle de requêtes. Après correction,
relancer avec `docker compose up -d --force-recreate`. Pour arrêter
volontairement le service, utiliser `docker compose stop`.

Pour valider sur l’hôte cible, noter le dernier succès et le nombre
d’alertes en attente, puis comparer ces valeurs après un redémarrage
planifié de l’hôte. Vérifier qu’un seul bot tourne et que l’historique
est repris. Terminer les contrôles V1 et V2 de la feuille de route.

## Prévisualisation des filtres (C1)

```sh
python3 watch.py --preview 'https://www.vinted.fr/catalog?search_text=veste' --include veste --exclude lot --max-price 25
python3 watch.py --preview --config searches.example.json
```

La commande lit une page par recherche puis quitte. Elle affiche les totaux
et jusqu’à trois exemples par groupe. Les motifs de rejet peuvent se cumuler.
Une exclusion prime sur une inclusion. Les données manquantes sont signalées
quand le filtre correspondant est actif.

Aucun accès SQLite ni envoi Discord, même avec `--discord`. Les annonces
déjà connues peuvent apparaître. En cas d’échec, les autres recherches sont
traitées puis la commande signale un aperçu incomplet. Les options de
planification et `--status` sont incompatibles avec `--preview`.

## Incidents Discord (C2)

- **429** — Toutes les recherches du webhook attendent au moins le plus long
  délai indiqué par `Retry-After` et `retry_after` (60 secondes par défaut).
  La reprise intervient au premier traitement de la file après cette échéance,
  même après redémarrage.
- **400, 413, 422** — Le message est isolé dans SQLite. Le suivant peut partir.
- **401, 403, 404, 410** — La destination est suspendue et conserve les alertes.
  La collecte continue. Les autres destinations restent indépendantes.
- Une panne réseau ou une erreur serveur conserve le message en tête de file.

```sh
python3 watch.py --status
python3 watch.py --retry 12
python3 watch.py --resume-discord
```

Remplacer 12 par le numéro de l’échec indiqué par `--status`, après correction
de la cause. La relance replace uniquement cette alerte en file avec ses données
initiales. Pour une suspension, corriger la configuration du webhook puis lancer
`--resume-discord` avec le même identifiant de webhook. Si le jeton a changé,
redémarrer aussi le processus avec le nouveau secret. Les messages ne sont pas
transférés vers un autre webhook. Ces commandes ne forcent aucun envoi immédiat
et ne raccourcissent pas une limitation de débit.

Utiliser le même `--db` que la surveillance. Sous Compose, par exemple,
`docker compose exec bot python watch.py --db /data/vinted.sqlite3 --retry 12`.

## Baisses de prix (C3)

```sh
python3 watch.py 'https://www.vinted.fr/catalog?search_text=veste' --price-drops --max-price 25
```

Ajouter `--discord` pour recevoir les baisses sur Discord. En mode fichier,
activer `"price_drops": true` dans chaque recherche concernée. Par défaut,
seules les nouveautés sont signalées.

Le premier relevé établit une référence silencieuse. Pour une annonce
déjà connue sans historique de prix, la première observation avec l’option
activée fixe son prix de référence. Les nouvelles annonces restent signalées
normalement. Chaque nouveau minimum observé est enregistré dans SQLite avant
filtrage, même au-dessus du plafond. L’alerte affiche le minimum précédent,
le nouveau prix et la réduction si tous les filtres sont satisfaits.

Avec un plafond de 25 €, la séquence 30 → 24 → 27 → 24 € donne une seule
alerte à 24 €. La remontée ne réinitialise pas le minimum. En mode fichier,
une même baisse au même prix est dédupliquée par destination.

Seules les annonces encore visibles ou réapparues sur la page surveillée
peuvent être comparées. Pour suivre les articles au-dessus du budget,
appliquer le plafond dans le bot et éviter un plafond dans l’URL Vinted.
La prévisualisation ignore l’historique des prix.

## Cartes Discord enrichies (C4)

Avec `--discord`, les nouvelles alertes incluent automatiquement la photo
principale (ou la miniature si nécessaire), la marque, la taille et le nom de
la recherche. En mode URL seule, le pied de carte indique « Recherche unique ».
Le titre reste cliquable si le lien est disponible. Les baisses conservent
l’ancien prix, le nouveau prix et la réduction.

Les champs absents sont omis. SQLite conserve les valeurs au moment de la
détection, y compris après un rejet et une relance. Les anciennes alertes
restent compatibles. Seule l’URL de la photo est conservée. L’affichage dépend
de sa disponibilité lors de la lecture par Discord.

## Tableau de bord local (D1)

Dans un deuxième terminal, lancer la commande avec la même base que la surveillance.

```sh
python3 watch.py --dashboard --db vinted.sqlite3
```

Ouvrir http://127.0.0.1:8765/ sur cette machine. Utiliser `--port 9000` pour
changer le port. Le serveur écoute uniquement sur la boucle locale et ne
demande aucun mot de passe. Tout utilisateur de cette machine pouvant
accéder à ce port peut voir les noms de recherches. Ne pas mettre de secret
dans ces noms. Le serveur ne publie ni les URL de recherche ni les jetons.

Le tableau consulte SQLite en lecture seule toutes les 15 secondes.
Les compteurs couvrent toutes les recherches enregistrées, même sous
l’onglet « À vérifier ». Cet onglet regroupe les retards, suspensions,
limitations, files bloquées et messages rejetés. Une recherche est en retard
si son prochain relevé prévu est dépassé. Un tiret indique une date absente.
Les états historiques ne garantissent pas que le bot tourne actuellement.

Le serveur est indépendant de la surveillance. Ctrl+C dans son terminal
ferme uniquement le tableau. Docker Compose ne publie aucun port par défaut.

## Gestion locale des recherches (D2)

Arrêter la surveillance qui utilise la même base avant de lancer ce mode.
Il regroupe la surveillance et le tableau dans un seul processus.

```sh
python3 watch.py --manage searches.json
```

Ouvrir http://127.0.0.1:8765/gestion. Ajouter `--discord` au lancement pour
activer les envois, sinon les notifications vont dans le terminal. Les
recherches existantes non suspendues démarrent immédiatement. Si le fichier
n’existe pas, le premier enregistrement le crée.

1. Ouvrir **Nouvelle recherche** ou **Modifier**. Saisir une valeur par ligne
   pour les mots-clés, marques et tailles.
2. **Tester les filtres** lit une page Vinted sans enregistrer le brouillon
   ni envoyer ses résultats. La surveillance active continue.
3. **Enregistrer** valide toutes les recherches et remplace le JSON de façon
   atomique. Une saisie incorrecte ou une version périmée est refusée.
4. **Suspendre** laisse le relevé en cours se terminer et conserve la file.
   **Reprendre** réactive la recherche. La pause persiste avec `"paused": true`.

Renommer conserve l’historique lié à l’URL. Changer d’URL utilise un historique
distinct et laisse les éventuelles alertes de l’ancienne URL dans sa file.
Pendant la gestion, modifier le fichier uniquement via le tableau. Le mode
`--config` classique lit les pauses au démarrage sans rechargement à chaud.

Le serveur reste sur la boucle locale. Il contrôle l’origine et le jeton des
formulaires, sans authentification par utilisateur. Réserver ce mode à une
machine de confiance. Ne pas exposer le port publiquement. Le fichier et son
dossier doivent être accessibles en écriture. Le montage Compose par défaut
est en lecture seule. Ctrl+C arrête le tableau et les recherches de ce mode.
