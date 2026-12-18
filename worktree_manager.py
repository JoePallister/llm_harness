import argparse
import re
import subprocess
from pathlib import Path


def git(repo, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=check
    )


def validate_repo(repo):
    repo = Path(repo).resolve()

    result = git(repo, "rev-parse", "--show-toplevel")
    root = Path(result.stdout.strip()).resolve()

    return root


def create_task(repo, task):
    repo = validate_repo(repo)

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", task):
        raise ValueError("Use a lowercase task slug, e.g. fix-calculator")

    # Don't accidentally omit uncommitted work.
    status = git(repo, "status", "--porcelain", "--untracked-files=all").stdout

    if status.strip():
        raise RuntimeError("Repository is not clean. Commit or stash changes first.")

    branch = f"agent/{task}"
    parent = repo.parent / f"{repo.name}-agent-worktrees"
    path = parent / task

    if path.exists():
        raise RuntimeError(f"Worktree path already exists: {path}")

    branch_check = git(
        repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False
    )

    if branch_check.returncode == 0:
        raise RuntimeError(f"Branch already exists: {branch}")

    parent.mkdir(parents=True, exist_ok=True)

    git(repo, "worktree", "add", "-b", branch, str(path), "HEAD")

    print(f"Created task: {task}")
    print(f"Branch:       {branch}")
    print(f"Workspace:    {path}")


def list_tasks(repo):
    repo = validate_repo(repo)

    result = git(repo, "worktree", "list")

    print(result.stdout)


def inspect_task(repo, task):
    repo = validate_repo(repo)

    path = repo.parent / f"{repo.name}-agent-worktrees" / task

    if not path.is_dir():
        raise RuntimeError("Task worktree does not exist")

    print("STATUS:")
    print(git(path, "status", "--short").stdout)

    print("DIFF:")
    print(git(path, "diff", "HEAD", "--").stdout)

    print("UNTRACKED FILES:")
    print(git(path, "ls-files", "--others", "--exclude-standard").stdout)


def remove_task(repo, task):
    repo = validate_repo(repo)

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", task):
        raise ValueError("Invalid task name")

    path = repo.parent / f"{repo.name}-agent-worktrees" / task

    if not path.is_dir():
        raise RuntimeError("Task worktree does not exist")

    # No force: Git refuses to remove uncommitted work.
    git(repo, "worktree", "remove", str(path))

    print(f"Removed worktree: {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["create", "list", "inspect", "remove"])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--task")

    args = parser.parse_args()

    if args.action == "create":
        create_task(args.repo, args.task)

    elif args.action == "list":
        list_tasks(args.repo)

    elif args.action == "inspect":
        inspect_task(args.repo, args.task)

    elif args.action == "remove":
        remove_task(args.repo, args.task)


if __name__ == "__main__":
    main()
