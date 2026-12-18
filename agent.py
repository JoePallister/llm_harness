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

    # Create tools scoped to this task's workspace.
    available_functions, tool_definitions = create_toolset(workspace_root)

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
                "You are a software engineering assistant. "
                "You can inspect the project using the tools provided. "
                "Use tools when necessary. "
                "Do not claim to have inspected files unless you have."
            ),
        },
        {"role": "user", "content": task},
    ]

    try:
        for iteration in range(MAX_ITERATIONS):
            print(f"\n[AGENT ITERATION {iteration + 1}]")

            assistant_message = call_model(
                messages,
                tool_definitions,
            )

            messages.append(assistant_message)

            tool_calls = assistant_message.get("tool_calls") or []

            # No more tools requested: the model has finished.
            if not tool_calls:
                final_response = assistant_message.get("content", "")

                print("\n[FINAL RESPONSE]")
                print(final_response)

                log_event(
                    "task_completed",
                    workspace=str(workspace_root),
                    iterations=iteration + 1,
                )

                return final_response

            # Execute each requested tool.
            for tool_call in tool_calls:
                name = tool_call["function"]["name"]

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

        print("\n[STOPPED] Maximum iterations reached.")

        log_event(
            "task_stopped",
            workspace=str(workspace_root),
            reason="maximum_iterations",
        )

    except Exception as error:
        log_event(
            "task_failed",
            workspace=str(workspace_root),
            error=str(error),
        )
        raise


if __name__ == "__main__":
    task = input("What should the agent do? ")

    workspace = input("Workspace path: ").strip()

    run_agent(task, workspace)
