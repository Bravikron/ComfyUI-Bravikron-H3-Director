"""Run with ComfyUI's Python. No live model or network required."""
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from aiohttp import web

pkg = types.ModuleType("writer_test")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
server = types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(routes=web.RouteTableDef())))
with patch.dict(sys.modules, {"writer_test": pkg, "server": server, "folder_paths": types.SimpleNamespace()}):
    from writer_test import director_local as writer, director_downloads as downloads


class TestWriter(unittest.IsolatedAsyncioTestCase):
    def test_catalog(self):
        default = "qwen3vl_4b_fp8_scaled.safetensors"
        self.assertEqual(downloads.entry(default)["folder"], "text_encoders")
        self.assertTrue(writer.encoder(default))
        self.assertFalse(writer.encoder("qwen_3_4b.safetensors"))
        self.assertIsNone(writer.encoder("qwen3vl_32b_minimax_h3.safetensors"))
        for name in downloads.CATALOG:
            downloads.entry(name)
        with self.assertRaises(ValueError):
            writer.photo("H3Director/../photo.png")

    def test_loopback(self):
        req = types.SimpleNamespace(host="127.0.0.1:8188", remote="127.0.0.1", headers={"X-Director":"writer"})
        self.assertTrue(writer.local(req, "writer"))
        self.assertFalse(writer.local(req))
        req.headers["Origin"] = "https://example.com"
        self.assertFalse(writer.local(req, "writer"))

    async def test_providers(self):
        calls = []

        async def fake(client, provider, path, body=None, timeout=4):
            calls.append((path, body))
            if path == "/api/tags":
                return {"models":[{"name":"remote-cloud"}, {"name":"demo"}, {"name":"alias"}]}
            if path == "/api/show":
                return {"capabilities":["vision","completion"], "remote_host":"remote" if body["model"]=="alias" else ""}
            if path == "/api/v1/models":
                return {"models":[{"type":"llm","key":"demo","capabilities":{"vision":True},
                                   "loaded_instances":[{"id":"instance"}]}]}
            if path == "/api/chat":
                return {"message":{"content":"Hello"}}
            if path == "/v1/chat/completions":
                return {"choices":[{"message":{"content":"Hello"}}]}
            self.assertEqual(path, "/api/v1/models/unload")

        with patch.object(writer, "call", fake), patch.object(writer, "photo", lambda f:f):
            for provider in writer.PORTS:
                items = await writer.discover(None, provider)
                self.assertEqual([r["name"] for r in items], ["demo"])
                data = dict(provider=provider, model="demo", images=["A","B"], seed=74, prompt="Idea")
                self.assertEqual(await writer.generate(None, data), "Hello")
                if provider == "Ollama":
                    body = calls[-1][1]
                    self.assertEqual(body["keep_alive"], 0)
                    self.assertEqual(body["messages"][0]["images"], ["A","B"])
                    options = body["options"]
                else:
                    self.assertEqual(calls[-1], ("/api/v1/models/unload", {"instance_id":"instance"}))
                    options = calls[-2][1]
                    self.assertEqual([c["image_url"]["url"][-1] for c in options["messages"][0]["content"][:2]], ["A","B"])
                self.assertEqual((options["temperature"], options["repeat_penalty"], options["seed"]), (0.3,1,74))


if __name__ == "__main__":
    unittest.main()
