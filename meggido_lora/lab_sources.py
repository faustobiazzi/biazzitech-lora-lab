# -*- coding: utf-8 -*-
"""
Lê o conteúdo dos anexos fixos do LoRA Lab e devolve texto para a IA:

- arquivo enviado: .md/.txt/código direto; .docx/.pdf pelo extrator do BiazziTech AI Studio, se achado;
- pasta do PC (inclusive a do Google Drive sincronizado, ex.: H:\\Meu Drive\\...): árvore + textos;
- repositório do GitHub (https://github.com/dono/repo, ou .../tree/branch/subpasta): README e .md pela API;
  repositório privado precisa de GITHUB_TOKEN (variável de ambiente ou ~/.env);
- link comum: texto da página. Documento do Google Docs público vira texto pelo link de exportação.

Só biblioteca padrão.
"""

import html.parser
import importlib.util
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

MAX_TOTAL = 150_000          # caracteres guardados por anexo
MAX_FILE_CHARS = 60_000      # por arquivo dentro de pasta/repositório
MAX_FILES = 60               # arquivos lidos por pasta/repositório
MAX_DOWNLOAD = 5 * 1024 * 1024
TREE_LIMIT = 400
UA = "ProjetoLab/1.0"

TEXT_EXT = (".txt", ".md", ".markdown", ".csv", ".json", ".yml", ".yaml", ".py", ".gd", ".lua", ".cs",
            ".js", ".ts", ".html", ".xml", ".tscn", ".tres", ".ini", ".cfg", ".toml", ".rst", ".srt")
DOC_EXT = (".pdf", ".docx")
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pip_cache", ".godot", ".import", "dist", "build"}
# o que entra primeiro quando não cabe tudo: README e lore/roteiro antes de código
PRIORITY = (".md", ".markdown", ".txt", ".rst", ".docx", ".pdf")


class SourceError(Exception):
    pass


# ---------------------------------------------------------------- extrator de documentos do Studio

_extractor = None


def _studio_extractor():
    """Carrega o doc_extract.py do AI Studio (pasta irmã ou STUDIO_DIR). None se não achar."""
    global _extractor
    if _extractor is not None:
        return _extractor or None
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [os.environ.get("STUDIO_DIR") or "", os.path.join(os.path.dirname(here), "antigravity-ai-studio")]
    for d in candidates:
        path = os.path.join(d, "doc_extract.py") if d else ""
        if path and os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("studio_doc_extract", path)
            mod = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(mod)
                _extractor = mod
                return mod
            except Exception:
                pass
    _extractor = False
    return None


def decode_text(data):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def text_from_bytes(name, data):
    """(texto, aviso). Texto vazio para imagens e formatos que não dá para ler."""
    ext = os.path.splitext(name.lower())[1]
    if ext in TEXT_EXT or not ext:
        return decode_text(data)[:MAX_FILE_CHARS], ""
    if ext in IMG_EXT:
        return "", "imagem (fica guardada no projeto; não vira texto)"
    if ext in DOC_EXT:
        mod = _studio_extractor()
        if not mod:
            return "", "para ler .pdf/.docx, deixe o AI Studio na pasta ao lado (ou defina STUDIO_DIR)"
        try:
            text, warn = mod.extract(name, data)
            return (text or "")[:MAX_FILE_CHARS], warn or ""
        except Exception as e:
            return "", f"não consegui ler: {e}"
    return "", f"formato {ext} não vira texto"


def read_file(path, display_name=None):
    name = display_name or os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read(MAX_DOWNLOAD + 1)
    text, warn = text_from_bytes(name, data[:MAX_DOWNLOAD])
    return text, warn


# ---------------------------------------------------------------- pasta local

def _sorted_for_reading(paths):
    def key(p):
        low = p.lower()
        base = os.path.basename(low)
        ext = os.path.splitext(low)[1]
        return (0 if base.startswith("readme") else 1,
                PRIORITY.index(ext) if ext in PRIORITY else len(PRIORITY), low.count("/"), low)
    return sorted(paths, key=key)


def _pack(title_lines, files):
    """files: [(caminho_relativo, texto)]. Junta árvore + conteúdos até MAX_TOTAL."""
    out = list(title_lines)
    used = sum(len(x) + 1 for x in out)
    included = []
    for rel, text in files:
        if not text.strip():
            continue
        block = f"\n### {rel}\n{text.strip()}\n"
        if used + len(block) > MAX_TOTAL:
            room = MAX_TOTAL - used
            if room > 2000:
                out.append(block[:room] + "\n[...cortado...]")
                included.append(rel)
            break
        out.append(block)
        used += len(block)
        included.append(rel)
    return "\n".join(out), included


def read_folder(folder):
    if not os.path.isdir(folder):
        raise SourceError("A pasta não existe mais neste PC.")
    tree, readable = [], []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(files):
            rel = os.path.relpath(os.path.join(root, fn), folder).replace("\\", "/")
            if len(tree) < TREE_LIMIT:
                tree.append(rel)
            ext = os.path.splitext(fn.lower())[1]
            if ext in TEXT_EXT or ext in DOC_EXT:
                readable.append(rel)
    files = []
    for rel in _sorted_for_reading(readable)[:MAX_FILES]:
        try:
            text, _ = read_file(os.path.join(folder, rel))
        except OSError:
            continue
        files.append((rel, text))
    head = [f"Pasta: {folder}", "Arquivos:", *("- " + t for t in tree)]
    if len(tree) >= TREE_LIMIT:
        head.append("- (... mais arquivos)")
    text, included = _pack(head, files)
    return text, f"{len(tree)} arquivos, {len(included)} lidos", included


# ---------------------------------------------------------------- internet

def _env_token(name):
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    env = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".env")
    try:
        with open(env, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^\s*" + re.escape(name) + r"\s*=\s*(.+?)\s*$", line)
                if m:
                    return m.group(1).strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def http_get(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(MAX_DOWNLOAD + 1)
            ctype = resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        raise SourceError(f"{url} respondeu {e.code}.") from None
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"Não consegui acessar {url}: {getattr(e, 'reason', e)}") from None
    if len(data) > MAX_DOWNLOAD:
        data = data[:MAX_DOWNLOAD]
    return data, ctype


GH_RE = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(?:tree|blob)/([^/]+)(?:/(.*))?)?/?$", re.I)


def parse_github(url):
    m = GH_RE.match(url.strip())
    if not m:
        return None
    owner, repo, branch, sub = m.groups()
    return {"owner": owner, "repo": repo, "branch": branch or "", "path": (sub or "").strip("/")}


def read_github(url):
    info = parse_github(url)
    if not info:
        raise SourceError("Use um link do tipo https://github.com/dono/repositorio (ou .../tree/branch/pasta).")
    token = _env_token("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api = f"https://api.github.com/repos/{info['owner']}/{info['repo']}"
    try:
        meta = json.loads(http_get(api, headers)[0])
    except SourceError as e:
        if "404" in str(e):
            raise SourceError("Repositório não encontrado. Se for privado, coloque GITHUB_TOKEN no ~/.env.") from None
        raise
    branch = info["branch"] or meta.get("default_branch") or "main"
    tree = json.loads(http_get(f"{api}/git/trees/{urllib.parse.quote(branch)}?recursive=1", headers)[0])
    prefix = info["path"] + "/" if info["path"] else ""
    paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob" and t["path"].startswith(prefix)]
    readable = [p for p in paths if os.path.splitext(p.lower())[1] in TEXT_EXT + DOC_EXT
                and not any(part in SKIP_DIRS for part in p.split("/"))]
    files = []
    raw_headers = dict(headers, Accept="application/vnd.github.raw")
    for p in _sorted_for_reading(readable)[:MAX_FILES]:
        try:
            data, _ = http_get(f"{api}/contents/{urllib.parse.quote(p)}?ref={urllib.parse.quote(branch)}", raw_headers)
        except SourceError:
            continue
        text, _ = text_from_bytes(p, data)
        files.append((p[len(prefix):], text))
    head = [f"Repositório GitHub: {info['owner']}/{info['repo']} (branch {branch}"
            + (f", pasta {info['path']}" if info["path"] else "") + ")"]
    if meta.get("description"):
        head.append("Descrição: " + meta["description"])
    head += ["Arquivos:", *("- " + p[len(prefix):] for p in paths[:TREE_LIMIT])]
    text, included = _pack(head, files)
    private = " (privado)" if meta.get("private") else ""
    return text, f"{len(paths)} arquivos{private}, {len(included)} lidos, branch {branch}", included


class _HTMLText(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self._in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.out.append("#" * int(tag[1]) + " ")
        if tag == "li":
            self.out.append("- ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def html_to_text(raw):
    p = _HTMLText()
    p.feed(raw)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.out))
    text = re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", text)
    return p.title.strip(), text.strip()


GDOC_RE = re.compile(r"^https?://docs\.google\.com/document/d/([\w-]+)", re.I)
GDRIVE_FOLDER_RE = re.compile(r"^https?://drive\.google\.com/drive/(?:u/\d+/)?folders/", re.I)


def read_url(url):
    if GDRIVE_FOLDER_RE.match(url):
        raise SourceError("Pasta do Google Drive pelo link não dá para ler sem login. Use 'Pasta do PC' "
                          "apontando para a pasta sincronizada (ex.: H:\\Meu Drive\\...).")
    m = GDOC_RE.match(url)
    if m:
        url = f"https://docs.google.com/document/d/{m.group(1)}/export?format=txt"
    data, ctype = http_get(url)
    name = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
    if "html" in ctype.lower() or data.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        title, text = html_to_text(decode_text(data))
        detail = title[:80] or "página"
    elif "pdf" in ctype.lower():
        text, warn = text_from_bytes(name or "arquivo.pdf", data)
        detail = warn or "PDF"
    else:
        text, warn = text_from_bytes(name or "texto.txt", data)
        detail = warn or (ctype.split(";")[0] or "texto")
    if not text.strip():
        raise SourceError("A página não tem texto que dê para ler (pode precisar de login ou de JavaScript).")
    return f"Fonte: {url}\n\n" + text[:MAX_TOTAL], detail, []


def read_attachment(kind, source, stored_path=None, display_name=None):
    """(texto, detalhe, arquivos_lidos)."""
    if kind == "file":
        if not stored_path:
            raise SourceError("O arquivo do anexo sumiu.")
        text, warn = read_file(stored_path, display_name)
        return text, warn or f"{len(text)} caracteres", []
    if kind == "folder":
        return read_folder(source)
    if kind == "github":
        return read_github(source)
    if kind == "url":
        if parse_github(source):
            return read_github(source)
        return read_url(source)
    raise SourceError("Tipo de anexo inválido.")
