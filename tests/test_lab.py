"""Testes do LoRA Lab (só biblioteca padrão: rodam sem OpenCV/Pillow)."""

import base64
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from meggido_lora import lab_sources as sources
from meggido_lora import lab_store as store


class LabBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "projetos")
        self.chars = os.path.join(self.tmp.name, "studio", "personagens.json")
        os.makedirs(os.path.dirname(self.chars))
        with open(self.chars, "w", encoding="utf-8") as f:
            json.dump({"characters": [{"id": "Alex", "name": "Alex Silva", "aliases": ["Dan"],
                                       "look": "young man, glasses", "images": [], "lora": "x.safetensors",
                                       "lora_weight": 0.7, "trigger": "Alex_my_style", "extra": "mantido"}]}, f)
        self.env = mock.patch.dict(os.environ, {"MEGGIDO_LAB_HOME": self.home, "MEGGIDO_STUDIO_JSON": self.chars})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class StoreTest(LabBase):
    def test_project_docs_attachments_and_context(self):
        p = store.save_project({"name": "Projeto Exemplo", "description": "Fantasia sombria."})
        self.assertEqual(p["id"], "projeto_exemplo")
        p2 = store.save_project({"name": "Projeto Exemplo 2"})
        self.assertEqual(p2["id"], "projeto_exemplo_2")

        doc = store.save_doc(p["id"], "lore", {"title": "Cidade de Pedra", "tags": "lugar, norte",
                                                "body": "Fica ao norte. Ver [[Alex]]."})
        self.assertEqual(doc["tags"], ["lugar", "norte"])
        self.assertEqual(store.list_docs(p["id"], "lore")[0]["title"], "Cidade de Pedra")

        data = "data:text/markdown;base64," + base64.b64encode("# Roteiro\nCena 1".encode()).decode()
        a = store.add_attachment(p["id"], "file", "roteiro.md", "", data)
        text, detail, _ = sources.read_attachment("file", a["source"], store.stored_file_path(p["id"], a), a["source"])
        store.set_attachment_text(p["id"], a["id"], text, detail)

        store.link_character(p["id"], "Alex")
        ctx, stats = store.build_context(p["id"])
        for piece in ("Fantasia sombria", "Cidade de Pedra", "Cena 1", "Alex Silva", "young man, glasses"):
            self.assertIn(piece, ctx)
        self.assertEqual(stats["left_out"], [])

        store.update_attachment(p["id"], a["id"], pinned=False)
        self.assertNotIn("Cena 1", store.build_context(p["id"])[0])

        store.delete_attachment(p["id"], a["id"])
        self.assertEqual(store.get_project(p["id"])["attachments"], [])

    def test_context_budget_cuts_and_reports(self):
        p = store.save_project({"name": "Grande"})
        for i in range(3):
            store.save_doc(p["id"], "lore", {"title": f"Parte {i}", "body": "x" * 5000})
        ctx, stats = store.build_context(p["id"], budget=8000)
        self.assertLessEqual(len(ctx), 9000)
        self.assertTrue(stats["left_out"])

    def test_invalid_ids_are_rejected(self):
        with self.assertRaises(store.LabError):
            store.get_project("../fora")
        p = store.save_project({"name": "X"})
        with self.assertRaises(store.LabError):
            store.get_doc(p["id"], "lore", "..\\..\\segredo")
        with self.assertRaises(store.LabError):
            store.add_attachment(p["id"], "url", "file:///c:/windows", "")

    def test_character_save_keeps_studio_fields(self):
        c = store.save_character({"id": "Alex", "name": "Alex Silva", "aliases": "Dan, Danny", "look": "older"})
        self.assertEqual(c["lora"], "x.safetensors")
        self.assertEqual(c["extra"], "mantido")
        self.assertEqual(c["aliases"], ["Dan", "Danny"])
        p = store.save_project({"name": "Projeto"})
        novo = store.save_character({"name": "Sam", "look": "red hair"}, project_id=p["id"])
        self.assertEqual(novo["id"], "sam")
        self.assertIn("sam", store.get_project(p["id"])["characters"])
        store.delete_character("sam")
        self.assertNotIn("sam", store.get_project(p["id"])["characters"])
        self.assertEqual([c["id"] for c in store.list_characters()], ["Alex"])


class SourcesTest(unittest.TestCase):
    def test_folder_reads_readme_first_and_skips_git(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, ".git"))
            os.makedirs(os.path.join(d, "lore"))
            for rel, txt in {"README.md": "leia", "lore/reino.md": "reino", ".git/config": "nao",
                             "imagem.png": "\x89PNG"}.items():
                with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                    f.write(txt)
            text, detail, included = sources.read_folder(d)
        self.assertEqual(included[0], "README.md")
        self.assertIn("lore/reino.md", included)
        self.assertNotIn("config", text)
        self.assertIn("imagem.png", text)  # aparece na árvore, sem conteúdo

    def test_html_to_text(self):
        title, text = sources.html_to_text("<html><head><title>T</title><style>x{}</style></head>"
                                           "<body><h1>Oi</h1><script>bad()</script><p>a &amp; b</p></body></html>")
        self.assertEqual(title, "T")
        self.assertIn("# Oi", text)
        self.assertIn("a & b", text)
        self.assertNotIn("bad", text)

    def test_parse_github(self):
        self.assertEqual(sources.parse_github("https://github.com/dono/repo.git"),
                         {"owner": "dono", "repo": "repo", "branch": "", "path": ""})
        self.assertEqual(sources.parse_github("https://github.com/dono/repo/tree/dev/lore/norte")["path"], "lore/norte")
        self.assertIsNone(sources.parse_github("https://gitlab.com/dono/repo"))

    def test_github_reader_with_fake_api(self):
        calls = []

        def fake_get(url, headers=None, timeout=25):
            calls.append(url)
            if url.endswith("/repos/dono/repo"):
                return json.dumps({"default_branch": "main", "description": "Lore"}).encode(), "application/json"
            if "/git/trees/" in url:
                return json.dumps({"tree": [{"path": "README.md", "type": "blob"},
                                            {"path": "lore/a.md", "type": "blob"},
                                            {"path": "art/x.png", "type": "blob"}]}).encode(), "application/json"
            if "contents/README.md" in url:
                return b"# Repo", "text/plain"
            if "contents/lore/a.md" in url:
                return b"Lore A", "text/plain"
            raise AssertionError(url)

        with mock.patch.object(sources, "http_get", fake_get), mock.patch.object(sources, "_env_token", lambda n: ""):
            text, detail, included = sources.read_github("https://github.com/dono/repo")
        self.assertEqual(included, ["README.md", "lore/a.md"])
        self.assertIn("Lore A", text)
        self.assertIn("art/x.png", text)
        self.assertIn("branch main", detail)

    def test_drive_folder_link_explains_alternative(self):
        with self.assertRaises(sources.SourceError) as e:
            sources.read_url("https://drive.google.com/drive/folders/abc")
        self.assertIn("Meu Drive", str(e.exception))


class FakeStudio(BaseHTTPRequestHandler):
    last = None

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._send({"ok": True})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeStudio.last = (self.path, body)
        if self.path == "/v1/chat/completions":
            self._send({"model": "fake/model", "choices": [{"message": {"content": "Resposta **ok**"}}]})
        else:
            self._send({"ok": True, "kind": "panels", "panels": [{"prompt": "p1"}]})

    def _send(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ServerTest(LabBase):
    def setUp(self):
        super().setUp()
        import lab_server
        self.lab = lab_server
        self.studio = ThreadingHTTPServer(("127.0.0.1", 0), FakeStudio)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), lab_server.Handler)
        for s in (self.studio, self.srv):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.env2 = mock.patch.dict(os.environ, {"STUDIO_URL": f"http://127.0.0.1:{self.studio.server_address[1]}"})
        self.env2.start()

    def tearDown(self):
        self.env2.stop()
        for s in (self.studio, self.srv):
            s.shutdown()
            s.server_close()
        super().tearDown()

    def post(self, path, body, lab_header=True, origin=None):
        headers = {"Content-Type": "application/json"}
        if lab_header:
            headers["X-Lab"] = "1"
        if origin:
            headers["Origin"] = origin
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return json.loads(r.read())

    def test_post_needs_lab_header_and_same_origin(self):
        self.assertEqual(self.post("/api/project", {"action": "save", "name": "A"}, lab_header=False)[0], 403)
        self.assertEqual(self.post("/api/project", {"action": "save", "name": "A"}, origin="https://mal.example")[0], 403)
        self.assertEqual(self.post("/api/project", {"action": "save", "name": "A"})[0], 200)

    def test_flow_project_folder_chat_and_page_assist(self):
        _, d = self.post("/api/project", {"action": "save", "name": "Projeto", "description": "Anos 90."})
        pid = d["project"]["id"]
        folder = os.path.join(self.tmp.name, "drive")
        os.makedirs(folder)
        with open(os.path.join(folder, "notas.md"), "w", encoding="utf-8") as f:
            f.write("Segredo do volume 2")
        code, d = self.post("/api/attachment", {"action": "add", "project": pid, "type": "folder", "source": folder})
        self.assertEqual(code, 200)
        self.assertEqual(d["attachment"]["status"], "ok")

        code, d = self.post("/api/chat", {"project": pid, "message": "Quem é o vilão?"})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["reply"], "Resposta **ok**")
        path, sent = FakeStudio.last
        self.assertEqual(path, "/v1/chat/completions")
        self.assertIn("Segredo do volume 2", sent["messages"][0]["content"])
        self.assertEqual(len(self.get(f"/api/chat?project={pid}")["messages"]), 2)

        self.post("/api/doc", {"action": "save", "project": pid, "kind": "pagina", "title": "Página 1",
                               "body": "QUADRO 1 — Dan corre."})
        code, d = self.post("/api/pages/assist", {"project": pid, "id": "pagina_1"})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["result"]["panels"][0]["prompt"], "p1")
        self.assertIn("QUADRO 1", FakeStudio.last[1]["text"])

        state = self.get("/api/state")
        self.assertTrue(state["studio"]["online"])
        self.assertEqual(state["projects"][0]["id"], pid)

    def test_prep_installs_libs_when_venv_is_incomplete(self):
        folder = os.path.join(self.tmp.name, "paginas")
        os.makedirs(folder)
        req = {"input": folder, "trigger": "my_style", "extract_panels": True}
        fake_py = os.path.join(self.tmp.name, "venv", "Scripts", "python.exe")
        with mock.patch.object(self.lab, "venv_python", return_value=fake_py),                 mock.patch.object(self.lab, "venv_ready", return_value=False):
            titles = [t for t, _ in self.lab.prep_steps(req)]
        self.assertEqual(len(titles), 2)  # python.exe existe: só instala as bibliotecas e prepara
        self.assertIn("Instalando", titles[0])
        with mock.patch.object(self.lab, "venv_python", return_value=None),                 mock.patch.object(self.lab, "venv_ready", return_value=False):
            self.assertEqual(len(self.lab.prep_steps(req)), 3)  # cria, instala, prepara
        with mock.patch.object(self.lab, "venv_python", return_value=fake_py),                 mock.patch.object(self.lab, "venv_ready", return_value=True):
            steps = self.lab.prep_steps(req)
        self.assertEqual(len(steps), 1)
        self.assertIn("--extract-panels", steps[0][1])

    def test_static_ui_served(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"LoRA Lab", r.read())
        with urllib.request.urlopen(self.base + "/lab/lab.js") as r:
            self.assertEqual(r.status, 200)

    def test_settings_get_save_reset(self):
        s0 = self.get("/api/settings")["settings"]
        self.assertEqual(s0["lab_name"], "BiazziTech LoRA Lab")
        code, d = self.post("/api/settings", {
            "lab_name": "Meu Lab Custom",
            "default_style_trigger": "custom_90s",
            "style_presets": {"custom": {"positive_prefix": "1990s anime", "artist_blend": ""}},
            "style_references": {"obra_x": {"obra": "Obra X", "tags": "cel shading", "artist_hint": ""}},
        })
        self.assertEqual(code, 200, d)
        self.assertEqual(d["settings"]["lab_name"], "Meu Lab Custom")
        self.assertEqual(self.get("/api/state")["settings"]["default_style_trigger"], "custom_90s")
        self.assertIn("obra_x", self.get("/api/settings")["settings"]["style_references"])
        code, d = self.post("/api/settings", {"action": "reset"})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["settings"]["lab_name"], "BiazziTech LoRA Lab")


if __name__ == "__main__":
    unittest.main()
