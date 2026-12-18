import json
import requests
import time
from pathlib import Path

from config import OLLAMA_URL, MODEL, MAX_ITERATIONS
from tools import create_toolset
from logging_utils import log_event


def call_model(messages, tool_definitions):

    response = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": MODEL,
            "messages": messages,
            "tools": tool_definitions,
            "stream": False,
            "think": False,
        },
        timeout=300,
    )

    response.raise_for_status()

    return response.json()["message"]


def execute_tool(tool_call, available_functions):

    function_data = tool_call.get("function", {})
    name = function_data.get("name")
    arguments = function_data.get("arguments", {})

    started = time.monotonic()

    print(f"\n[TOOL REQUEST] {name}")
    print(f"[ARGUMENTS] {arguments}")

    try:
        function = available_functions.get(name)

        if function is None:
            raise ValueError(f"Unknown tool: {name}")

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object")

        result = function(**arguments)

        log_event(
            "tool_execution",
            tool=name,
            arguments=arguments,
            status="success",
            duration_ms=round((time.monotonic() - started) * 1000),
            result_size=len(json.dumps(result)),
        )

        print("[TOOL SUCCESS]")

        return json.dumps(result)

    except Exception as error:
        log_event(
            "tool_execution",
            tool=name,
            arguments=arguments,
            status="error",
            error=str(error),
            duration_ms=round((time.monotonic() - started) * 1000),
        )

        print(f"[TOOL ERROR] {error}")

        return json.dumps({"error": str(error)})


def run_agent(task, workspace_root):

    workspace_root = Path(workspace_root).resolve()

    if not workspace_root.is_dir():
        raise ValueError(f"Workspace does not exist: {workspace_root}")

    available_functions, tool_definitions = create_toolset(workspace_root)

    # Simple task classification for our current development stage.
    requires_tests = any(word in task.lower() for word in ["test", "tests", "pytest"])

    file_changed = False
    tests_passed = False
    test_command_executed = False

    log_event(
        "task_started",
        task=task,
        workspace=str(workspace_root),
        model=MODEL,
    )

    print(f"\n[WORKSPACE] {workspace_root}")

    messages = [
        {
            "role": "system",
            "content": (
                "You are an autonomous software engineering agent.\n"
                "Complete the requested task by actually modifying "
                "the project when required.\n"
                "Inspect existing code before changing it.\n"
                "Read back files you create or modify.\n"
                "Run relevant tests and fix failures.\n"
                "Never claim tests passed unless you executed them "
                "and received a successful result.\n"
                "Do not merely describe work you intend to do.\n"
            ),
        },
        {"role": "user", "content": task},
    ]

    for iteration in range(MAX_ITERATIONS):
        print(f"\n[AGENT ITERATION {iteration + 1}]")

        assistant_message = call_model(
            messages,
            tool_definitions,
        )

        messages.append(assistant_message)

        tool_calls = assistant_message.get("tool_calls") or []

        # The model believes it has finished.
        if not tool_calls:
            if requires_tests and not file_changed:
                reminder = (
                    "You have not created or modified a test file yet. "
                    "The task is not complete. Inspect the source code "
                    "and create the required tests using write_file "
                    "or edit_file."
                )

            elif requires_tests and not test_command_executed:
                reminder = (
                    "You have modified files, but you have not run "
                    "pytest. The task is not complete. Use run_command "
                    "to execute pytest."
                )

            elif requires_tests and not tests_passed:
                reminder = (
                    "The tests have not passed successfully. "
                    "Investigate the failures, fix the problems, "
                    "and run pytest again."
                )

            else:
                final_response = assistant_message.get("content", "")

                print("\n[FINAL RESPONSE]")
                print(final_response)

                log_event(
                    "task_completed",
                    workspace=str(workspace_root),
                    iterations=iteration + 1,
                )

                return final_response

            print(f"\n[CONTROLLER] {reminder}")

            messages.append(
                {
                    "role": "user",
                    "content": reminder,
                }
            )

            continue

        # Execute requested tools.
        for tool_call in tool_calls:
            function_data = tool_call.get("function", {})
            name = function_data.get("name")
            arguments = function_data.get("arguments", {})

            result = execute_tool(
                tool_call,
                available_functions,
            )

            messages.append(
                {
                    "role": "tool",
                    "tool_name": name,
                    "content": result,
                }
            )

            # Track actual successful operations.
            try:
                result_data = json.loads(result)
            except (TypeError, json.JSONDecodeError):
                result_data = {}

            if name in ["write_file", "edit_file"] and result_data.get("success"):
                file_changed = True

            if name == "run_command":
                command = arguments.get("command")
                args = arguments.get("args", [])

                is_pytest = command == "pytest" or (
                    command == "python"
                    and len(args) >= 2
                    and args[:2] == ["-m", "pytest"]
                )

                if is_pytest:
                    test_command_executed = True

                    if result_data.get("success"):
                        tests_passed = True
                    else:
                        tests_passed = False

    print("\n[STOPPED] Maximum iterations reached.")

    log_event(
        "task_stopped",
        workspace=str(workspace_root),
        reason="maximum_iterations",
        file_changed=file_changed,
        test_command_executed=test_command_executed,
        tests_passed=tests_passed,
    )

    return "Task incomplete: maximum iterations reached."


if __name__ == "__main__":
    task = input("What should the agent do? ")

    workspace = input("Workspace path: ").strip()

    run_agent(task, workspace)
