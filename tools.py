from pathlib import Path

PROJECT_ROOT = (Path(__file__).resolve().parent / "workspace").resolve()

IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "node_modules",
}

SENSITIVE_NAMES = {
    ".env",
    "credentials",
    "secrets",
    "id_rsa",
    "id_ed25519",
}

SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".c",
    ".cpp",
    ".h",
    ".cs",
    ".rb",
    ".php",
    ".html",
    ".css",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".md",
    ".sh",
}


def safe_path(relative_path):
    """Resolve a path and ensure it stays inside the workspace."""

    if not isinstance(relative_path, str) or not relative_path:
        raise ValueError("A non-empty relative path is required")

    requested = Path(relative_path)

    if requested.is_absolute():
        raise ValueError("Absolute paths are not allowed")

    resolved = (PROJECT_ROOT / requested).resolve()

    try:
        resolved.relative_to(PROJECT_ROOT)
    except ValueError:
        raise ValueError("Path is outside the project workspace")

    if any(part.lower() in SENSITIVE_NAMES for part in resolved.parts):
        raise ValueError("Access to this filename is not permitted")

    return resolved


def list_project_files():
    """List files in the project workspace."""

    files = []

    for path in PROJECT_ROOT.rglob("*"):
        relative = path.relative_to(PROJECT_ROOT)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if any(part.lower() in SENSITIVE_NAMES for part in relative.parts):
            continue

        if not path.is_file():
            continue

        try:
            safe_path(str(relative))
            files.append(str(relative))
        except ValueError:
            continue

    return {"files": files[:200], "total": len(files), "truncated": len(files) > 200}


def read_file(path):
    """Read a text file from the workspace."""

    file_path = safe_path(path)

    if not file_path.is_file():
        raise ValueError("File does not exist")

    if file_path.stat().st_size > 200_000:
        raise ValueError("File is too large to read")

    return {"path": path, "content": file_path.read_text(encoding="utf-8")}


def search_code(query):
    """Search source files for a text string."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("A non-empty search query is required")

    if len(query) > 200:
        raise ValueError("Search query is too long")

    results = []

    for path in PROJECT_ROOT.rglob("*"):
        relative = path.relative_to(PROJECT_ROOT)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if any(part.lower() in SENSITIVE_NAMES for part in relative.parts):
            continue

        if not path.is_file() or path.suffix.lower() not in SOURCE_EXTENSIONS:
            continue

        try:
            safe_path(str(relative))

            if path.stat().st_size > 1_000_000:
                continue

            lines = path.read_text(encoding="utf-8").splitlines()

            for line_number, line in enumerate(lines, start=1):
                if query.lower() in line.lower():
                    results.append(
                        {
                            "file": str(relative),
                            "line": line_number,
                            "text": line.strip()[:300],
                        }
                    )

                    if len(results) >= 50:
                        return results

        except (ValueError, UnicodeDecodeError, OSError):
            continue

    return results


def get_file_info(path):
    """Return basic information about a project file."""

    file_path = safe_path(path)

    if not file_path.is_file():
        raise ValueError("File does not exist")

    stat = file_path.stat()

    return {
        "path": path,
        "size_bytes": stat.st_size,
        "extension": file_path.suffix,
        "modified": stat.st_mtime,
    }


AVAILABLE_FUNCTIONS = {
    "list_project_files": list_project_files,
    "read_file": read_file,
    "search_code": search_code,
    "get_file_info": get_file_info,
}


TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "list_project_files",
            "description": "List files in the project workspace.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a project file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path to the file",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Search source code for a text string.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text to search for"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_file_info",
            "description": "Get the size, extension and modification time of a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path to the file",
                    }
                },
                "required": ["path"],
            },
        },
    },
]
