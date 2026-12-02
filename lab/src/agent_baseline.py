from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from config import LabConfig, load_config
from memory_store import estimate_tokens, extract_profile_updates, answer_from_facts


@dataclass
class SessionState:
    messages: list[dict[str, str]] = field(default_factory=list)
    token_usage: int = 0
    prompt_tokens_processed: int = 0


class BaselineAgent:
    """Deterministic offline agent with history confined to a user/thread pair."""
    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.sessions: dict[str, SessionState] = {}
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        import json
        key = json.dumps([user_id, thread_id], ensure_ascii=False)
        self._thread_keys = getattr(self, '_thread_keys', {})
        self._thread_keys.setdefault(thread_id, set()).add(key)
        return self._reply_offline(key, message)

    def token_usage(self, thread_id: str) -> int:
        return sum(self.sessions[k].token_usage for k in getattr(self, '_thread_keys', {}).get(thread_id, ()))

    def prompt_token_usage(self, thread_id: str) -> int:
        return sum(self.sessions[k].prompt_tokens_processed for k in getattr(self, '_thread_keys', {}).get(thread_id, ()))

    def compaction_count(self, thread_id: str) -> int:
        return 0

    def memory_file_size(self, user_id: str) -> int:
        return 0

    def _reply_offline(self, thread_id: str, message: str) -> dict[str, Any]:
        state = self.sessions.setdefault(thread_id, SessionState())
        state.messages.append({'role': 'user', 'content': message})
        prompt_tokens = sum(estimate_tokens(m['content']) for m in state.messages)
        facts = {}
        for item in state.messages:
            if item['role'] == 'user':
                facts.update(extract_profile_updates(item['content']))
        response = answer_from_facts(facts, message)
        state.messages.append({'role': 'assistant', 'content': response})
        state.token_usage += estimate_tokens(message) + estimate_tokens(response)
        state.prompt_tokens_processed += prompt_tokens
        return {'response': response, 'prompt_tokens': prompt_tokens, 'mode': 'offline'}

    def _maybe_build_langchain_agent(self):
        raise NotImplementedError('Optional live mode is not implemented')
