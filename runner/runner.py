"""Single-worker HTTP bridge between n8n and Codex."""
import hmac
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import uuid

from flask import Flask, jsonify, request

HERE = Path(__file__).resolve().parent
REPO = "albertsimonsen/ai-software-factory"
URL = f"https://github.com/{REPO}.git"
TOKEN = "FACTORY_RUNNER_TOKEN"
SCHEMA = HERE / "output_schema.json"
RESULTS = HERE / "results"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
busy = threading.Lock()
result_lock = threading.Lock()
pending = {}


class TaskError(Exception):
    """Only these controlled messages may be returned to clients."""


def command(args, cwd, *, prompt=None, timeout=120):
    env = os.environ.copy()
    env.pop(TOKEN, None)
    env.update(GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1")
    if prompt is not None:
        # Keep writable temporary paths separate from the runner's Git metadata.
        scratch = cwd.parent / "scratch"
        scratch.mkdir(exist_ok=True)
        env.update(TEMP=str(scratch), TMP=str(scratch), TMPDIR=str(scratch))
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN",
                     "GITHUB_ENTERPRISE_TOKEN", "SSH_AUTH_SOCK"):
            env.pop(name, None)
    label = "Codex" if prompt is not None else args[0] + " " + (
        args[5] if args[1] == "--git-dir" else args[1])
    with subprocess.Popen(
        args, cwd=cwd, env=env, stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL if prompt is not None else subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            output, _ = process.communicate(
                prompt.encode("utf-8") if prompt is not None else None,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            try:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=15, check=True,
                    )
            except (OSError, subprocess.SubprocessError):
                raise TaskError(f"{label} timed out. Could not confirm tree termination.")
            finally:
                process.kill()
                process.wait()
            raise TaskError(f"{label} timed out after {timeout} seconds.")
        if process.returncode:
            raise TaskError(f"{label} failed with exit code {process.returncode}.")
        return (output or b"").decode("utf-8")


def verify_issue(number, root):
    raw = command(["gh", "issue", "view", str(number), "--repo", f"github.com/{REPO}",
                   "--json", "url,author,state,labels"], root)
    issue = json.loads(raw)
    if (issue["url"] != f"https://github.com/{REPO}/issues/{number}"
            or issue["author"]["login"] != "albertsimonsen"
            or issue["state"] != "OPEN"
            or not any(label["name"] == "Building" for label in issue["labels"])):
        raise TaskError("Expected an open Building issue by albertsimonsen in " + REPO)


def codex_command():
    # npm installs a .cmd shim on Windows. Invoke Node directly without cmd.exe.
    native = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if native:
        return [native]
    shim = shutil.which("codex.cmd")
    if shim:
        script = Path(shim).parent / "node_modules/@openai/codex/bin/codex.js"
        if script.is_file():
            return ["node.exe", str(script)]
    raise TaskError("Cannot locate Codex CLI on PATH.")


def run_agent(task, work):
    message = work.parent / "message.json"
    prompt = (HERE / "agent_prompt.txt").read_text(encoding="utf-8")
    # The runner keeps .git outside the writable tree.
    command([*codex_command(), "exec", "--sandbox", "workspace-write",
             "--skip-git-repo-check", "--cd", str(work),
             "--output-schema", str(SCHEMA), "--output-last-message", str(message),
             "-"], work, prompt=prompt + "\n" + json.dumps(task), timeout=1800)
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    try:
        data = json.loads(message.read_text(encoding="utf-8"))
        if (isinstance(data, dict) and set(data) == set(schema["required"])
                and all(isinstance(value, str) for value in data.values())
                and data["status"] in schema["properties"]["status"]["enum"]
                and (data["status"] != "QUESTION" or data["question"].strip())):
            return data
    except (ValueError, OSError):
        pass
    raise TaskError("Codex returned missing or invalid structured output.")


def check_paths(paths):
    for path in paths.split("\0"):
        if path and not path.startswith("app/"):
            raise TaskError("Rejected a change outside app/.")


def execute(task, branch, root):
    number = task["issue_number"]
    verify_issue(number, root)
    work = root / "work"
    command(["git", "clone", "--branch", "main", "--no-tags", URL, str(work)], root)
    remote = f"refs/remotes/origin/{branch}"
    existing = command(["git", "branch", "-r", "--list", f"origin/{branch}"], work)
    command(["git", "switch", "-c", branch, remote if existing.strip()
             else "refs/remotes/origin/main"], work)
    metadata = root / "metadata"
    (work / ".git").rename(metadata)

    def git(*args):
        return command(
            ["git", "--git-dir", str(metadata), "--work-tree", str(work), *args], work)

    if existing.strip():
        check_paths(git("diff", "--name-only", "--no-renames", "-z",
                        "refs/remotes/origin/main...HEAD"))
    data = run_agent(task, work)
    for directory, folders, files in os.walk(work, onerror=raise_walk_error):
        for name in folders + files:
            path = Path(directory) / name
            if name.lower() == ".git" or path.is_symlink() or path.is_junction():
                raise TaskError("Unexpected Git metadata or filesystem link.")
    # Include ignored untracked files in the boundary check. Never stage them.
    check_paths(git("ls-files", "--others", "-z"))
    check_paths(git("diff", "--name-only", "--no-renames", "-z", "HEAD"))
    if data["status"] == "STUCK":
        return data
    git("add", "-A", "--", "app/")
    changed = git("diff", "--cached", "--name-only", "--no-renames", "-z")
    check_paths(changed)
    if changed:
        verify_issue(number, root)
        git("commit", "-m", f"Issue #{number} - {data['status']}")
        git("push", "origin", f"HEAD:refs/heads/{branch}")
    return data


def raise_walk_error(error):
    raise error


def worker(run_id, task):
    number = task["issue_number"]
    branch = f"issue-{number}"
    result = dict(run_id=run_id, issue_number=number, branch=branch, status="STUCK",
                  summary="", question="", test_results="", error="")
    try:
        with tempfile.TemporaryDirectory(prefix="factory-", ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            if root.is_relative_to(HERE.parent):
                raise TaskError("Configure TEMP outside the development checkout.")
            result.update(execute(task, branch, root))
    except TaskError as error:
        result.update(status="STUCK", error=str(error))
    except FileNotFoundError:
        result.update(status="STUCK", error="Missing executable or file. Check Git, gh, Node and runner files.")
    except Exception as error:
        result.update(status="STUCK", error=f"Runner failed ({type(error).__name__}).")
    finally:
        with result_lock:
            pending[run_id] = result
            try:
                temp = RESULTS / (run_id + ".tmp")
                temp.write_text(json.dumps(result), encoding="utf-8")
                temp.replace(RESULTS / (run_id + ".json"))
                del pending[run_id]
            except OSError:
                app.logger.error("Result storage failed. Result retained in memory.")
            finally:
                busy.release()


@app.before_request
def authenticate():
    if request.endpoint == "health":
        return
    token = os.environ.get(TOKEN)
    supplied = request.headers.get("Authorization", "")
    if not token or not hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        return jsonify(error="Unauthorized"), 401


@app.get("/health")
def health():
    return jsonify(status="ok", busy=busy.locked())


@app.post("/start")
def start():
    task = request.get_json(silent=True)
    if (not isinstance(task, dict)
            or set(task) - {"issue_number", "specification", "feedback"}
            or type(task.get("issue_number")) is not int or task["issue_number"] <= 0
            or not isinstance(task.get("specification"), str)
            or not task["specification"].strip()
            or not isinstance(task.get("feedback", ""), str)):
        return jsonify(error="Expected positive issue_number, nonempty specification and optional string feedback."), 400
    task.setdefault("feedback", "")
    run_id = str(uuid.uuid4())
    if not busy.acquire(blocking=False):
        return jsonify(error="Runner busy"), 409
    try:
        RESULTS.mkdir(exist_ok=True)
        threading.Thread(target=worker, args=(run_id, task)).start()
    except Exception:
        busy.release()
        return jsonify(error="Could not start worker or initialize result storage."), 500
    return jsonify(run_id=run_id), 202


@app.get("/results")
def results():
    with result_lock:
        stored = [json.loads(path.read_text(encoding="utf-8"))
                  for path in RESULTS.glob("*.json")]
        return jsonify(stored + list(pending.values()))


@app.post("/results/<uuid:run_id>/ack")
def acknowledge(run_id):
    key = str(run_id)
    with result_lock:
        if pending.pop(key, None) is None:
            try:
                (RESULTS / (key + ".json")).unlink()
            except FileNotFoundError:
                return jsonify(error="Unknown result"), 404
    return jsonify(status="acknowledged")


if __name__ == "__main__":
    if not os.environ.get(TOKEN, "").strip():
        raise SystemExit(f"Set {TOKEN} before starting the runner.")
    app.run(host="0.0.0.0", port=8000, debug=False, use_reloader=False)
