# MySkills Development Guidelines

Last reconciled with the repository: 2026-11-04.

## Project structure

This repository is a collection of independently installed skills, not one service with a root `src/` directory.

```text
skills/<name>/SKILL.md
skills/<name>/scripts/
skills/<name>/references/
skills/<name>/assets/              # when needed
.github/                          # agent definitions, prompts, CI
.specify/ and specs/               # governance and historical specifications
docs/                             # handoff, review, deployment examples
.project-memory/config.json       # notebook binding only; generated memory stays local
```

Read [the handoff](../../docs/HANDOFF.md) and [root Agent guidance](../../AGENTS.md) before resuming work. The 001 specification records an earlier framework design; current behavior is defined by the individual SKILL.md and scripts.

## Active technologies and commands

Python 3.11+ is the root target. Individual skills use their own dependencies, including SSH clients, API/MCP clients, document libraries, shell scripts and JavaScript. There are no cross-skill imports.

Run from the repository root:

```bash
python -m pytest skills/notebooklm-project-memory/scripts/tests -q
ruff check skills/notebooklm-project-memory/scripts
ruff format --check skills/notebooklm-project-memory/scripts
make validate
```

Install the target skill's requirements and the development tools in an isolated environment first. Root `make test` currently has package-name collection conflicts, and full-repo lint/format has pre-existing failures. Do not report those as passing when only the new skill passes. See docs/codebase-review-2026-11-02.md for evidence and remaining issues.

## Current delivery

NotebookLM project memory is v0.3.1: historical baselines, incremental checkpoints, explicit notebook/account binding, first-login setup and verified source readback. The 107 offline tests pass, and MySkills has completed live initialization and a fresh-process recall. Reuse the committed notebook binding; authentication stays outside this repository.

<!-- MANUAL ADDITIONS START -->

## Skill Development Style Guide

Each skill is **independently deployed**. Do NOT create cross-skill imports or shared modules.
When writing Python scripts for a skill, follow these conventions:

### Error Handling

- Define a base exception per skill: `class <Skill>Error(Exception)`
- Include `error_code: str` and `remediation: str` fields (follow pa-ngfw-manager pattern)
- Use specific subclasses: `AuthenticationError`, `ConnectionError`, `ValidationError`, `TimeoutError`
- Never use bare `except Exception` — always catch specific exceptions first
- Provide `.to_dict()` method for JSON serialization

```python
class SkillError(Exception):
    def __init__(self, message: str, error_code: str = "UNKNOWN", remediation: str = ""):
        super().__init__(message)
        self.error_code = error_code
        self.remediation = remediation

    def to_dict(self) -> dict:
        return {"error_code": self.error_code, "message": str(self), "remediation": self.remediation}
```

### Logging

- Use Python `logging` module — not `print()` or `click.echo()` for debug output
- `click.echo()` is for user-facing output only (progress, results)
- Log format: `%(asctime)s [%(levelname)s] %(name)s: %(message)s`
- Logger name = skill name: `logger = logging.getLogger("k8s-installer")`
- Redact sensitive fields (password, token, api_key) before logging

### CLI Options (Click)

All CLI-based skills should support these standard options:

| Option | Short | Type | Default | Description |
|--------|-------|------|---------|-------------|
| `--verbose` | `-v` | flag | False | Enable debug logging |
| `--json-output` | | flag | False | Output results as JSON |
| `--yes` | `-y` | flag | False | Skip confirmations |
| `--dry-run` | | flag | False | Preview commands without executing |

### Result Model

Every skill script should return a structured result:

```python
@dataclass
class ExecutionResult:
    success: bool
    message: str
    details: dict | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
```

### Retry Logic

Use bounded exponential backoff for safe reads or operations known to be idempotent. Do not blindly retry creates/uploads after an ambiguous result; reconcile remote identity first, as the NotebookLM pending journal does. For retry-safe operations:

```python
import time
import random

def retry_with_backoff(fn, max_retries=3, base_delay=1.0, max_delay=30.0):
    for attempt in range(max_retries):
        try:
            return fn()
        except (ConnectionError, TimeoutError) as e:
            if attempt == max_retries - 1:
                raise
            delay = min(base_delay * (2 ** attempt) + random.uniform(0, 1), max_delay)
            time.sleep(delay)
```

### SSH Connection Constants

```python
SSH_TIMEOUT = 30
BANNER_TIMEOUT = 30
AUTH_TIMEOUT = 30
```

### SKILL.md Structure

Every SKILL.md must include these sections in order:
1. YAML frontmatter (`name`, `description`, `version`)
2. Overview
3. When to Use / Supported Platforms
4. Parameters (required inputs)
5. Execution Workflow (numbered steps)
6. Output (what to report)
7. Error Handling (troubleshooting)
8. Scripts (file listing)
9. References (file listing)

### File Naming

- Entry point: `scripts/main.py`
- Data models: `scripts/models.py`
- SSH wrapper: `scripts/ssh_client.py`
- Dependencies: `scripts/requirements.txt`
- Platform-specific commands: `scripts/commands/` or `scripts/commands.py`

<!-- MANUAL ADDITIONS END -->
