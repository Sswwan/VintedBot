Pour une fonctionnalité, commencer par contracts.py, modules/<nom>.py et tests/test_<nom>.py.
Lire demo.py pour le câblage et orchestrator.py si le déroulement change.
Un module dépend uniquement des contrats et de ses propres bibliothèques.
Aucun import entre fonctionnalités. Garder les règles métier hors de l’orchestrateur.
Si une interface évolue, rechercher ses usages et actualiser les tests concernés.
Tester avec python3 -m unittest discover -s tests -p 'test_<nom>.py'
puis python3 -m unittest discover -s tests. Maintenir l’index du README.
