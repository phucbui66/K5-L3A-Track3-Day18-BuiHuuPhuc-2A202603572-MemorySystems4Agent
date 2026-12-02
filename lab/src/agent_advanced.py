from __future__ import annotations
from dataclasses import dataclass
from typing import Any
import json
from config import LabConfig, load_config
from memory_store import (CompactMemoryManager, UserProfileStore, estimate_tokens,
                          extract_profile_updates, parse_facts, answer_from_facts)


@dataclass
class AgentContext:
    user_id: str
    memory_path: str


class AdvancedAgent:
    """Profile on disk plus per-user/thread recent messages and compact summary."""
    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.profile_store = UserProfileStore(self.config.state_dir / 'profiles')
        self.compact_memory = CompactMemoryManager(self.config.compact_threshold_tokens, self.config.compact_keep_messages)
        self.thread_tokens: dict[str, int] = {}
        self.thread_prompt_tokens: dict[str, int] = {}
        self._thread_keys: dict[str, set[str]] = {}
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        key = json.dumps([user_id, thread_id], ensure_ascii=False)
        self._thread_keys.setdefault(thread_id, set()).add(key)
        return self._reply_offline(user_id, key, message)

    def token_usage(self, thread_id: str) -> int:
        return sum(self.thread_tokens.get(k, 0) for k in self._thread_keys.get(thread_id, ()))

    def prompt_token_usage(self, thread_id: str) -> int:
        return sum(self.thread_prompt_tokens.get(k, 0) for k in self._thread_keys.get(thread_id, ()))

    def memory_file_size(self, user_id: str) -> int:
        return self.profile_store.file_size(user_id)

    def compaction_count(self, thread_id: str) -> int:
        return sum(self.compact_memory.compaction_count(k) for k in self._thread_keys.get(thread_id, ()))

    def _reply_offline(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        self.profile_store.update(user_id, extract_profile_updates(message))
        self.compact_memory.append(thread_id, 'user', message)
        prompt_tokens = self._estimate_prompt_context_tokens(user_id, thread_id)
        response = self._offline_response(user_id, thread_id, message)
        self.compact_memory.append(thread_id, 'assistant', response)
        self.thread_tokens[thread_id] = self.thread_tokens.get(thread_id, 0) + estimate_tokens(message) + estimate_tokens(response)
        self.thread_prompt_tokens[thread_id] = self.thread_prompt_tokens.get(thread_id, 0) + prompt_tokens
        return {'response': response, 'prompt_tokens': prompt_tokens, 'mode': 'offline'}

    def _estimate_prompt_context_tokens(self, user_id: str, thread_id: str) -> int:
        context = self.compact_memory.context(thread_id)
        return (estimate_tokens(self.profile_store.read_text(user_id)) + estimate_tokens(context['summary'])
                + sum(estimate_tokens(m['content']) for m in context['messages']))

    def _offline_response(self, user_id: str, thread_id: str, message: str) -> str:
        context = self.compact_memory.context(thread_id)
        facts = parse_facts(context['summary'])
        for item in context['messages']:
            if item['role'] == 'user':
                facts.update(extract_profile_updates(item['content']))
        # The durable profile is authoritative, including corrections from other threads.
        facts.update(self.profile_store.facts(user_id))
        return answer_from_facts(facts, message)

    def _maybe_build_langchain_agent(self):
        raise NotImplementedError('Optional live mode is not implemented')
