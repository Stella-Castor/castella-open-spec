# 13. Autonomous Life & Multi-Agent Sandbox Specification

## 1. Overview
This specification defines a minimal, decoupled sandbox framework for idle-time multi-agent dialogue (`agent_a` and `agent_b`) and lightweight shared state persistence. It allows agents to hold short, bounded conversations and record virtual event ideas without affecting host task responsiveness or exposing external resources.

## 2. Four-Layer Safety Design
1. **Network Isolation**: During autonomous mode, external network access and OS command execution tools are disabled. Only local inference backends (e.g., Ollama / vLLM) or offline mock generators are used.
2. **I/O Boundary**: All file reads and writes are strictly constrained via OS-independent `pathlib` relative paths under `data/life_sandbox/`. Parent directory traversal (`..`) and absolute paths are rejected.
3. **Rate Limiter**: The loop enforces hard turn caps (default: max `2` turns/hour, max `20` turns/day) to prevent runaway loops and unnecessary GPU load.
4. **User-Priority Interrupt & Kill Switch**: Host UI provides an immediate ON/OFF toggle (`enabled`), and higher-priority events immediately preempt autonomous turns.

## 3. Directory & Runtime Data Layout (Docker-Ready)
Runtime state lives strictly inside `data/life_sandbox/` (excluded via `.gitignore`), enabling container deployments that mount only the data directory.

```text
repository_root/
├─ 13_autonomous_life_sandbox_spec.md
├─ 13_autonomous_life_sandbox_spec.md.ots   # Optional OpenTimestamps proof
├─ 13_autonomous_life_sandbox_core.py
└─ data/
   └─ life_sandbox/                         # .gitignore target (volume mount point)
      ├─ mood_state.json                    # Internal mood and topic parameters
      ├─ board.json                         # Shared dialogue log
      ├─ event_proposals.json               # Virtual event proposal log
      └─ mini_persona.json                  # Lightweight accumulated keywords/notes
```

## 4. State Schema (`mood_state.json`)
- `mood` (string): Current mood label (e.g., `relaxed`, `excited`, `sleepy`)
- `social` (number): Tendency to initiate an agent-to-agent turn
- `task_focus` (number): Focus weight allocated to host tasks
- `hobby_topic` (string): Current conversation seed (e.g., `short poem`, `room decor`, `game`)

## 5. Interrupt Priority (`priority`)
- `3` (`USER`): Direct user input or explicit task command (immediately preempts autonomous mode)
- `2` (`SYSTEM`): Scheduled reminders and system status checks
- `1` (`AUTONOMOUS`): Idle-time dialogue, notes, and virtual event proposals

## 6. Two-Agent Dialogue & Lightweight Memory
- A single local inference backend serves two persona prompts (`agent_a` and `agent_b`) in alternating turns.
- Dialogue entries are appended to `board.json`; event-related messages are recorded in `event_proposals.json`.
- No model fine-tuning is performed. Extracted topic tags and short notes accumulate inside `mini_persona.json` as lightweight shared context.

## 7. Optional Client Payload (WebSocket JSON)
```json
{
  "agent_id": "agent_a",
  "mode": "autonomous_life",
  "action": "talk_to_agent",
  "target": "agent_b",
  "motion": "Joy",
  "bubble_text": "Want to plan a mini room event after tasks wrap up?",
  "priority": 1
}
```