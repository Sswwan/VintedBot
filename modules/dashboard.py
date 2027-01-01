"""Tableau local en lecture seule. Aucune donnée brute servie au navigateur."""
import re
from urllib.parse import parse_qs
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TEMPLATE = Path(__file__).with_name("dashboard.html")
STATES = {"pause": "En pause", "succès": "Succès", "suspendue": "Suspendue", "lecture": "Lecture",
          "reprise": "Reprise", "démarrage": "Démarrage"}


def snapshot(path: Path, now: float) -> list[dict]:
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "status" not in tables:
            return []
        paused = {}
        if "pauses" in tables:
            paused = dict(db.execute("SELECT channel, until FROM pauses WHERE until IS NULL OR until>?", (now,)))
        blocked = set(db.execute("SELECT search, channel FROM blocked")) if "blocked" in tables else set()
        failed = dict(db.execute("SELECT search, count(*) FROM rejected GROUP BY search")) if "rejected" in tables else {}
        queues = {}
        if "outbox" in tables:
            for key, channel, count in db.execute("SELECT search, channel, count(*) FROM outbox GROUP BY search, channel"):
                total, issues = queues.setdefault(key, (0, set()))
                if channel in paused:
                    issues.add("Webhook suspendu" if paused[channel] is None else "Débit limité")
                elif (key, channel) in blocked:
                    issues.add("File bloquée")
                queues[key] = (total + count, issues)
        result = []
        for key, name, state, success, due in db.execute("SELECT search,name,state,success,next FROM status ORDER BY name"):
            total, issues = queues.get(key, (0, set()))
            late = due is not None and due < now
            label = "En retard" if late else STATES.get(state, "Inconnu")
            if re.search(r"https?://|webhooks/|discord_webhook", name, re.I):
                name = "Nom masqué"
            result.append(dict(name=name, label=label, success=success, due=due, late=late,
                               pending=total, issues=sorted(issues), failed=failed.get(key, 0),
                               attention=bool(late or issues or failed.get(key) or state == "suspendue")))
        return sorted(result, key=lambda row: not row["attention"])


def stamp(timestamp):
    if timestamp is None:
        return "—"
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%d/%m/%Y · %H:%M:%S")


def render(path: Path, alerts=False) -> bytes:
    now = time.time()
    rows = snapshot(path, now)
    numbers = [len(rows), sum(r["late"] for r in rows), sum(bool(r["issues"]) for r in rows),
               sum(r["pending"] for r in rows)]
    body = []
    for r in rows:
        if alerts and not r["attention"]:
            continue
        queue = list(r["issues"])
        if r["failed"]:
            queue.append(f'{r["failed"]} rejet(s)')
        if r["pending"]:
            queue.append(f'{r["pending"]} en attente')
        tone = "warn" if r["late"] or r["label"] == "Suspendue" else "ok" if r["label"] == "Succès" else "neutral"
        values = [f'<strong>{escape(r["name"])}</strong>', f'<span class="{tone}">{r["label"]}</span>',
                  stamp(r["success"]), stamp(r["due"]), "<br>".join(queue) or "—"]
        labels = ["Recherche", "État", "Dernier succès", "Prochain relevé", "File Discord"]
        body.append("<tr>" + "".join(f'<td data-label="{k}">{v}</td>' for k, v in zip(labels, values)) + "</tr>")
    if not body:
        message = "Aucun incident à afficher" if rows else "Aucun relevé enregistré. Lancez la surveillance avec la même base."
        body.append(f'<tr><td class="empty" colspan="5">{message}</td></tr>')
    page = TEMPLATE.read_text(encoding="utf-8")
    for i, count in enumerate(numbers):
        page = page.replace(f"@N{i}", str(count))
    return (page.replace("@TIME", stamp(now)).replace("@ALL", "" if alerts else "active")
            .replace("@ALERTS", "active" if alerts else "").replace("@ROWS", "".join(body))).encode()


def server(path: Path, port: int = 8765, editor=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def local(self):
            port = self.server.server_port
            return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

        def manage(self, body):
            head = TEMPLATE.read_text(encoding="utf-8").split("<main>")[0]
            head = head.replace('<meta http-equiv="refresh" content="15">', "").replace("Lecture seule", "Gestion")
            self.html((head + '<main><div class="top"><h1>Mes recherches</h1>'
                       '<a href="/">Retour au suivi</a></div><div class="panel">' +
                       body + '</div></main></body></html>').encode())

        def do_POST(self):
            if editor is None:
                return self.send_error(501)
            if (not self.local() or self.path != "/gestion" or
                    self.headers.get("Origin") != "http://" + self.headers["Host"]):
                return self.send_error(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    return self.send_error(413)
                fields = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True, max_num_fields=24)
                form = {k: v[0] for k, v in fields.items()}
                if form.get("token") != editor.token:
                    return self.send_error(403)
                body = editor.submit(form)
                if body is not None:
                    return self.manage(body)
            except (ValueError, OSError):
                return self.send_error(400)
            self.send_response(303)
            self.send_header("Location", "/gestion")
            self.end_headers()

        def do_GET(self):
            if not self.local():
                return self.send_error(403)
            try:
                if editor and self.path == "/gestion":
                    return self.manage(editor.page())
                if self.path not in ("/", "/incidents"):
                    return self.send_error(404)
                content = render(path, self.path == "/incidents")
                if editor:
                    content = content.replace(b"Lecture seule", b"Gestion", 1).replace(
                        b"</nav>", b'<a href="/gestion">G&eacute;rer les recherches</a></nav>', 1)
            except (sqlite3.Error, OSError, ValueError, OverflowError):
                return self.send_error(503, "Lecture indisponible")
            self.html(content)

        def html(self, content):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(content)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(path: Path, port: int, editor=None):
    if not 1 <= port <= 65535:
        raise ValueError("Port attendu entre 1 et 65535")
    with server(path, port, editor) as http:
        print(f"Tableau local http://127.0.0.1:{port}/", flush=True)
        http.serve_forever()
