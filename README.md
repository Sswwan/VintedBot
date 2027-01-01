# VintedBot

Squelette modulaire en Python 3.10+ sans dépendance externe.
La démo utilise des annonces fictives et des prix en centimes d’euro.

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
| Collecter les annonces | Source | modules/catalog.py |
| Filtrer par prix | Rule | modules/price.py |
| Envoyer une alerte | Notifier | modules/console.py |

Seul `demo.py` choisit les implémentations. Pour ajouter un filtre de marque,
créer `modules/brand.py` avec une méthode `accepts`, tester ce filtre seul
puis l’ajouter au tuple des règles dans la démo. Si la marque manque dans
Listing, étendre ce contrat et vérifier les producteurs d’annonces.

Aucun accès à Vinted ni envoi externe pour le moment.
