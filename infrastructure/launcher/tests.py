"""Проверки владения процессом и подтверждения готовности Windows-запуска."""
import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from infrastructure.launcher.start import ready
from infrastructure.launcher.windows_job import ServerJob


class ReadinessTests(unittest.TestCase):
    def test_readiness_requires_matching_nonce(self):
        class Health(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"ready": True, "nonce": "actual"}).encode())

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Health) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                state = {"port": server.server_port, "nonce": "foreign"}
                self.assertFalse(ready(state))
                state["nonce"] = "actual"
                self.assertTrue(ready(state))
            finally:
                server.shutdown()
                worker.join()

    def test_unreachable_server_is_not_ready(self):
        self.assertFalse(ready({"port": 0, "nonce": "unused"}))

    def test_job_close_terminates_only_assigned_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        job = ServerJob()
        try:
            job.assign(child)
            job.close()
            child.wait(timeout=10)
            self.assertIsNone(other.poll())
        finally:
            job.close()
            for process in (child, other):
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
