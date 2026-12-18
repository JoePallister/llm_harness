import json
import requests

from config import OLLAMA_URL, MODEL, MAX_ITERATIONS
from tools import TOOL_DEFINITIONS, AVAILABLE_FUNCTIONS


def call_model(messages):

    response = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": MODEL,
            "messages": messages,
            "tools": TOOL_DEFINITIONS,
            "stream": False,
            "think": False,
        },
        timeout=300,
    )

    response.raise_for_status()

    return response.json()["message"]


def execute_tool(tool_call):

    name = tool_call["function"]["name"]
    arguments = tool_call["function"]["arguments"]

    print(f"\n[TOOL REQUEST] {name}")
    print(f"[ARGUMENTS] {arguments}")

    function = AVAILABLE_FUNCTIONS.get(name)

    if function is None:
        return f"Error: Unknown tool '{name}'"

    try:
        result = function(**arguments)
        return json.dumps(result)

    except Exception as error:
        return f"Tool execution failed: {error}"


def run_agent(task):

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

    for iteration in range(MAX_ITERATIONS):
        print(f"\n[AGENT ITERATION {iteration + 1}]")

        assistant_message = call_model(messages)

        messages.append(assistant_message)

        tool_calls = assistant_message.get("tool_calls") or []

        # No more tools requested: the model has finished.
        if not tool_calls:
            print("\n[FINAL RESPONSE]")
            print(assistant_message.get("content", ""))
            return

        # Execute each requested tool.
        for tool_call in tool_calls:
            name = tool_call["function"]["name"]

            result = execute_tool(tool_call)

            messages.append({"role": "tool", "tool_name": name, "content": result})

    print("\n[STOPPED] Maximum iterations reached.")


if __name__ == "__main__":
    task = input("What should the agent do? ")

    run_agent(task)
