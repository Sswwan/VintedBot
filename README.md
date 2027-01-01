# VintedBot

Squelette modulaire en Python 3.10+.
Sans argument, la démo utilise des annonces fictives et des prix en centimes d’euro.

```sh
python3 demo.py
python3 -m unittest discover -s tests
```

## Un cycle de surveillance

`orchestrator.py` demande les annonces à Source, applique chaque Rule,
puis appelle Notifier pour chaque annonce retenue. Une erreur interrompt
le cycle. Aucun historique ne persiste entre deux appels.

| Besoin | Interface dans contracts.py | Exemple |
|---|---|---|
| Lire une recherche Vinted France | Source | modules/vinted.py |
| Collecter les annonces | Source | modules/catalog.py |
| Filtrer par prix | Rule | modules/price.py |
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

Copier l’URL complète du catalogue HTTPS entre guillemets. La source conserve
les filtres et lit uniquement la page demandée. Aucun plafond supplémentaire
ne s’applique. Le prix exclut la protection acheteur et le port.

`VintedSource(url).fetch()` renvoie une liste de Listing. Une liste vide
indique une recherche réussie sans résultat. Une erreur HTTP (403, 429…)
ou un format non reconnu déclenche VintedError sans nouvelle tentative.
La lecture dépend des données Next.js intégrées au HTML public. Pour tester
hors ligne, utiliser le HTML source UTF-8 d’une page de résultats contenant
ces données. Ne pas publier de page enregistrée avec des données personnelles.
