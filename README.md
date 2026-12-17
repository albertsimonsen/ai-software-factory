# AI Software Factory

Exam project for AI & Automation at EK — Albert Simonsen.

This project demonstrates a semi-autonomous software factory using GitHub Issues, n8n, OpenAI, Python and Codex CLI. It implements Basic A and Basic B, using a Todo application as a demonstration. Human approval and code review remain essential.

## Architecture

- **GitHub:** Task management, source control and pull requests.
- **n8n:** Workflow orchestration and task lifecycle management.
- **OpenAI:** Specification generation and refinement.
- **Python Runner:** Coding agent execution, branch management and result handling.
- **Codex CLI:** Application implementation and testing.

```mermaid
flowchart TD
    H[Human developer] -->|Create and approve tasks| G[GitHub Issues]
    G <-->|Read and update issues| N[n8n]
    N <-->|Refine specifications| O[OpenAI]
    N -->|Start approved task| R[Python Runner]
    R -->|Execute specification| C[Codex CLI]
    C -->|Implement and test| A[Todo application]
    C -->|Structured result| R
    R -->|Push task branch| B[GitHub repository]
    N <-->|Poll results| R
    N -->|Create and track PR| P[GitHub Pull Requests]
    B --> P
    N -->|Questions and errors| G
    P -->|Review| H
    H -->|Manual merge| P
```

## Repository structure

```text
app/           Todo application
runner/        Python runner, agent prompt, schema and tests
workflows/     Four exported n8n workflows
README.md      Project documentation
```

## Workflows

| Workflow | Responsibility |
| --- | --- |
| 01 - Refine Task | Generate and revise specifications and process human feedback. |
| 02 - Start Task | Start approved tasks when the runner is available. |
| 03 - Track PR | Track pull requests, quality assurance and completed issues. |
| 04 - Collect Results | Process results, create pull requests and handle questions and errors. |

## Task lifecycle

`Ideas` → `Refining` → `Ready for approval` → `Approved` → `Building` → `Your QA` → `Done`

- **Waiting for you:** The agent requires clarification. A human answer allows the task to return to Approved.
- **Stuck:** Execution failed or requires human intervention.

Initial approval and merging are manual.

## Installation

The demonstrated setup uses Windows PowerShell, Python 3.12, Git, GitHub CLI, Codex CLI, n8n in Docker and OpenAI API credentials.

### 1. Clone and install dependencies

```powershell
git clone https://github.com/albertsimonsen/ai-software-factory.git
cd ai-software-factory
python -m venv runner/.venv
.\runner\.venv\Scripts\python.exe -m pip install -r runner/requirements.txt
```

### 2. Configure authentication

```powershell
gh auth login
gh auth setup-git
codex login
$env:FACTORY_RUNNER_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
$env:FACTORY_RUNNER_TOKEN | Set-Clipboard
```

Configure n8n Header Auth with header name `Authorization` and value `Bearer YOUR_TOKEN`, using the generated token. Keep the runner token in the PowerShell session used to start the runner. If it changes, update the n8n credential as well. Never commit secrets.

### 3. Configure n8n

Import all four JSON files from `workflows/`. Reconnect the GitHub, OpenAI and runner Header Auth credentials. The GitHub API credential needs read/write access to issues and pull requests and read access to repository contents. The runner uses separate Git authentication to push branches.

The workflows use `http://host.docker.internal:8000` to reach the runner from Docker. They and the runner are configured for the original repository and owner; update these references if using a different repository. Create all nine lifecycle labels listed above before activating the workflows.

### 4. Start the runner

```powershell
.\runner\.venv\Scripts\python.exe .\runner\runner.py
```

In another terminal, check the health endpoint:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/health"
```

Activate the four workflows in n8n.

## Running the factory

1. Create an issue with the `Ideas` label.
2. Review the generated specification and provide feedback if necessary.
3. Replace `Ready for approval` with `Approved` manually.
4. Allow the factory to implement the task and create a pull request.
5. Review and test the implementation once the issue reaches `Your QA`.
6. Merge the pull request manually. The factory subsequently marks the task as `Done`.

## Demo application

Open `app/index.html` in a browser. The application supports adding, completing and deleting tasks, input validation and persistence using localStorage.

## Testing

```powershell
.\runner\.venv\Scripts\python.exe -m unittest discover -s runner -p "test_*.py" -v
```

All 12 runner tests passed during development. Five development tasks were implemented and merged:

| Task | Issue | Pull request |
| --- | --- | --- |
| Basic Todo interface (Basic A) | #1 | #2 |
| Add tasks | #3 | #4 |
| Complete tasks | #5 | #6 |
| Delete tasks | #7 | #8 |
| Persist tasks | #9 | #10 |

Additional testing covered specification feedback, agent questions, task resumption, error handling and manual issue closure. The resumed editing task (#11) ended in Stuck with a PermissionError rather than a merged PR.

## Security and limitations

- Human approval and manual merging.
- Owner validation and one active coding task at a time.
- Authenticated runner endpoints, except health.
- A 30-minute agent timeout and structured agent output.
- Application changes restricted to `app/` by runner checks and agent instructions.
- Credentials configured separately from workflow exports.

This is a local educational prototype, not a production-ready service. n8n and the runner must remain running for automation. AI output requires review, environmental errors can interrupt execution, and automated runner tests do not replace end-to-end testing. API usage may incur costs. The installation guide describes the development setup, not an independently verified fresh installation.

## Author

Albert Simonsen — Computer Science student at EK.
