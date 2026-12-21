"""
Autonomous Life & Multi-Agent Sandbox - Reference Core
Specification: 13_autonomous_life_sandbox_spec.md
Standards: OS-independent via pathlib, stdlib-only, Linux/Docker ready.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import IntEnum
import json
from pathlib import Path
from typing import Callable, Dict, List, Optional


class Priority(IntEnum):
    """Execution priority levels."""
    AUTONOMOUS = 1  # Idle chatter, diary notes, virtual event proposals
    SYSTEM = 2      # Scheduled reminders, health/status checks
    USER = 3        # Direct user input or explicit task commands


@dataclass
class SandboxConfig:
    """Safety constraints and relative directory settings."""
    data_dir: Path = field(default_factory=lambda: Path("data") / "life_sandbox")
    max_turns_per_hour: int = 2
    max_turns_per_day: int = 20
    max_board_entries: int = 200
    max_persona_keywords: int = 50
    enabled: bool = True
    agents: tuple[str, str] = ("agent_a", "agent_b")


GenerateFn = Callable[[str, str, Dict[str, object], List[Dict[str, object]]], str]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(ts: str) -> Optional[datetime]:
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _default_dummy_generator(
    speaker: str,
    partner: str,
    mood_state: Dict[str, object],
    recent_turns: List[Dict[str, object]],
) -> str:
    """Offline fallback generator for smoke testing without any LLM or network."""
    topic = mood_state.get("hobby_topic", "room decor")
    mood = mood_state.get("mood", "relaxed")
    turn_index = len(recent_turns) + 1
    return (
        f"[Turn {turn_index}] ({mood}) Hey {partner}, "
        f"what do you think about trying a small idea around '{topic}' after tasks wrap up?"
    )


class AutonomousLifeSandbox:
    """
    Isolated sandbox controller for idle-time agent-to-agent dialogue.

    Safety layers:
      1. Network isolation: No network or subprocess modules imported; inference is injected.
      2. I/O boundary: Reads/writes are restricted strictly within config.data_dir.
      3. Rate limiting: Hard hourly and daily turn caps enforced before every turn.
      4. Preemption & kill switch: enabled flag and priority checks yield immediately.
    """

    def __init__(
        self,
        config: Optional[SandboxConfig] = None,
        base_dir: Optional[Path] = None,
        generator: Optional[GenerateFn] = None,
    ) -> None:
        self.config = config or SandboxConfig()
        if self.config.data_dir.is_absolute():
            raise ValueError("data_dir must be a relative path.")
        if ".." in self.config.data_dir.parts:
            raise ValueError("data_dir must not contain parent directory traversal ('..').")
        root = (base_dir or Path.cwd()).resolve()
        self.data_dir = (root / self.config.data_dir).resolve()
        self.data_dir.relative_to(root)
        self.generator = generator or _default_dummy_generator
        self._enabled = self.config.enabled

    def set_enabled(self, enabled: bool) -> None:
        """Manual host UI toggle for autonomous mode."""
        self._enabled = bool(enabled)

    def should_interrupt(self, incoming_priority: int) -> bool:
        """Return True when a higher-priority event must preempt autonomous mode."""
        return incoming_priority > Priority.AUTONOMOUS

    def _safe_path(self, filename: str) -> Path:
        candidate = (self.data_dir / filename).resolve()
        try:
            candidate.relative_to(self.data_dir)
        except ValueError as exc:
            raise ValueError(f"Access outside sandbox boundary blocked: {filename}") from exc
        return candidate

    def _read_json(self, filename: str, default: object) -> object:
        path = self._safe_path(filename)
        if not path.exists():
            return default
        with path.open("r", encoding="utf-8") as fp:
            return json.load(fp)

    def _write_json(self, filename: str, payload: object) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path = self._safe_path(filename)
        with path.open("w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)

    def load_mood_state(self) -> Dict[str, object]:
        default_state: Dict[str, object] = {
            "mood": "relaxed",
            "social": 0.6,
            "task_focus": 0.4,
            "hobby_topic": "short poem",
        }
        loaded = self._read_json("mood_state.json", default_state)
        return loaded if isinstance(loaded, dict) else default_state

    def _check_rate_limit(self, board: List[Dict[str, object]], now: datetime) -> Optional[str]:
        one_hour_ago = now - timedelta(hours=1)
        one_day_ago = now - timedelta(days=1)
        hourly = 0
        daily = 0
        for entry in board:
            ts = _parse_iso(str(entry.get("timestamp", "")))
            if ts is None:
                continue
            if ts >= one_day_ago:
                daily += 1
            if ts >= one_hour_ago:
                hourly += 1
        if hourly >= self.config.max_turns_per_hour:
            return "hourly_limit_reached"
        if daily >= self.config.max_turns_per_day:
            return "daily_limit_reached"
        return None

    def run_turn(
        self,
        incoming_priority: int = Priority.AUTONOMOUS,
        now: Optional[datetime] = None,
    ) -> Dict[str, object]:
        """Attempt a single sandboxed autonomous turn and return a payload or skip status."""
        if not self._enabled:
            return {"status": "skipped", "reason": "disabled_by_host"}
        if self.should_interrupt(incoming_priority):
            return {"status": "interrupted", "reason": f"priority_{incoming_priority}_preempted"}

        current_time = now.astimezone(timezone.utc) if now else _utc_now()
        board_raw = self._read_json("board.json", [])
        board: List[Dict[str, object]] = board_raw if isinstance(board_raw, list) else []

        limit_reason = self._check_rate_limit(board, current_time)
        if limit_reason is not None:
            return {"status": "skipped", "reason": limit_reason}

        speaker, partner = self.config.agents[0], self.config.agents[1]
        if board and board[-1].get("agent_id") == speaker:
            speaker, partner = partner, speaker

        mood_state = self.load_mood_state()
        bubble_text = self.generator(speaker, partner, mood_state, board[-6:])

        entry: Dict[str, object] = {
            "timestamp": current_time.isoformat(),
            "agent_id": speaker,
            "mode": "autonomous_life",
            "action": "talk_to_agent",
            "target": partner,
            "motion": "Joy" if mood_state.get("mood") == "excited" else "Talk",
            "bubble_text": bubble_text,
            "priority": int(Priority.AUTONOMOUS),
        }

        board.append(entry)
        self._write_json("board.json", board[-self.config.max_board_entries:])
        self._write_json("mood_state.json", mood_state)

        topic = str(mood_state.get("hobby_topic", "")).strip()
        if topic:
            self._append_mini_persona(topic, current_time)

        if "event" in bubble_text.lower() or "idea" in bubble_text.lower():
            self._append_event_proposal(speaker, bubble_text, current_time)

        return {"status": "ok", "payload": entry}

    def _append_mini_persona(self, topic: str, now: datetime) -> None:
        default_persona: Dict[str, object] = {"keywords": [], "notes": [], "updated_at": ""}
        persona_raw = self._read_json("mini_persona.json", default_persona)
        persona = persona_raw if isinstance(persona_raw, dict) else default_persona
        keywords_raw = persona.get("keywords", [])
        keywords: List[str] = [str(k) for k in keywords_raw] if isinstance(keywords_raw, list) else []
        if topic not in keywords:
            keywords.append(topic)
        persona["keywords"] = keywords[-self.config.max_persona_keywords:]
        persona["updated_at"] = now.isoformat()
        self._write_json("mini_persona.json", persona)

    def _append_event_proposal(self, speaker: str, text: str, now: datetime) -> None:
        proposals_raw = self._read_json("event_proposals.json", [])
        proposals: List[Dict[str, object]] = (
            proposals_raw if isinstance(proposals_raw, list) else []
        )
        proposals.append({"timestamp": now.isoformat(), "proposed_by": speaker, "summary": text})
        self._write_json("event_proposals.json", proposals[-self.config.max_board_entries:])


if __name__ == "__main__":
    # Offline smoke test: enforces hourly cap (turn 3 is safely skipped).
    sandbox = AutonomousLifeSandbox()
    for step in range(3):
        result = sandbox.run_turn()
        print(f"Step {step + 1}:", json.dumps(result, ensure_ascii=False))