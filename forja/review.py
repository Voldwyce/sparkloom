"""Revisión desde el móvil: galería local con Aprobar / Rehacer / Comentario.

`python -m forja review` arranca un servidor en tu red local; abre en el móvil la URL que
imprime (lleva un código para que nadie más de la red entre). Las decisiones se guardan en
out/<perfil>/_review.json, que Claude lee para instalar lo aprobado y rehacer lo rechazado.
"""
from __future__ import annotations

import html
import json
import secrets
import socket
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PREVIEWS = ("preview/_contact.png", "px/_contact.png", "{n}_sheet_x4.png", "{n}_preview.png",
            "cartas/baraja_preview.png", "concept/_contact.png", "{n}_icon_x8.png")


def assets(out_dir: Path) -> list[dict]:
    items = []
    for d in sorted(p for p in out_dir.iterdir() if p.is_dir() and not p.name.startswith("_")):
        img = next((d / pat.format(n=d.name) for pat in PREVIEWS if (d / pat.format(n=d.name)).is_file()), None)
        if img is None:
            continue
        items.append({"name": d.name, "image": str(img), "mtime": img.stat().st_mtime,
                      "final": best_final(d)})
    return sorted(items, key=lambda x: -x["mtime"])


def best_final(d: Path) -> str | None:
    for pat in ("{n}_animated.glb", "{n}.glb", "{n}_sheet.png", "{n}_icon.png", "{n}.png", "{n}.tres"):
        f = d / pat.format(n=d.name)
        if f.is_file():
            return str(f)
    return None


def load(out_dir: Path) -> dict:
    f = out_dir / "_review.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def save(out_dir: Path, data: dict):
    (out_dir / "_review.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def pending(out_dir: Path) -> dict:
    rev = load(out_dir)
    known = {a["name"] for a in assets(out_dir)}
    return {"sin_revisar": sorted(known - set(rev)),
            "aprobados": sorted(n for n, r in rev.items() if r.get("estado") == "aprobado"),
            "rehacer": {n: r.get("comentario", "") for n, r in rev.items() if r.get("estado") == "rehacer"}}


PAGE = """<!doctype html><html lang=es><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Forja · revisión</title>
<style>
body{margin:0;font-family:system-ui,sans-serif;background:#16151b;color:#eee}
header{position:sticky;top:0;background:#16151bf0;padding:12px 16px;border-bottom:1px solid #333;z-index:2}
h1{font-size:18px;margin:0}small{color:#999}
.card{margin:14px;background:#22212a;border-radius:14px;overflow:hidden}
.card img{width:100%;display:block;image-rendering:pixelated;background:#2e2d36}
.row{display:flex;gap:8px;padding:10px}
.row button{flex:1;padding:14px 0;border:0;border-radius:10px;font-size:16px;font-weight:600}
.ok{background:#2f7d4f;color:#fff}.no{background:#8a3a3a;color:#fff}
textarea{width:calc(100% - 20px);margin:0 10px;border-radius:8px;border:1px solid #444;background:#111;color:#eee;padding:8px;font-size:15px}
.name{padding:10px 12px 0;font-weight:600}.st{padding:0 12px;color:#aaa;font-size:14px}
.aprobado{outline:3px solid #2f7d4f}.rehacer{outline:3px solid #8a3a3a}
</style>
<header><h1>Forja · __PROFILE__</h1><small>__COUNT__ assets · toca una imagen para verla grande</small></header>
__CARDS__
<script>
async function mark(name, estado){
  const c=document.getElementById('c_'+name).value;
  const r=await fetch('/mark?t=__TOKEN__',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name,estado,comentario:c})});
  if(r.ok){const el=document.getElementById('card_'+name);el.className='card '+estado;
    document.getElementById('s_'+name).textContent=estado+(c?' · '+c:'');}
}
</script></html>"""

CARD = """<div class="card __CLS__" id="card___N__">
<div class=name>__N__</div><div class=st id="s___N__">__ST__</div>
<a href="/img?t=__TOKEN__&p=__IMG__" target=_blank><img loading=lazy src="/img?t=__TOKEN__&p=__IMG__"></a>
<textarea id="c___N__" rows=2 placeholder="Comentario (qué cambiar)">__COM__</textarea>
<div class=row><button class=ok onclick="mark('__N__','aprobado')">Aprobar</button>
<button class=no onclick="mark('__N__','rehacer')">Rehacer</button></div></div>"""


def make_handler(out_dir: Path, token: str, profile: str):
    root = out_dir.resolve()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _ok(self, body: bytes, ct="text/html; charset=utf-8", code=200):
            self.send_response(code)
            self.send_header("Content-Type", ct)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _auth(self, q) -> bool:
            if q.get("t", [""])[0] != token:
                self._ok(b"Falta el codigo de acceso", "text/plain", 403)
                return False
            return True

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if not self._auth(q):
                return
            if u.path == "/":
                rev = load(out_dir)
                cards = []
                for a in assets(out_dir):
                    r = rev.get(a["name"], {})
                    rel = Path(a["image"]).resolve().relative_to(root).as_posix()
                    cards.append(CARD.replace("__N__", html.escape(a["name"]))
                                 .replace("__IMG__", urllib.parse.quote(rel))
                                 .replace("__CLS__", r.get("estado", ""))
                                 .replace("__ST__", html.escape(r.get("estado", "sin revisar")))
                                 .replace("__COM__", html.escape(r.get("comentario", "")))
                                 .replace("__TOKEN__", token))
                page = (PAGE.replace("__CARDS__", "\n".join(cards)).replace("__COUNT__", str(len(cards)))
                        .replace("__PROFILE__", html.escape(profile or "sin perfil")).replace("__TOKEN__", token))
                self._ok(page.encode())
            elif u.path == "/img":
                p = (root / q.get("p", [""])[0]).resolve()
                if root not in p.parents or not p.is_file() or p.suffix.lower() != ".png":
                    self._ok(b"no", "text/plain", 404)
                    return
                self._ok(p.read_bytes(), "image/png")
            else:
                self._ok(b"no", "text/plain", 404)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            if not self._auth(urllib.parse.parse_qs(u.query)) or u.path != "/mark":
                return
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            names = {a["name"]: a for a in assets(out_dir)}
            if data.get("name") not in names or data.get("estado") not in ("aprobado", "rehacer"):
                self._ok(b"no", "text/plain", 400)
                return
            rev = load(out_dir)
            a = names[data["name"]]
            rev[data["name"]] = {"estado": data["estado"], "comentario": str(data.get("comentario", ""))[:500],
                                 "imagen": a["image"], "final": a["final"],
                                 "fecha": time.strftime("%Y-%m-%d %H:%M")}
            save(out_dir, rev)
            self._ok(b"{}", "application/json")

    return H


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def serve(out_dir: Path, port: int, profile: str, host: str = "0.0.0.0"):
    token = secrets.token_urlsafe(8)
    srv = ThreadingHTTPServer((host, port), make_handler(out_dir, token, profile))
    url = f"http://{lan_ip()}:{port}/?t={token}"
    print(json.dumps({"abre_en_el_movil": url, "local": f"http://127.0.0.1:{port}/?t={token}",
                      "nota": "Misma red wifi. Ctrl+C para parar. Windows puede pedir permiso de firewall."},
                     ensure_ascii=False, indent=2), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return srv
