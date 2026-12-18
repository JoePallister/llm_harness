* This assumes a running ollama model, with the address stated in config.py.

* Run agent.py to start. In call_model we pass in the tools defined in TOOL_DEFINITIONS (tools.py). The model then knows what it can call. In tool_calls we pick up what tools the agent wants to use, WE then execute them, and the result is sent back to the agent as more context.

* E.g. if we ask "Inspect the project and tell me what files it contains and what the application does" with the workspace ./workspace, the first iteration the agent will have no context apart from the available tools. It will send back a request to use a tool e.g. "list_project_files". WE then run this and send back the output. Iteration 2 is the LLM sumarizing that output.

* It can write files, e.g. 

What should the agent do? Create a file called hello.py containing a function that returns "Hello from my coding agent". Then read the file back and show me its contents.
Workspace path: ./workspace

will write a hello.py in ./workspace