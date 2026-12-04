# Use beysim with an AI agent

Everything in beysim works without the app: an MCP server for chat agents, a command line with JSON output and an HTTP API while the app runs. All three share your workspace, so anything an agent makes shows up in the app.

## MCP

Add beysim to Claude Code:

```
$ claude mcp add beysim -- python3 /path/to/beysim/beysim.py mcp
```

Any MCP client works the same way: the command is `python3 /path/to/beysim/beysim.py mcp` over stdio. The server exposes 72 tools covering beys, the catalog, checks, every simulation, calibration, competitive play, CAD and manufacturing. Simulations wait up to `wait` seconds, then return a job id for `get_job`. See the [MCP tool reference](#ref-mcp).

Then ask in plain language:

> Make a copy of Storm Pegasus 105RF with a C145 track, battle it 20 times against Earth Eagle 145WD in the BB-10 stadium and give me the win rate with its interval.

## Command line

Every command takes `--json` for machine-readable output:

```
$ python3 beysim.py --json check striker
$ python3 beysim.py --json battle striker stock-attack -n 8
$ python3 beysim.py api properties '{"bid": "striker"}'
```

`beysim api FUNCTION JSON` calls any API function directly. See the [CLI reference](#ref-cli).

## HTTP

While the app runs, the same functions answer at `/api/…` on its address. Requests need the `X-Token` header from the session, and the server only accepts connections addressed to this computer. See [HTTP API](#agents-http).

## The scripting console

The **Script Console** panel runs Python inside beysim with `api`, `engine`, `bey(id)`, `run(kind, ...)` and `show(id)` ready. It is left out of MCP on purpose, so text inside an imported design cannot steer an agent into running arbitrary code. See [Scripting console](#console).
