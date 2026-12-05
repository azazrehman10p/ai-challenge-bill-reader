# LLM trajectory and prompts (guide §8.4)

| File | Contents |
|---|---|
| [`trajectory.md`](trajectory.md) | LLM interaction history: the full Claude Code development session. It shows the user prompts, the assistant's messages, every tool call, truncated tool results and the context-compaction summaries. |
| [`coding-agent-prompts.md`](coding-agent-prompts.md) | Every prompt given to the coding agent, in order. It includes answers to the agent's questions and plan feedback. |
| [`initial_promp.md`](initial_promp.md) | The original requirements prompt |
| [`api-prompts.md`](api-prompts.md) | The prompts, tool definition and output schemas the solution sends to the LLM APIs at runtime |
| [`export_trajectory.py`](export_trajectory.py) | Regenerates the first two files from the local Claude Code session logs, with personal identifiers redacted |

Regenerate from the repository root with `python3 prompts/export_trajectory.py`.
