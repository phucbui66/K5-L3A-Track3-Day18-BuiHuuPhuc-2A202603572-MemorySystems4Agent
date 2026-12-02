from __future__ import annotations
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
import json
import tempfile
import unicodedata
from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding='utf-8'))


def recall_points(answer: str, expected: list[str]) -> float:
    if not expected:
        return 0.0
    norm = lambda text: unicodedata.normalize('NFC', text).casefold()
    found = sum(norm(item) in norm(answer) for item in expected)
    return 1.0 if found == len(expected) else 0.5 if found else 0.0


def heuristic_quality(answer: str, expected: list[str]) -> float:
    # 80% coverage, 20% concision; no credit for an empty response.
    if not answer.strip():
        return 0.0
    return 4 * recall_points(answer, expected) + (1 if len(answer) <= 600 else 0)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    users = {conv['user_id'] for conv in conversations}
    before = sum(agent.memory_file_size(user) for user in users)
    threads = []
    recall, quality = [], []
    for index, conv in enumerate(conversations):
        user = conv['user_id']
        thread = f'train-{index}'
        threads.append(thread)
        for message in conv['turns']:
            agent.reply(user, thread, message)
        for number, question in enumerate(conv['recall_questions']):
            thread = f'recall-{index}-{number}'
            threads.append(thread)
            answer = agent.reply(user, thread, question['question'])['response']
            recall.append(recall_points(answer, question['expected_contains']))
            quality.append(heuristic_quality(answer, question['expected_contains']))
    return BenchmarkRow(
        agent_name, sum(agent.token_usage(t) for t in threads),
        sum(agent.prompt_token_usage(t) for t in threads),
        sum(recall) / len(recall) if recall else 0,
        sum(quality) / len(quality) if quality else 0,
        sum(agent.memory_file_size(user) for user in users) - before,
        sum(agent.compaction_count(t) for t in threads))


def format_rows(rows: list[BenchmarkRow]) -> str:
    header = '| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |'
    lines = [header, '|---|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        lines.append(f'| {r.agent_name} | {r.agent_tokens_only} | {r.prompt_tokens_processed} | {r.recall_score:.3f} | {r.response_quality:.3f} | {r.memory_growth_bytes} | {r.compactions} |')
    return '\n'.join(lines)


def main() -> None:
    config = load_config(Path(__file__).resolve().parents[2])
    for title, filename in [('Standard benchmark', 'conversations.json'), ('Long-context stress benchmark', 'advanced_long_context.json')]:
        with tempfile.TemporaryDirectory(prefix='memory-lab-') as state:
            suite = replace(config, state_dir=Path(state), live_mode=False)
            conversations = load_conversations(config.data_dir / filename)
            rows = [run_agent_benchmark(name, cls(suite, force_offline=True), conversations, suite)
                    for name, cls in [('Baseline', BaselineAgent), ('Advanced', AdvancedAgent)]]
            print(title)
            print(format_rows(rows))
            print()


if __name__ == '__main__':
    main()
