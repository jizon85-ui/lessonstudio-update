# -*- coding: utf-8 -*-
"""업데이트 시험(인터넷·화면 없이).  python3 tools/t_update.py

가짜 저장소를 띄우고 동시 실행, 다시 쓰기, 깨진 파일, 되돌림 방지, 중간에 꺼진 경우를 본다.
"""
import hashlib, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import updater

NOW = "2026.1.1.1"
CHILD = "import sys,json; sys.path.insert(0,sys.argv[1]); import updater; print(json.dumps(updater.check(sys.argv[2],sys.argv[3],2,sys.argv[4])))"


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


class UpdateTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = pathlib.Path(box.name)
        self.base = self.root / "update"
        self.served, self.gets, self.delay = {}, [], 0.02
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.split("?")[0].lstrip("/")
                test.gets.append(path)
                time.sleep(test.delay)
                data = test.served.get(path)
                self.send_response(200 if data is not None else 404)
                self.end_headers()
                self.wfile.write(data or b"")

            def log_message(self, *a):
                pass
        server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = "http://127.0.0.1:%d/" % server.server_port
        self.publish("2026.1.1.2")

    def publish(self, version):
        files = {n: (n + version).encode() * 500 for n in updater.NEEDED}
        files["version.json"] = json.dumps({"version": version, "exe": 2}).encode()
        self.served.update({"app/" + n: d for n, d in files.items()})
        self.served["manifest.json"] = json.dumps({"version": version, "exe": 2, "min_exe": 2, "notes": "n", "files": {
            n: {"sha256": hashlib.sha256(d).hexdigest()} for n, d in files.items()}}).encode()

    def check(self, running=NOW, **kw):
        return updater.check(running, self.root, 2, self.url, **kw)

    def downloads(self):
        return sum(g.startswith("app/") for g in self.gets)

    def assertStaged(self, version):
        self.assertEqual(updater.staged(self.root, NOW), self.base / version)
        self.assertEqual((self.base / version / "studio.py").read_bytes(), self.served["app/studio.py"])
        self.assertEqual([p.name for p in self.base.glob("*.tmp")], [])

    def test_threads_together(self):
        got = []
        ts = [threading.Thread(target=lambda: got.append(self.check())) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(got, [{"ready": "2026.1.1.2", "notes": "n"}] * 8)
        self.assertEqual(self.downloads(), len(updater.NEEDED))     # 한 번만 받는다
        self.assertStaged("2026.1.1.2")

    def test_processes_together(self):
        ps = [subprocess.Popen([sys.executable, "-c", CHILD, str(APP), NOW, str(self.root), self.url], stdout=subprocess.PIPE)
              for _ in range(5)]
        got = [json.loads(p.communicate()[0]) for p in ps]
        self.assertEqual(got, [{"ready": "2026.1.1.2", "notes": "n"}] * 5)
        self.assertEqual(self.downloads(), len(updater.NEEDED))
        self.assertStaged("2026.1.1.2")

    def test_reuse_and_repair(self):
        self.check()
        self.gets.clear()
        self.assertIn("ready", self.check())
        self.assertEqual(self.downloads(), 0)
        (self.base / "current.json").write_text("{", encoding="utf-8")      # 가리키는 파일만 깨짐: 다시 받지 않고 고친다
        self.assertIn("ready", self.check())
        self.assertEqual(self.downloads(), 0)
        self.assertStaged("2026.1.1.2")
        (self.base / "2026.1.1.2" / "studio.py").write_bytes(b"broken")     # 내용이 깨짐: 다시 받는다
        self.assertIn("ready", self.check())
        self.assertStaged("2026.1.1.2")

    def test_failure_keeps_old(self):
        self.check()
        self.publish("2026.1.1.3")
        good, self.served["app/studio.py"] = self.served["app/studio.py"], b"bad"
        self.assertEqual(self.check(), {"failed": True})
        self.assertEqual(updater.staged(self.root, NOW).name, "2026.1.1.2")
        self.assertEqual([p.name for p in self.base.glob("*.tmp")], [])
        self.served["app/studio.py"] = good
        with mock.patch.object(updater, "_set_current", side_effect=OSError):
            self.assertEqual(self.check(), {"failed": True})
        self.assertEqual(updater.staged(self.root, NOW).name, "2026.1.1.2")
        self.assertIn("ready", self.check())
        self.assertStaged("2026.1.1.3")

    def test_stale_manifest_does_not_go_back(self):
        old = dict(self.served)
        self.publish("2026.1.1.10")
        self.check()
        self.served.update(old)
        self.assertEqual(self.check()["ready"], "2026.1.1.10")
        self.assertEqual(updater.staged(self.root, NOW).name, "2026.1.1.10")
        updater.mark_bad(self.root, "2026.1.1.10")      # 새것이 고장 났으면 그 아래 버전을 받는다
        self.assertEqual(self.check()["ready"], "2026.1.1.2")
        self.assertStaged("2026.1.1.2")

    def test_busy(self):
        with updater._locked(self.base, 1):
            self.assertEqual(self.check(wait=0.3), {"busy": True})
        self.assertIn("ready", self.check(wait=0))

    def test_killed_holder_and_leftovers(self):
        code = ("import sys,pathlib,time; sys.path.insert(0,sys.argv[1]); import updater\n"
                "b=pathlib.Path(sys.argv[2])\nwith updater._locked(b,1):\n"
                " (b/'2026.1.1.2-dead.tmp').mkdir(); (b/'current-dead.tmp').write_text('x'); print('go',flush=True); time.sleep(60)")
        p = subprocess.Popen([sys.executable, "-c", code, str(APP), str(self.base)], stdout=subprocess.PIPE)
        p.stdout.readline()
        self.assertEqual(self.check(wait=0), {"busy": True})
        p.kill()
        p.communicate()
        self.assertIn("ready", self.check(wait=2))
        self.assertStaged("2026.1.1.2")

    def test_clean_keeps_previous(self):
        for n in (2, 3, 4):
            self.publish("2026.1.1.%d" % n)
            self.check()
        self.assertEqual(sorted(p.name for p in self.base.iterdir() if p.is_dir()), ["2026.1.1.3", "2026.1.1.4"])


if __name__ == "__main__":
    unittest.main()
