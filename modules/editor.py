"""Formulaires locaux et validation atomique par les fonctions injectées."""
import hashlib
import json
import os
import secrets
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock


class Editor:
    def __init__(self, path: Path, validate, apply, test):
        self.path = path
        self.validate = validate
        self.apply = apply
        self.test = test
        self.token = secrets.token_urlsafe(32)
        self.lock = Lock()

    def read(self):
        raw = self.path.read_bytes() if self.path.exists() else b"[]"
        return json.loads(raw), hashlib.sha256(raw).hexdigest()

    def page(self, draft=None, result="", error=False):
        rows, version = self.read()
        hidden = (f'<input type="hidden" name="token" value="{self.token}">'
                  f'<input type="hidden" name="version" value="{version}">')
        cards = []
        for i, row in enumerate(rows):
            paused = row.get("paused", False)
            state = "En pause" if paused else "Activée"
            toggle = "Reprendre" if paused else "Suspendre"
            cards.append(f"""<div class="job"><div><strong>{escape(row['name'])}</strong>
                <p>{state} · {row.get('interval', 60)} s</p></div>
                <form method="post" action="/gestion">{hidden}
                <button name="toggle" value="{i}">{toggle}</button></form></div>""")
        forms = []
        for i, row in enumerate([*rows, {}]):
            new = i == len(rows)
            selected = draft is not None and draft.get("index") == str(i)
            def value(key, default=""):
                val = draft.get(key, "") if selected else row.get(key, default)
                if val is None:
                    return ""
                return escape("\n".join(val) if isinstance(val, list) else str(val))
            title = "+ Nouvelle recherche" if new else "Modifier"
            fields = ""
            for key, label in (("include","Mots à inclure"), ("exclude","Mots à exclure"),
                               ("brands","Marques"), ("sizes","Tailles")):
                fields += f'<label>{label}<textarea name="{key}" rows="2">{value(key)}</textarea></label>'
            checked = (draft if selected else row).get("price_drops")
            feedback = f'<pre role="status">{escape(result)}</pre>' if selected else ""
            forms.append(f"""<details {'open' if selected or not rows else ''}><summary>{title}</summary>
              <form action="/gestion" method="post">{hidden}<input type="hidden" name="index" value="{i}">
              <div class="grid">
              <label>Nom<input required name="name" value="{value('name')}"></label>
              <label>Intervalle (s)<input required type="number" min="1" name="interval" value="{value('interval',60)}"></label>
              <label class="wide">URL Vinted<input required type="url" name="url" value="{value('url')}"></label>
              <label>Plafond (€)<input name="max_price" placeholder="Sans limite" value="{value('max_price')}"></label>
              <label><input type="checkbox" name="price_drops" {'checked' if checked else ''}> Baisses de prix</label>
              <p class="wide">Filtres facultatifs · Une valeur par ligne</p>{fields}</div>
              {feedback}<button name="action" value="test">Tester les filtres</button>
              <button class="save" name="action" value="save">Enregistrer</button>
              </form></details>""")
        notice = f'<pre role="alert">{escape(result)}</pre>' if error and not draft else ""
        return notice + forms[-1] + "".join(a+b for a,b in zip(cards, forms))

    def submit(self, form):
        with self.lock:
            rows, version = self.read()
            if form.get("version") != version:
                return self.page(result="Configuration modifiée. Vérifiez la dernière version.", error=True)
            toggle = "toggle" in form
            try:
                i = int(form["toggle" if toggle else "index"])
                if i < 0 or i > len(rows) or (toggle and i == len(rows)):
                    raise ValueError("Recherche inconnue")
                if toggle:
                    rows[i]["paused"] = not rows[i].get("paused", False)
                else:
                    row = dict(name=form["name"].strip(), url=form["url"].strip(),
                               interval=int(form["interval"]), price_drops="price_drops" in form)
                    if form.get("max_price", "").strip():
                        row["max_price"] = form["max_price"].strip()
                    for key in ("include", "exclude", "brands", "sizes"):
                        row[key] = [v.strip() for v in form.get(key, "").splitlines() if v.strip()]
                    if i == len(rows):
                        rows.append(row)
                    else:
                        row["paused"] = rows[i].get("paused", False)
                        rows[i] = row
                with NamedTemporaryFile("w", dir=self.path.parent, delete=False, encoding="utf-8") as file:
                    tmp = Path(file.name)
                    json.dump(rows, file, ensure_ascii=False, indent=2)
                try:
                    jobs = self.validate(tmp)
                    if not toggle and form["action"] == "test":
                        return self.page(form, self.test(jobs, i))
                    if not toggle and form["action"] != "save":
                        raise ValueError("Action inconnue")
                    if self.read()[1] != version:
                        raise ValueError("Fichier modifié pendant la validation")
                    os.replace(tmp, self.path)
                finally:
                    tmp.unlink(missing_ok=True)
            except (KeyError, ValueError, OSError, RuntimeError) as exc:
                return self.page(None if toggle else form, str(exc), True)
            self.apply(jobs)
