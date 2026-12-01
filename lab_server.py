#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LoRA Lab: painel local para projetos criativos (Projeto, Projeto Exemplo, ...) e para o passo a
passo das LoRAs. Só biblioteca padrão; a IA vem do BiazziTech AI Studio (rodízio de provedores e chaves
dele), pelo endereço STUDIO_URL (padrão http://127.0.0.1:9090).

    python lab_server.py            abre http://127.0.0.1:9191 no navegador
    python lab_server.py --port 9200 --no-browser

Variáveis: MEGGIDO_LAB_PORT, MEGGIDO_VENV, MEGGIDO_LAB_HOME (pasta dos projetos), STUDIO_URL, STUDIO_TOKEN (se o Studio
pedir login), STUDIO_DIR (para ler .pdf/.docx), GITHUB_TOKEN (repositórios privados), MEGGIDO_STUDIO_JSON.
"""

import argparse
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from meggido_lora import lab_sources as sources
from meggido_lora import lab_store as store
from meggido_lora.studio_bridge import register_lora_in_studio

REPO = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(REPO, "lab_ui")
DATASETS = os.path.join(REPO, "datasets", "processed")
OUTPUT = os.path.join(REPO, "output")
MAX_BODY = 40 * 1024 * 1024
IMG_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
CHAT_HISTORY = 20


def studio_url():
    cfg = store.get_settings().get("studio_url") or ""
    return (cfg or os.environ.get("STUDIO_URL") or "http://127.0.0.1:9090").rstrip("/")


def studio_request(path, payload=None, timeout=180):
    """Chama o AI Studio. Devolve o JSON. Levanta store.LabError com mensagem legível."""
    headers = {"Content-Type": "application/json"}
    token = (os.environ.get("STUDIO_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(studio_url() + path, data=data, headers=headers,
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8"))
            msg = body.get("message") or (body.get("error") or {}).get("message") or body.get("error")
        except Exception:
            msg = ""
        if e.code == 401:
            msg = "O Studio pediu login: defina STUDIO_TOKEN ou desligue a senha para este PC no Studio."
        raise store.LabError(f"Studio respondeu {e.code}: {msg or e.reason}") from None
    except (urllib.error.URLError, OSError):
        raise store.LabError(f"O AI Studio não está aberto em {studio_url()}. Abra o Studio e tente de novo.") from None


def studio_online():
    try:
        studio_request("/healthz", timeout=1.5)
        return True
    except store.LabError:
        return False


# ---------------------------------------------------------------- tarefas em segundo plano (preparo do dataset)

JOBS = {}
_jobs_lock = threading.Lock()


def venv_dir():
    """Mesmo ambiente do bat\\Preparar_Dataset_Local.bat: por máquina, fora do Google Drive."""
    custom = (os.environ.get("MEGGIDO_VENV") or "").strip()
    if custom:
        return custom
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "BiazziTech", "lora_meggido_venv")


def _venv_python_path(d):
    return os.path.join(d, "Scripts", "python.exe") if os.name == "nt" else os.path.join(d, "bin", "python")


def venv_python():
    p = _venv_python_path(venv_dir())
    return p if os.path.isfile(p) else None


def venv_ready(py):
    """O ambiente só serve se o OpenCV e o Pillow estiverem instalados (um preparo interrompido deixa o
    python.exe sem as bibliotecas)."""
    if not py:
        return False
    try:
        r = subprocess.run([py, "-c", "import cv2, PIL, numpy"], capture_output=True, timeout=60)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _run_job(job, steps):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    try:
        for title, cmd in steps:
            job["log"].append(f"▶ {title}")
            proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace")
            job["proc"] = proc
            for line in proc.stdout:
                job["log"].append(line.rstrip())
                job["log"][:] = job["log"][-400:]
            proc.wait()
            if job.get("cancel"):
                job["status"] = "cancelado"
                return
            if proc.returncode != 0:
                job["status"] = "erro"
                job["log"].append(f"✖ Parou com código {proc.returncode}.")
                return
        job["status"] = "ok"
    except Exception as e:
        job["status"] = "erro"
        job["log"].append(f"✖ {e}")
    finally:
        job["proc"] = None
        job["ended"] = time.time()


def start_job(title, steps):
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "title": title, "status": "rodando", "log": [], "started": time.time(), "proc": None}
    with _jobs_lock:
        JOBS[jid] = job
    threading.Thread(target=_run_job, args=(job, steps), daemon=True).start()
    return job


def public_job(job):
    return {k: v for k, v in job.items() if k != "proc"}


def prep_steps(req):
    inp = (req.get("input") or "").strip()
    if not os.path.isdir(inp):
        raise store.LabError("A pasta de entrada não existe neste PC.")
    trigger = store.slugify(req.get("trigger") or "", "")
    if not trigger:
        raise store.LabError("Escolha a palavra de ativação (ex.: my_style).")
    mode = "character" if req.get("mode") == "character" else "style"
    try:
        resolution = int(req.get("resolution") or 1024)
    except ValueError:
        resolution = 1024
    if resolution not in (512, 768, 1024):
        resolution = 1024
    steps = []
    py = venv_python()
    if not venv_ready(py):
        if not py:
            vd = venv_dir()
            py = _venv_python_path(vd)
            steps.append((f"Criando o ambiente Python em {vd} (só na primeira vez)",
                          [sys.executable, "-m", "venv", vd]))
        steps.append(("Instalando OpenCV e Pillow (só na primeira vez)",
                      [py, "-m", "pip", "install", "--no-cache-dir", "-r", "requirements-local.txt"]))
    cmd = [py, "prep_dataset.py", "--input", inp, "--output", DATASETS, "--trigger", trigger,
           "--mode", mode, "--resolution", str(resolution)]
    for flag in ("extract_panels", "split_sheets", "clean_lineart"):
        if req.get(flag):
            cmd.append("--" + flag.replace("_", "-"))
    if req.get("character_id"):
        cmd += ["--character-id", str(req["character_id"])[:60]]
    if (req.get("extra_tags") or "").strip():
        cmd += ["--extra-tags", req["extra_tags"].strip()[:300]]
    if store.characters_file():
        cmd += ["--studio-json", store.characters_file()]
    steps.append((f"Preparando o dataset '{trigger}'", cmd))
    return steps


# ---------------------------------------------------------------- LoRA: datasets e arquivos treinados

def list_datasets():
    out = []
    if os.path.isdir(DATASETS):
        for name in sorted(os.listdir(DATASETS)):
            d = os.path.join(DATASETS, name)
            if os.path.isdir(d) and store.SLUG_RE.match(name):
                files = os.listdir(d)
                imgs = [f for f in files if os.path.splitext(f.lower())[1] in IMG_TYPES]
                out.append({"trigger": name, "images": len(imgs),
                            "captions": sum(1 for f in files if f.endswith(".txt")),
                            "updated": os.path.getmtime(d)})
    return out


def dataset_items(trigger):
    d = os.path.join(DATASETS, store._check_slug(trigger, "dataset"))
    if not os.path.isdir(d):
        raise store.LabError("Dataset não encontrado.")
    items = []
    for f in sorted(os.listdir(d)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in IMG_TYPES:
            txt = os.path.join(d, stem + ".txt")
            caption = ""
            if os.path.isfile(txt):
                with open(txt, "r", encoding="utf-8") as fh:
                    caption = fh.read()
            items.append({"name": f, "caption": caption})
    return items


def dataset_file(trigger, name):
    d = os.path.join(DATASETS, store._check_slug(trigger, "dataset"))
    base = os.path.basename(name or "")
    if not base or base != name or base.startswith("."):
        raise store.LabError("Arquivo inválido.")
    path = os.path.join(d, base)
    if not os.path.isfile(path):
        raise store.LabError("Arquivo não encontrado.")
    return path


def list_outputs():
    out = []
    if os.path.isdir(OUTPUT):
        for f in sorted(os.listdir(OUTPUT)):
            if f.endswith(".safetensors"):
                p = os.path.join(OUTPUT, f)
                out.append({"name": f, "mb": round(os.path.getsize(p) / 1048576, 1), "updated": os.path.getmtime(p)})
    return out


def sd_lora_dir():
    home = os.environ.get("BIAZZITECH_HOME") or os.path.join(
        os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".biazzitech")
    return os.path.join(home, "sdlocal", "models", "loras")


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "ProjetoLab/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("MEGGIDO_LAB_DEBUG"):
            super().log_message(fmt, *args)

    # -- respostas
    def _headers(self, code, ctype, length, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(data))
        self.wfile.write(data)

    def _file(self, path, ctype=None, download_name=None):
        with open(path, "rb") as f:
            data = f.read()
        extra = {}
        if download_name:
            extra["Content-Disposition"] = "attachment; filename*=UTF-8''" + urllib.parse.quote(download_name)
        self._headers(200, ctype or mimetypes.guess_type(path)[0] or "application/octet-stream", len(data), extra)
        self.wfile.write(data)

    def _ok(self, **kw):
        self._json(200, {"ok": True, **kw})

    # -- segurança: só este PC e só o próprio painel
    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _same_origin_post(self):
        origin = self.headers.get("Origin") or ""
        if origin:
            host = urllib.parse.urlparse(origin)
            if host.netloc != (self.headers.get("Host") or ""):
                return False
        return self.headers.get("X-Lab") == "1"

    def do_GET(self):
        if not self._local():
            return self._json(403, {"ok": False, "message": "O LoRA Lab só atende este PC."})
        url = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            self._route_get(url.path, q)
        except (store.LabError, sources.SourceError) as e:
            self._json(400, {"ok": False, "message": str(e)})
        except Exception as e:  # pragma: no cover - erro inesperado
            self._json(500, {"ok": False, "message": f"Erro interno: {e}"})

    def do_POST(self):
        if not self._local() or not self._same_origin_post():
            return self._json(403, {"ok": False, "message": "Pedido recusado."})
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._json(413, {"ok": False, "message": "Envio grande demais."})
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except ValueError:
            return self._json(400, {"ok": False, "message": "JSON inválido."})
        try:
            self._route_post(urllib.parse.urlparse(self.path).path, req)
        except (store.LabError, sources.SourceError) as e:
            self._json(400, {"ok": False, "message": str(e)})
        except Exception as e:  # pragma: no cover
            self._json(500, {"ok": False, "message": f"Erro interno: {e}"})

    # -- GET
    def _route_get(self, path, q):
        if path in ("/", "/index.html"):
            return self._file(os.path.join(UI_DIR, "index.html"), "text/html; charset=utf-8")
        if path.startswith("/lab/"):
            name = os.path.basename(path[5:])
            p = os.path.join(UI_DIR, name)
            if name and os.path.isfile(p):
                return self._file(p)
            return self._json(404, {"ok": False})
        if path == "/api/state":
            return self._ok(projects=store.list_projects(), characters=store.list_characters(),
                            studio={"url": studio_url(), "online": studio_online()},
                            settings=store.get_settings(),
                            paths={"data": store.data_dir(), "repo": REPO, "characters": store.characters_file()})
        if path == "/api/settings":
            return self._ok(settings=store.get_settings())
        if path == "/api/project":
            p = store.get_project(q.get("id", ""))
            _, stats = store.build_context(p["id"])
            return self._ok(project=p, lore=store.list_docs(p["id"], "lore"),
                            pages=store.list_docs(p["id"], "pagina"), context=stats)
        if path == "/api/doc":
            return self._ok(doc=store.get_doc(q.get("project", ""), q.get("kind", ""), q.get("id", "")))
        if path == "/api/attachment/text":
            store.get_attachment(q.get("project", ""), q.get("id", ""))
            text = store.attachment_text(q["project"], q["id"])
            return self._ok(text=text[:30000], total=len(text))
        if path == "/api/attachment/file":
            _, a = store.get_attachment(q.get("project", ""), q.get("id", ""))
            p = store.stored_file_path(q["project"], a)
            if not p:
                raise store.LabError("Este anexo não é um arquivo guardado.")
            return self._file(p, download_name=a.get("source") or os.path.basename(p))
        if path.startswith("/api/char/img/"):
            p = store.char_image_path(path.rsplit("/", 1)[-1])
            if not p:
                return self._json(404, {"ok": False})
            return self._file(p)
        if path == "/api/context":
            text, stats = store.build_context(q.get("project", ""))
            return self._ok(text=text, **stats)
        if path == "/api/chat":
            return self._ok(messages=store.get_chat(q.get("project", "")))
        if path == "/api/lora/state":
            with _jobs_lock:
                jobs = [public_job(j) for j in sorted(JOBS.values(), key=lambda j: -j["started"])][:5]
            return self._ok(datasets=list_datasets(), outputs=list_outputs(), venv=venv_ready(venv_python()),
                            sd_lora_dir=sd_lora_dir(), jobs=jobs, datasets_dir=DATASETS, output_dir=OUTPUT)
        if path == "/api/lora/dataset":
            return self._ok(items=dataset_items(q.get("trigger", "")))
        if path == "/api/lora/img":
            p = dataset_file(q.get("trigger", ""), q.get("name", ""))
            ext = os.path.splitext(p)[1].lower()
            if ext not in IMG_TYPES:
                raise store.LabError("Não é imagem.")
            return self._file(p, IMG_TYPES[ext])
        if path == "/api/job":
            job = JOBS.get(q.get("id", ""))
            if not job:
                raise store.LabError("Tarefa não encontrada.")
            return self._ok(job=public_job(job))
        return self._json(404, {"ok": False, "message": "Rota não encontrada."})

    # -- POST
    def _route_post(self, path, req):
        action = req.get("action")
        if path == "/api/project":
            if action == "save":
                return self._ok(project=store.save_project(req))
            if action == "delete":
                store.delete_project(req.get("id", ""))
                return self._ok()
        elif path == "/api/attachment":
            pid = req.get("project", "")
            if action == "add":
                a = store.add_attachment(pid, req.get("type"), req.get("source"), req.get("name") or "",
                                         req.get("data"))
                a = refresh_attachment(pid, a["id"])
                if a.get("status") == "erro" and a["type"] in ("url", "github"):
                    # link que não dá para ler: não guarda um anexo quebrado
                    store.delete_attachment(pid, a["id"])
                    raise store.LabError(a.get("detail") or "Não consegui ler o link.")
                return self._ok(attachment=a)
            if action == "refresh":
                return self._ok(attachment=refresh_attachment(pid, req.get("id", "")))
            if action == "update":
                fields = {k: req[k] for k in ("name", "pinned") if k in req}
                if "name" in fields:
                    fields["name"] = str(fields["name"]).strip()[:120]
                if "pinned" in fields:
                    fields["pinned"] = bool(fields["pinned"])
                return self._ok(attachment=store.update_attachment(pid, req.get("id", ""), **fields))
            if action == "delete":
                store.delete_attachment(pid, req.get("id", ""))
                return self._ok()
        elif path == "/api/doc":
            pid, kind = req.get("project", ""), req.get("kind", "")
            if action == "save":
                return self._ok(doc=store.save_doc(pid, kind, req))
            if action == "delete":
                store.delete_doc(pid, kind, req.get("id", ""))
                return self._ok()
        elif path == "/api/character":
            if action == "save":
                return self._ok(character=store.save_character(req, req.get("project") or None))
            if action == "delete":
                store.delete_character(req.get("id", ""))
                return self._ok()
            if action == "link":
                return self._ok(project=store.link_character(req.get("project", ""), req.get("id", ""),
                                                             bool(req.get("linked", True))))
        elif path == "/api/chat":
            pid = req.get("project", "")
            if action == "clear":
                store.get_project(pid)
                store.save_chat(pid, [])
                return self._ok()
            return self._ok(**project_chat(pid, (req.get("message") or "").strip(), req.get("model") or "auto"))
        elif path == "/api/pages/assist":
            return self._ok(**page_assist(req.get("project", ""), req.get("id", ""), req.get("instruction") or ""))
        elif path == "/api/lora/prep":
            return self._ok(job=public_job(start_job("Preparar dataset", prep_steps(req))))
        elif path == "/api/lora/cancel":
            job = JOBS.get(req.get("id", ""))
            if job and job.get("proc"):
                job["cancel"] = True
                job["proc"].terminate()
            return self._ok()
        elif path == "/api/lora/caption":
            p = dataset_file(req.get("trigger", ""), req.get("name", ""))
            stem = os.path.splitext(p)[0]
            with open(stem + ".txt", "w", encoding="utf-8") as f:
                f.write((req.get("text") or "").strip()[:4000])
            return self._ok()
        elif path == "/api/lora/remove-image":
            p = dataset_file(req.get("trigger", ""), req.get("name", ""))
            os.remove(p)
            txt = os.path.splitext(p)[0] + ".txt"
            if os.path.isfile(txt):
                os.remove(txt)
            return self._ok()
        elif path == "/api/lora/install":
            name = os.path.basename(req.get("file") or "")
            src = os.path.join(OUTPUT, name)
            if not name.endswith(".safetensors") or not os.path.isfile(src):
                raise store.LabError("Arquivo .safetensors não encontrado em output/.")
            os.makedirs(sd_lora_dir(), exist_ok=True)
            shutil.copy2(src, os.path.join(sd_lora_dir(), name))
            msg = f"Copiada para {sd_lora_dir()}."
            if req.get("character_id"):
                trig = store.slugify(req.get("trigger") or name[:-12], "")
                try:
                    weight = float(req.get("weight") or 0.8)
                except ValueError:
                    weight = 0.8
                if register_lora_in_studio(req["character_id"], name, trig, weight, store.characters_file()):
                    msg += f" Ficha atualizada (palavra de ativação {trig}, peso {weight})."
            return self._ok(message=msg)
        elif path == "/api/settings":
            if action == "reset":
                sf = store.settings_file()
                if os.path.isfile(sf):
                    os.remove(sf)
                return self._ok(settings=store.get_settings())
            return self._ok(settings=store.save_settings(req))
        elif path == "/api/open":
            target = {"data": store.data_dir(), "datasets": DATASETS, "output": OUTPUT,
                      "loras": sd_lora_dir()}.get(req.get("where"))
            if req.get("where") == "project":
                target = store.project_dir(req.get("project", ""))
            if not target:
                raise store.LabError("Pasta inválida.")
            os.makedirs(target, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(target)  # noqa: S606 - só pastas conhecidas
            return self._ok(path=target)
        return self._json(404, {"ok": False, "message": "Ação inválida."})


def refresh_attachment(pid, aid):
    _, a = store.get_attachment(pid, aid)
    store.update_attachment(pid, aid, status="lendo")
    try:
        text, detail, files = sources.read_attachment(a["type"], a.get("source", ""),
                                                      store.stored_file_path(pid, a), a.get("source"))
    except sources.SourceError as e:
        return store.update_attachment(pid, aid, status="erro", detail=str(e))
    a = store.set_attachment_text(pid, aid, text, detail)
    if files:
        a = store.update_attachment(pid, aid, files=files[:80])
    return a


def project_chat(pid, message, model="auto"):
    if not message:
        raise store.LabError("Escreva uma mensagem.")
    history = store.get_chat(pid)
    context, stats = store.build_context(pid)
    msgs = [{"role": "system", "content": context}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-CHAT_HISTORY:]
             if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": message[:20000]})
    resp = studio_request("/v1/chat/completions", {"model": model or "auto", "messages": msgs, "stream": False})
    try:
        reply = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise store.LabError("O Studio devolveu uma resposta sem texto.") from None
    used = resp.get("model") or model
    history += [{"role": "user", "content": message, "t": time.time()},
                {"role": "assistant", "content": reply, "t": time.time(), "model": used}]
    store.save_chat(pid, history)
    return {"reply": reply, "model": used, "context": stats}


def page_assist(pid, did, instruction):
    """Manda o roteiro da página para o auxiliar de quadrinhos do Studio (um prompt por quadro), com as
    fichas do projeto."""
    p = store.get_project(pid)
    doc = store.get_doc(pid, "pagina", did)
    style = f" Estilo da LoRA: {p['style_trigger']}." if p.get("style_trigger") else ""
    payload = {
        "mode": "plan",
        "instruction": (instruction.strip() or f"Página de quadrinho '{doc['title']}' do projeto {p['name']}, "
                        f"seguindo o roteiro quadro a quadro.") + style,
        "text": doc["body"][:20000],
        "characters": p["characters"],
        "auto_characters": True,
    }
    return {"result": studio_request("/api/prompt-assist", payload, timeout=240)}


def main():
    ap = argparse.ArgumentParser(description="LoRA Lab (painel local)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("MEGGIDO_LAB_PORT") or 9191))
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    print(f"[LoRA Lab] {url}  (projetos em {store.data_dir()})")
    print(f"[LoRA Lab] IA pelo AI Studio em {studio_url()}. Ctrl+C para sair.")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
