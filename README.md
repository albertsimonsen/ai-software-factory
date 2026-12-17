# \# AI Software Factory

# 

# An exam project for the AI \& Automation course at EK.

# 

# The project demonstrates a semi-autonomous software development factory using GitHub Issues, n8n, OpenAI, a Python runner and Codex CLI.

# 

# The factory automates specification refinement, task execution and pull request creation while maintaining human control over task approval and code review.

# 

# \## Project Scope

# 

# The project implements Basic A and Basic B of the exam assignment.

# 

# A simple Todo application is used to demonstrate the software development process.

# 

# \## Architecture

```mermaid
flowchart TD
    H["Human / Developer"]
    G["GitHub Issues"]
    N["n8n Workflow Orchestration"]
    O["OpenAI - Specification Agent"]
    R["Python Runner - Flask API"]
    C["Codex CLI - Coding Agent"]
    A["Todo Application - app/"]
    P["GitHub Pull Requests"]

    H -->|Create task and approve| G
    G <-->|Read and update issues| N
    N <-->|Generate and refine specification| O
    N -->|Start approved task| R
    R -->|Execute specification| C
    C -->|Implement and test| A
    C -->|Structured result| R
    R -->|Push task branch| P
    N <-->|Poll results| R
    N -->|Create and track PR| P
    N -->|Questions and errors| G
    P -->|Quality assurance| H
    H -->|Manual merge| P

    style H fill:#dbeafe,stroke:#2563eb,color:#111827
    style G fill:#f3f4f6,stroke:#374151,color:#111827
    style P fill:#f3f4f6,stroke:#374151,color:#111827
    style N fill:#ffe4e6,stroke:#e11d48,color:#111827
    style O fill:#dcfce7,stroke:#16a34a,color:#111827
    style R fill:#fef3c7,stroke:#d97706,color:#111827
    style C fill:#dcfce7,stroke:#16a34a,color:#111827
    style A fill:#f3e8ff,stroke:#9333ea,color:#111827
```

# 

# The system consists of five main components:

# 

# \- \*\*GitHub:\*\* Task management, source control and pull requests.

# \- \*\*n8n:\*\* Workflow orchestration and task lifecycle management.

# \- \*\*OpenAI:\*\* Specification generation and refinement.

# \- \*\*Python Runner:\*\* Coding agent execution, branch management and result handling.

# \- \*\*Codex CLI:\*\* Application implementation and testing.

# 

# \## Repository Structure

# 

# ```text

# app/           Todo application

# runner/        Python runner, agent prompt, schema and tests

# workflows/     Exported n8n workflows

# README.md      Project documentation

# ```

# 

# \## Workflows

# 

# | Workflow | Responsibility |

# |---|---|

# | 01 - Refine Task | Generates and revises specifications and processes human feedback. |

# | 02 - Start Task | Starts approved tasks when the runner is available. |

# | 03 - Track PR | Tracks pull requests, quality assurance and completed issues. |

# | 04 - Collect Results | Processes coding agent results, creates pull requests and handles questions and errors. |

# 

# \## Task Lifecycle

# 

# ```text

# Ideas

# &#x20; |

# Refining

# &#x20; |

# Ready for approval

# &#x20; |

# Approved

# &#x20; |

# Building

# &#x20; |

# Your QA

# &#x20; |

# Done

# ```

# 

# Additional states:

# 

# \- \*\*Waiting for you:\*\* The coding agent requires human clarification.

# \- \*\*Stuck:\*\* Execution failed or requires human intervention.

# 

# Tasks must be approved by a human before implementation. Pull requests must also be reviewed and merged manually.

# 

# \## Prerequisites

# 

# \- Python 3.12

# \- Git

# \- GitHub CLI

# \- Codex CLI

# \- n8n

# \- Docker (for the demonstrated n8n setup)

# \- OpenAI API credentials

# \- GitHub API credentials

# 

# \## Installation

# 

# The following instructions describe the Windows PowerShell setup used during development.

# 

# \### 1. Clone the repository

# 

# ```powershell

# git clone https://github.com/albertsimonsen/ai-software-factory.git

# cd ai-software-factory

# ```

# 

# \### 2. Install runner dependencies

# 

# ```powershell

# python -m venv runner/.venv

# .\\runner\\.venv\\Scripts\\python.exe -m pip install -r runner/requirements.txt

# ```

# 

# \### 3. Configure authentication

# 

# Authenticate GitHub CLI and configure Codex CLI.

# 

# ```powershell

# gh auth login

# gh auth setup-git

# codex login

# ```

# 

# Generate a runner authentication token:

# 

# ```powershell

# $env:FACTORY\_RUNNER\_TOKEN = python -c "import secrets; print(secrets.token\_hex(32))"

# $env:FACTORY\_RUNNER\_TOKEN | Set-Clipboard

# ```

# 

# The same token must be configured in n8n using Header Auth credentials:

# 

# \- Header name: `Authorization`

# \- Header value: `Bearer YOUR\_TOKEN`

# 

# Never commit authentication tokens or API keys.

# 

# \### 4. Configure n8n

# 

# Import the four JSON files from the `workflows/` directory.

# 

# Configure the required credentials:

# 

# \- GitHub API credentials

# \- OpenAI API credentials

# \- Runner Header Auth credentials

# 

# The GitHub API credentials require read and write access to issues and pull requests, as well as read access to repository contents.

# 

# The runner is accessed from the Docker-based n8n installation through:

# 

# ```text

# http://host.docker.internal:8000

# ```

# 

# The workflows and runner are configured for the original project repository and owner. When using another repository, update the repository and owner references accordingly.

# 

# Create the GitHub labels described in the task lifecycle before activating the workflows.

# 

# \### 5. Start the runner

# 

# From the PowerShell session containing the runner token:

# 

# ```powershell

# .\\runner\\.venv\\Scripts\\python.exe .\\runner\\runner.py

# ```

# 

# Verify the runner from a separate terminal:

# 

# ```powershell

# Invoke-RestMethod -Uri "http://localhost:8000/health"

# ```

# 

# Activate the four n8n workflows.

# 

# \## Running the Factory

# 

# 1\. Create a GitHub issue describing a development task.

# 2\. Assign the `Ideas` label.

# 3\. Allow the factory to generate a specification.

# 4\. Review the specification and provide feedback if necessary.

# 5\. Manually change the

