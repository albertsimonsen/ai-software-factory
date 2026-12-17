import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import runner as r


TASK = dict(issue_number=3, specification="Build a widget", feedback="")
DONE = dict(status="DONE", summary="Built", question="", test_results="Passed")


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(r, "RESULTS", self.root / "results"))
        self.enterContext(patch.dict(os.environ, {r.TOKEN: "test"}))
        self.client = r.app.test_client()
        self.client.environ_base["HTTP_AUTHORIZATION"] = "Bearer test"

    def test_auth(self):
        client = r.app.test_client()
        self.assertEqual(client.get("/health").json, dict(status="ok", busy=False))
        for url in ("/start", "/results", "/results/00000000-0000-0000-0000-000000000000/ack"):
            response = client.open(url, method="GET" if url == "/results" else "POST")
            self.assertEqual(response.status_code, 401)
        self.assertEqual(client.get("/results", headers={"Authorization": "Bearer wrong"}).status_code, 401)

    def test_invalid(self):
        cases = [[], {}, dict(TASK, specification=" "), dict(TASK, feedback=None),
                 dict(TASK, branch="main")]
        cases.extend(dict(TASK, issue_number=n) for n in (True, 0, -2, "3", 3.5))
        for value in cases:
            self.assertEqual(self.client.post("/start", json=value).status_code, 400)

    def test_lifecycle(self):
        release = threading.Event()
        with patch.object(r, "execute", side_effect=lambda *_: release.wait(5) and DONE):
            response = self.client.post("/start", json=TASK)
            try:
                self.assertEqual(response.status_code, 202)
                self.assertTrue(self.client.get("/health").json["busy"])
                self.assertEqual(self.client.post("/start", json=TASK).status_code, 409)
            finally:
                release.set()
                self.assertTrue(r.busy.acquire(timeout=5))
                r.busy.release()
        key = response.json["run_id"]
        for _ in range(2):
            self.assertEqual(self.client.get("/results").json,
                             [dict(DONE, run_id=key, issue_number=3, branch="issue-3", error="")])
        url = f"/results/{key}/ack"
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.get("/results").json, [])
        self.assertEqual(self.client.post(url).status_code, 404)

    @patch.object(r, "codex_command", return_value=["codex"])
    @patch.object(r, "command")
    def test_invalid_output(self, command, _):
        for raw in ("oops", "{}", json.dumps(dict(DONE, status="INVALID")),
                    json.dumps(dict(DONE, status="QUESTION")), json.dumps(dict(DONE, summary=4))):
            (self.root / "message.json").write_text(raw)
            with self.assertRaisesRegex(r.TaskError, "invalid"):
                r.run_agent(TASK, self.root / "work")
        self.assertEqual(command.call_args.kwargs["timeout"], 1800)
        self.assertNotIn(TASK["specification"], command.call_args.args[0])

    @patch.object(subprocess, "run")
    @patch.object(subprocess, "Popen")
    def test_timeout(self, popen, kill):
        process = popen.return_value.__enter__.return_value
        process.pid = 42
        process.communicate.side_effect = subprocess.TimeoutExpired("codex", 1800)
        with patch.object(os, "name", "nt"), self.assertRaisesRegex(r.TaskError, "timed out"):
            r.command(["codex", "exec"], self.root / "work", prompt="test", timeout=1800)
        self.assertEqual(kill.call_args.args[0], ["taskkill.exe", "/PID", "42", "/T", "/F"])
        self.assertNotIn(r.TOKEN, popen.call_args.kwargs["env"])
        process.kill.assert_called_once()

    def workflow(self, existing="", changed="app/index.html\0", untracked="", data=DONE):
        calls = []
        def fake(args, cwd):
            if args[0] == "gh":
                return json.dumps(dict(url=f"https://github.com/{r.REPO}/issues/3",
                                       author=dict(login="albertsimonsen"), state="OPEN",
                                       labels=[dict(name="Building")]))
            args = args[5:] if args[1] == "--git-dir" else args[1:]
            calls.append(args)
            if args[0] == "clone":
                (self.root / "work/.git").mkdir(parents=True)
            return {"branch": existing, "diff": changed, "ls-files": untracked}.get(args[0], "")
        self.calls = calls
        with patch.object(r, "command", side_effect=fake), patch.object(r, "run_agent", return_value=data):
            return r.execute(TASK, "issue-3", self.root)

    def test_resume_question(self):
        self.workflow(existing="origin/issue-3", data=dict(DONE, status="QUESTION", question="Which?"))
        self.assertIn(["switch", "-c", "issue-3", "refs/remotes/origin/issue-3"], self.calls)
        self.assertEqual(self.calls[-1], ["push", "origin", "HEAD:refs/heads/issue-3"])

    def test_new_branch_no_changes(self):
        self.workflow(changed="")
        self.assertIn(["switch", "-c", "issue-3", "refs/remotes/origin/main"], self.calls)
        self.assertFalse(any(args[0] == "push" for args in self.calls))

    def test_untracked_outside(self):
        with self.assertRaisesRegex(r.TaskError, "outside"):
            self.workflow(untracked="runner/runner.py\0")
        self.assertFalse(any(args[0] == "add" for args in self.calls))

    def test_tracked_outside(self):
        with self.assertRaisesRegex(r.TaskError, "outside"):
            self.workflow(changed="app/index.html\0README.md\0")

    def test_existing_branch_outside(self):
        with self.assertRaisesRegex(r.TaskError, "outside"):
            self.workflow(existing="origin/issue-3", changed="README.md\0")
        self.assertEqual(self.calls[-1][-1], "refs/remotes/origin/main...HEAD")

    def test_stuck_never_pushed(self):
        self.workflow(data=dict(DONE, status="STUCK"))
        self.assertFalse(any(args[0] in ("commit", "push") for args in self.calls))

    @patch.object(r, "command", return_value=json.dumps(dict(url="https://example.org")))
    def test_wrong_issue(self, command):
        with self.assertRaises(r.TaskError):
            r.execute(TASK, "issue-3", self.root)
        command.assert_called_once()
