from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent / "workspace"

IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "node_modules",
}


def list_project_files():
    """List files in the project workspace."""

    files = []

    for path in PROJECT_ROOT.rglob("*"):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue

        if path.is_file():
            files.append(str(path.relative_to(PROJECT_ROOT)))

    return {"files": files[:200], "total": len(files), "truncated": len(files) > 200}


# The functions our agent is allowed to execute
AVAILABLE_FUNCTIONS = {"list_project_files": list_project_files}


# The descriptions we send to Ollama
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "list_project_files",
            "description": "List all files in the current project workspace.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }
]
