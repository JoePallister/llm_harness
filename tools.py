from pathlib import Path
import subprocess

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


def create_toolset(workspace_root):
    """
    Create a set of tools scoped to one task workspace.

    Each invocation gets its own workspace root. No global
    workspace state is modified.
    """

    project_root = Path(workspace_root).resolve()

    if not project_root.is_dir():
        raise ValueError(f"Workspace directory does not exist: {project_root}")

    def safe_path(relative_path):
        """Resolve a path and ensure it stays inside the workspace."""

        if not isinstance(relative_path, str) or not relative_path:
            raise ValueError("A non-empty relative path is required")

        requested = Path(relative_path)

        if requested.is_absolute():
            raise ValueError("Absolute paths are not allowed")

        resolved = (project_root / requested).resolve()

        try:
            relative = resolved.relative_to(project_root)
        except ValueError:
            raise ValueError("Path is outside the project workspace")

        if any(part.lower() in SENSITIVE_NAMES for part in relative.parts):
            raise ValueError("Access to this filename is not permitted")

        return resolved

    def list_project_files():
        """List files in the task workspace."""

        files = []

        for path in project_root.rglob("*"):
            relative = path.relative_to(project_root)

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

        return {
            "files": files[:200],
            "total": len(files),
            "truncated": len(files) > 200,
        }

    def read_file(path):
        """Read a text file from the task workspace."""

        file_path = safe_path(path)

        if not file_path.is_file():
            raise ValueError("File does not exist")

        if file_path.stat().st_size > 200_000:
            raise ValueError("File is too large to read")

        return {
            "path": path,
            "content": file_path.read_text(encoding="utf-8"),
        }

    def search_code(query):
        """Search source files for a text string."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("A non-empty search query is required")

        if len(query) > 200:
            raise ValueError("Search query is too long")

        results = []

        for path in project_root.rglob("*"):
            relative = path.relative_to(project_root)

            if any(part in IGNORED_DIRS for part in relative.parts):
                continue

            if any(part.lower() in SENSITIVE_NAMES for part in relative.parts):
                continue

            if not path.is_file():
                continue

            if path.suffix.lower() not in SOURCE_EXTENSIONS:
                continue

            try:
                file_path = safe_path(str(relative))

                if file_path.stat().st_size > 1_000_000:
                    continue

                lines = file_path.read_text(encoding="utf-8").splitlines()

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

    def write_file(path, content):
        """Create or replace a file in the task workspace."""

        if not isinstance(content, str):
            raise ValueError("File content must be a string")

        if len(content.encode("utf-8")) > 200_000:
            raise ValueError("File content exceeds the 200 KB limit")

        file_path = safe_path(path)

        if file_path.exists() and file_path.is_dir():
            raise ValueError("Cannot write to a directory")

        # Create parent directories if necessary.
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Recheck after creating directories.
        file_path = safe_path(path)

        file_path.write_text(content, encoding="utf-8")

        return {
            "success": True,
            "path": path,
            "bytes_written": file_path.stat().st_size,
        }

    def edit_file(path, old_text, new_text):
        """Replace an exact section of a file, provided it occurs once."""

        if not isinstance(old_text, str) or not old_text:
            raise ValueError("old_text must be a non-empty string")

        if not isinstance(new_text, str):
            raise ValueError("new_text must be a string")

        file_path = safe_path(path)

        if not file_path.is_file():
            raise ValueError("File does not exist")

        if file_path.stat().st_size > 200_000:
            raise ValueError("File is too large to edit")

        content = file_path.read_text(encoding="utf-8")

        occurrences = content.count(old_text)

        if occurrences == 0:
            raise ValueError("The specified text was not found")

        if occurrences > 1:
            raise ValueError(
                f"Text occurs {occurrences} times. Provide a more specific section."
            )

        updated_content = content.replace(old_text, new_text, 1)

        if len(updated_content.encode("utf-8")) > 200_000:
            raise ValueError("Updated file exceeds the 200 KB limit")

        file_path.write_text(updated_content, encoding="utf-8")

        return {
            "success": True,
            "path": path,
            "bytes_written": file_path.stat().st_size,
        }

    def run_command(command, args=None):
        """
        Execute an approved development command in the task workspace.

        This is a controlled local-development tool, not a security sandbox.
        """

        allowed_commands = {
            "python": ["-m", "pytest"],
            "pytest": [],
            "ruff": ["check"],
            "git": ["status", "diff", "log"],
        }

        if not isinstance(command, str) or command not in allowed_commands:
            raise ValueError("Command is not permitted")

        if args is None:
            args = []

        if not isinstance(args, list):
            raise ValueError("Arguments must be a list")

        if not all(isinstance(arg, str) for arg in args):
            raise ValueError("Every argument must be a string")

        if len(args) > 30:
            raise ValueError("Too many command arguments")

        # Restrict Git to read-only inspection commands.
        if command == "git":
            if not args or args[0] not in allowed_commands["git"]:
                raise ValueError("Git command is not permitted")

        # Prevent arbitrary Python execution for now.
        if command == "python":
            if not args or args[0] != "-m" or len(args) < 2:
                raise ValueError("Only approved Python module execution is permitted")

            if args[1] != "pytest":
                raise ValueError("Python module is not permitted")

        executable = {
            "python": "python",
            "pytest": "pytest",
            "ruff": "ruff",
            "git": "git",
        }[command]

        full_command = [executable, *args]

        print(f"\n[COMMAND] {' '.join(full_command)}")

        try:
            result = subprocess.run(
                full_command,
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=60,
                shell=False,
            )

            return {
                "command": full_command,
                "returncode": result.returncode,
                "stdout": result.stdout[-10000:],
                "stderr": result.stderr[-10000:],
                "success": result.returncode == 0,
            }

        except subprocess.TimeoutExpired:
            return {
                "command": full_command,
                "error": "Command timed out after 60 seconds",
                "success": False,
            }

        except FileNotFoundError:
            return {
                "command": full_command,
                "error": f"Executable not found: {executable}",
                "success": False,
            }

    available_functions = {
        "list_project_files": list_project_files,
        "read_file": read_file,
        "search_code": search_code,
        "get_file_info": get_file_info,
        "write_file": write_file,
        "edit_file": edit_file,
        "run_command": run_command,
    }

    tool_definitions = [
        {
            "type": "function",
            "function": {
                "name": "list_project_files",
                "description": "List files in the project workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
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
                        "query": {
                            "type": "string",
                            "description": "Text to search for",
                        }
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
        {
            "type": "function",
            "function": {
                "name": "write_file",
                "description": (
                    "Create a new file or replace an existing file "
                    "in the project workspace."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Relative path to the file",
                        },
                        "content": {
                            "type": "string",
                            "description": "Complete file contents",
                        },
                    },
                    "required": ["path", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": (
                    "Replace an exact section of an existing file. "
                    "The old text must occur exactly once."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Relative path to the file",
                        },
                        "old_text": {
                            "type": "string",
                            "description": "Exact existing text to replace",
                        },
                        "new_text": {
                            "type": "string",
                            "description": "Replacement text",
                        },
                    },
                    "required": ["path", "old_text", "new_text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_command",
                "description": (
                    "Run an approved development command in the project "
                    "workspace. Available commands include pytest, ruff, "
                    "and read-only git inspection."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "enum": ["python", "pytest", "ruff", "git"],
                        },
                        "args": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Arguments passed to the command",
                        },
                    },
                    "required": ["command"],
                },
            },
        },
    ]

    return available_functions, tool_definitions
