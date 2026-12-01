# -*- coding: utf-8 -*-
"""
Dados do LoRA Lab: projetos (Projeto, Projeto Exemplo, qualquer outro), anexos fixos, lore,
roteiros de página, conversa com a IA e as fichas de personagem (as mesmas do BiazziTech AI Studio).

Só biblioteca padrão. Estrutura em disco (pasta de dados = MEGGIDO_LAB_HOME ou <repo>/projetos):

    <dados>/<projeto>/projeto.json     nome, descrição, palavra de estilo, ids dos personagens, anexos
    <dados>/<projeto>/anexos/          arquivos enviados
    <dados>/<projeto>/cache/<id>.txt   texto lido de cada anexo (o que vai para a IA)
    <dados>/<projeto>/lore/<slug>.md   páginas de lore
    <dados>/<projeto>/paginas/<slug>.md roteiros de página
    <dados>/<projeto>/conversa.json    histórico do assistente do projeto

As fichas ficam no personagens.json do Studio (formato dele). O vínculo ficha -> projeto fica no
projeto.json, porque o Studio regrava a ficha sem campos que não conhece.
"""

import base64
import json
import os
import re
import shutil
import threading
import time
import unicodedata

from .studio_bridge import default_studio_characters_file

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_lock = threading.RLock()

MAX_UPLOAD = 25 * 1024 * 1024
MAX_CHAR_IMAGES = 4
MAX_CHAT_KEEP = 60
ATT_TYPES = ("file", "folder", "github", "url")


class LabError(Exception):
    pass


# ---------------------------------------------------------------- utilidades

def plain(text):
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def slugify(name, fallback="item"):
    s = re.sub(r"[^a-z0-9]+", "_", plain(name)).strip("_")[:40]
    return s or fallback


SLUG_RE = re.compile(r"^[a-z0-9_]{1,40}$")


def _check_slug(value, what="item"):
    if not isinstance(value, str) or not SLUG_RE.match(value):
        raise LabError(f"Identificador de {what} inválido.")
    return value


def data_dir():
    d = (os.environ.get("MEGGIDO_LAB_HOME") or "").strip() or os.path.join(REPO_DIR, "projetos")
    os.makedirs(d, exist_ok=True)
    return d


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _unique(base, taken):
    cid, n = base, 2
    while cid in taken:
        cid, n = f"{base[:36]}_{n}", n + 1
    return cid


# ---------------------------------------------------------------- projetos

def project_dir(pid):
    return os.path.join(data_dir(), _check_slug(pid, "projeto"))


def _project_file(pid):
    return os.path.join(project_dir(pid), "projeto.json")


def list_projects():
    out = []
    for name in sorted(os.listdir(data_dir())):
        if SLUG_RE.match(name):
            p = _read_json(os.path.join(data_dir(), name, "projeto.json"), None)
            if isinstance(p, dict):
                out.append(p)
    out.sort(key=lambda p: -float(p.get("updated") or 0))
    return out


def get_project(pid):
    p = _read_json(_project_file(pid), None)
    if not isinstance(p, dict):
        raise LabError("Projeto não encontrado.")
    p.setdefault("characters", [])
    p.setdefault("attachments", [])
    return p


def _save_project(p):
    p["updated"] = time.time()
    _write_json(_project_file(p["id"]), p)
    return p


def save_project(data):
    name = (data.get("name") or "").strip()[:80]
    if not name:
        raise LabError("Dê um nome ao projeto.")
    with _lock:
        pid = data.get("id")
        if pid:
            p = get_project(pid)
        else:
            pid = _unique(slugify(name, "projeto"), {x["id"] for x in list_projects()})
            p = {"id": pid, "created": time.time(), "characters": [], "attachments": []}
        p["name"] = name
        p["description"] = (data.get("description") or "").strip()[:6000]
        p["style_trigger"] = slugify(data.get("style_trigger") or "", "")[:40] if data.get("style_trigger") else ""
        p["instructions"] = (data.get("instructions") or "").strip()[:4000]
        return _save_project(p)


def delete_project(pid):
    with _lock:
        get_project(pid)
        shutil.rmtree(project_dir(pid))


# ---------------------------------------------------------------- anexos

def _att_dir(pid, sub):
    d = os.path.join(project_dir(pid), sub)
    os.makedirs(d, exist_ok=True)
    return d


def cache_path(pid, aid):
    return os.path.join(_att_dir(pid, "cache"), _check_slug(aid, "anexo") + ".txt")


def get_attachment(pid, aid):
    p = get_project(pid)
    a = next((x for x in p["attachments"] if x.get("id") == aid), None)
    if not a:
        raise LabError("Anexo não encontrado.")
    return p, a


def add_attachment(pid, kind, source, name="", upload_b64=None):
    """Cria o anexo (sem ler o conteúdo; quem chama faz refresh). Retorna o anexo."""
    if kind not in ATT_TYPES:
        raise LabError("Tipo de anexo inválido.")
    source = (source or "").strip()
    with _lock:
        p = get_project(pid)
        aid = _unique(slugify(name or os.path.basename(source.rstrip("/\\")) or kind, kind)[:30],
                      {a["id"] for a in p["attachments"]})
        a = {"id": aid, "type": kind, "name": (name or "").strip()[:120], "pinned": True,
             "added": time.time(), "updated": 0, "chars": 0, "status": "novo"}
        if kind == "file":
            fname = os.path.basename(source.replace("\\", "/")) or "arquivo"
            fname = re.sub(r"[^\w.\- ]+", "_", fname)[:100]
            try:
                raw = base64.b64decode((upload_b64 or "").split(",", 1)[-1], validate=False)
            except Exception:
                raise LabError("Arquivo inválido.")
            if not raw:
                raise LabError("Arquivo vazio.")
            if len(raw) > MAX_UPLOAD:
                raise LabError("Arquivo grande demais (máx. 25 MB).")
            stored = f"{aid}__{fname}"
            with open(os.path.join(_att_dir(pid, "anexos"), stored), "wb") as f:
                f.write(raw)
            a.update(source=fname, stored=stored, size=len(raw), name=a["name"] or fname)
        elif kind == "folder":
            if not os.path.isdir(source):
                raise LabError("Pasta não encontrada neste PC.")
            a.update(source=os.path.abspath(source), name=a["name"] or os.path.basename(source.rstrip("/\\")))
        else:
            if not re.match(r"^https?://", source, re.I):
                raise LabError("Use um endereço que comece com http:// ou https://.")
            a.update(source=source[:500], name=a["name"] or source[:80])
        p["attachments"].append(a)
        _save_project(p)
        return a


def stored_file_path(pid, a):
    if a.get("type") != "file" or not a.get("stored"):
        return None
    path = os.path.join(_att_dir(pid, "anexos"), os.path.basename(a["stored"]))
    return path if os.path.isfile(path) else None


def update_attachment(pid, aid, **fields):
    with _lock:
        p, a = get_attachment(pid, aid)
        for k in ("name", "pinned", "status", "chars", "updated", "detail", "files"):
            if k in fields:
                a[k] = fields[k]
        _save_project(p)
        return a


def set_attachment_text(pid, aid, text, detail=""):
    with open(cache_path(pid, aid), "w", encoding="utf-8") as f:
        f.write(text)
    return update_attachment(pid, aid, chars=len(text), updated=time.time(), status="ok", detail=detail)


def attachment_text(pid, aid):
    try:
        with open(cache_path(pid, aid), "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def delete_attachment(pid, aid):
    with _lock:
        p, a = get_attachment(pid, aid)
        path = stored_file_path(pid, a)
        if path:
            os.remove(path)
        try:
            os.remove(cache_path(pid, aid))
        except OSError:
            pass
        p["attachments"] = [x for x in p["attachments"] if x["id"] != aid]
        _save_project(p)


# ---------------------------------------------------------------- lore e roteiros de página

DOC_KINDS = {"lore": "lore", "pagina": "paginas"}


def _doc_dir(pid, kind):
    if kind not in DOC_KINDS:
        raise LabError("Tipo de página inválido.")
    return _att_dir(pid, DOC_KINDS[kind])


def _parse_doc(text):
    """Primeira linha '# Título' vira o título; uma linha 'tags: a, b' logo abaixo vira as etiquetas."""
    lines = text.split("\n")
    title, tags, start = "", [], 0
    if lines and lines[0].startswith("# "):
        title, start = lines[0][2:].strip(), 1
    if len(lines) > start and lines[start].lower().startswith("tags:"):
        tags = [t.strip() for t in lines[start][5:].split(",") if t.strip()]
        start += 1
    return title, tags, "\n".join(lines[start:]).lstrip("\n")


def list_docs(pid, kind):
    d = _doc_dir(pid, kind)
    out = []
    for fn in os.listdir(d):
        if fn.endswith(".md") and SLUG_RE.match(fn[:-3]):
            path = os.path.join(d, fn)
            with open(path, "r", encoding="utf-8") as f:
                title, tags, body = _parse_doc(f.read())
            out.append({"id": fn[:-3], "title": title or fn[:-3], "tags": tags,
                        "chars": len(body), "updated": os.path.getmtime(path)})
    out.sort(key=lambda x: plain(x["title"]))
    return out


def get_doc(pid, kind, did):
    path = os.path.join(_doc_dir(pid, kind), _check_slug(did, "página") + ".md")
    if not os.path.isfile(path):
        raise LabError("Página não encontrada.")
    with open(path, "r", encoding="utf-8") as f:
        title, tags, body = _parse_doc(f.read())
    return {"id": did, "title": title or did, "tags": tags, "body": body}


def save_doc(pid, kind, data):
    title = (data.get("title") or "").strip().replace("\n", " ")[:120]
    if not title:
        raise LabError("Dê um título à página.")
    body = (data.get("body") or "")[:200000]
    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = tags.split(",")
    tags = [re.sub(r"[,\n]", " ", t).strip()[:30] for t in tags if t and t.strip()][:12]
    with _lock:
        get_project(pid)
        d = _doc_dir(pid, kind)
        did = data.get("id")
        if did:
            _check_slug(did, "página")
        else:
            did = _unique(slugify(title, "pagina"), {fn[:-3] for fn in os.listdir(d)})
        text = f"# {title}\n" + (f"tags: {', '.join(tags)}\n" if tags else "") + "\n" + body
        with open(os.path.join(d, did + ".md"), "w", encoding="utf-8") as f:
            f.write(text)
        p = get_project(pid)
        _save_project(p)
        return get_doc(pid, kind, did)


def delete_doc(pid, kind, did):
    path = os.path.join(_doc_dir(pid, kind), _check_slug(did, "página") + ".md")
    if not os.path.isfile(path):
        raise LabError("Página não encontrada.")
    os.remove(path)


# ---------------------------------------------------------------- conversa do projeto

def get_chat(pid):
    get_project(pid)
    data = _read_json(os.path.join(project_dir(pid), "conversa.json"), {})
    return [m for m in data.get("messages", []) if isinstance(m, dict)]


def save_chat(pid, messages):
    _write_json(os.path.join(project_dir(pid), "conversa.json"), {"messages": messages[-MAX_CHAT_KEEP:]})


# ---------------------------------------------------------------- fichas de personagem (formato do Studio)

def characters_file():
    return (os.environ.get("MEGGIDO_STUDIO_JSON") or "").strip() or default_studio_characters_file()


def char_image_dir():
    d = os.path.join(os.path.dirname(characters_file()), "personagens")
    os.makedirs(d, exist_ok=True)
    return d


CHAR_IMG_RE = re.compile(r"^[a-z0-9_]+_\d+\.(png|jpg|webp)$")


def list_characters():
    data = _read_json(characters_file(), {})
    return [c for c in data.get("characters", []) if isinstance(c, dict) and c.get("id") and c.get("name")]


def _save_characters(items):
    items.sort(key=lambda c: plain(c.get("name", "")))
    _write_json(characters_file(), {"characters": items})


def char_image_path(name):
    if not name or not CHAR_IMG_RE.match(name):
        return None
    p = os.path.join(char_image_dir(), name)
    return p if os.path.isfile(p) else None


def save_character(data, project_id=None):
    """Cria/atualiza a ficha mantendo os campos que o Studio usa (e qualquer outro que já exista)."""
    name = (data.get("name") or "").strip()[:60]
    if not name:
        raise LabError("Dê um nome ao personagem.")
    with _lock:
        items = list_characters()
        cid = data.get("id")
        existing = next((c for c in items if c["id"] == cid), None) if cid else None
        if cid and not existing:
            raise LabError("Ficha não encontrada.")
        if not existing:
            cid = _unique(slugify(name, "personagem")[:30], {c["id"] for c in items})
        entry = dict(existing or {"id": cid, "created": time.time(), "images": [], "lora": "", "lora_weight": 0.8})
        aliases = data.get("aliases") or []
        if isinstance(aliases, str):
            aliases = aliases.split(",")
        images = list(entry.get("images") or [])
        for rm in data.get("remove_images") or []:
            if rm in images:
                images.remove(rm)
                path = char_image_path(rm)
                if path:
                    os.remove(path)
        new = [u for u in (data.get("new_images") or []) if u]
        if len(images) + len(new) > MAX_CHAR_IMAGES:
            raise LabError(f"Cada ficha guarda até {MAX_CHAR_IMAGES} imagens.")
        used = {int(re.search(r"_(\d+)\.", i).group(1)) for i in images if re.search(r"_(\d+)\.", i)}
        for u in new:
            m = re.match(r"^data:image/(png|jpeg|webp);base64,(.+)$", u, re.S)
            if not m:
                raise LabError("Imagem inválida (use PNG, JPG ou WEBP).")
            raw = base64.b64decode(m.group(2))
            if len(raw) > 8 * 1024 * 1024:
                raise LabError("Imagem muito grande (máx. 8 MB).")
            k = 1
            while k in used:
                k += 1
            used.add(k)
            fname = f"{cid}_{k}.{'jpg' if m.group(1) == 'jpeg' else m.group(1)}"
            with open(os.path.join(char_image_dir(), fname), "wb") as f:
                f.write(raw)
            images.append(fname)
        entry.update(
            name=name,
            aliases=[a.strip()[:40] for a in aliases if a and a.strip()][:8],
            look=(data.get("look") or "").strip()[:2000],
            notes=(data.get("notes") or "").strip()[:2000],
            trigger=slugify(data.get("trigger") or "", "")[:60] if data.get("trigger") else entry.get("trigger", ""),
            images=images,
            updated=time.time(),
        )
        items = [c for c in items if c["id"] != cid] + [entry]
        _save_characters(items)
    if project_id:
        link_character(project_id, cid, True)
    return entry


def delete_character(cid):
    with _lock:
        items = list_characters()
        c = next((x for x in items if x["id"] == cid), None)
        if not c:
            raise LabError("Ficha não encontrada.")
        for name in c.get("images") or []:
            path = char_image_path(name)
            if path:
                os.remove(path)
        _save_characters([x for x in items if x["id"] != cid])
        for p in list_projects():
            if cid in p.get("characters", []):
                p["characters"].remove(cid)
                _save_project(p)


def link_character(pid, cid, linked=True):
    with _lock:
        p = get_project(pid)
        ids = [i for i in p["characters"] if i != cid]
        if linked:
            ids.append(cid)
        p["characters"] = ids
        return _save_project(p)


# ---------------------------------------------------------------- contexto para a IA

def build_context(pid, budget=90000):
    """Texto de sistema com tudo o que é fixo no projeto: descrição, instruções, fichas, lore e anexos fixados.
    Corta cada parte para caber no orçamento e diz o que ficou de fora."""
    p = get_project(pid)
    parts = [f"Você é o assistente do projeto criativo \"{p['name']}\" (quadrinhos, histórias e lore). "
             "Responda em português do Brasil. Use o material abaixo como verdade do universo; se algo não "
             "estiver nele, diga que é sugestão nova."]
    if p.get("description"):
        parts.append("## Sobre o projeto\n" + p["description"])
    if p.get("instructions"):
        parts.append("## Instruções fixas\n" + p["instructions"])
    chars = [c for c in list_characters() if c["id"] in p["characters"]]
    if chars:
        lines = ["## Personagens"]
        for c in chars:
            alias = f" (também: {', '.join(c.get('aliases') or [])})" if c.get("aliases") else ""
            lines.append(f"- **{c['name']}**{alias}: {c.get('look') or '(sem descrição visual)'}"
                         + (f"\n  Notas: {c['notes']}" if c.get("notes") else ""))
        parts.append("\n".join(lines))
    used = sum(len(x) for x in parts)
    left_out = []

    def add(title, text):
        nonlocal used
        room = budget - used
        if room < 500:
            left_out.append(title)
            return
        if len(text) > room:
            text = text[:room] + "\n[...cortado para caber...]"
        parts.append(f"## {title}\n{text}")
        used += len(text) + len(title) + 4

    for d in list_docs(pid, "lore"):
        doc = get_doc(pid, "lore", d["id"])
        add(f"Lore: {doc['title']}", doc["body"])
    for a in p["attachments"]:
        if a.get("pinned"):
            text = attachment_text(pid, a["id"])
            if text:
                add(f"Anexo: {a.get('name') or a['id']} ({a['type']})", text)
    if left_out:
        parts.append("(Não couberam no contexto: " + ", ".join(left_out) + ".)")
    return "\n\n".join(parts), {"chars": sum(len(x) for x in parts), "left_out": left_out}


# ---------------------------------------------------------------- configurações do Lab

DEFAULT_SETTINGS = {
    "lab_name": "BiazziTech LoRA Lab",
    "default_style_trigger": "my_style",
    "character_trigger_suffix": "_char",
    "studio_url": "",
    "drive_path_hint": "datasets/processed",
    "input_path_hint": "datasets/raw",
    "notebook_path": "notebooks/Treinar_LoRA_Colab.ipynb",
    "style_presets": None,
    "style_references": None,
}


def settings_file():
    return os.path.join(data_dir(), "lab_settings.json")


def _default_style_data():
    try:
        from . import presets_90s
        return dict(presets_90s.STYLE_PRESETS), dict(presets_90s.CLASSIC_REFERENCES)
    except Exception:
        return {}, {}


def get_settings():
    saved = _read_json(settings_file(), {})
    if not isinstance(saved, dict):
        saved = {}
    out = dict(DEFAULT_SETTINGS)
    for k in ("lab_name", "default_style_trigger", "character_trigger_suffix",
              "studio_url", "drive_path_hint", "input_path_hint", "notebook_path"):
        if k in saved and saved[k] is not None:
            out[k] = str(saved[k]).strip()
    if not out["lab_name"]:
        out["lab_name"] = DEFAULT_SETTINGS["lab_name"]
    if not out["default_style_trigger"]:
        out["default_style_trigger"] = DEFAULT_SETTINGS["default_style_trigger"]

    def_presets, def_refs = _default_style_data()
    sp = saved.get("style_presets")
    sr = saved.get("style_references")
    out["style_presets"] = sp if isinstance(sp, dict) else def_presets
    out["style_references"] = sr if isinstance(sr, dict) else def_refs
    return out


def save_settings(data):
    if not isinstance(data, dict):
        raise LabError("Dados de configuração inválidos.")
    cur = get_settings()
    for k, limit in (("lab_name", 80), ("default_style_trigger", 40), ("character_trigger_suffix", 20),
                     ("studio_url", 200), ("drive_path_hint", 240), ("input_path_hint", 240),
                     ("notebook_path", 240)):
        if k in data:
            cur[k] = str(data[k] or "").strip()[:limit]
    if not cur["lab_name"]:
        cur["lab_name"] = DEFAULT_SETTINGS["lab_name"]
    if not cur["default_style_trigger"]:
        cur["default_style_trigger"] = DEFAULT_SETTINGS["default_style_trigger"]
    if "style_presets" in data:
        if not isinstance(data["style_presets"], dict):
            raise LabError("style_presets deve ser um objeto JSON.")
        cur["style_presets"] = data["style_presets"]
    if "style_references" in data:
        if not isinstance(data["style_references"], dict):
            raise LabError("style_references deve ser um objeto JSON.")
        cur["style_references"] = data["style_references"]
    _write_json(settings_file(), cur)
    return cur

