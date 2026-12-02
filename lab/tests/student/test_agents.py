from __future__ import annotations
from dataclasses import replace
from pathlib import Path
import unicodedata
import pytest
from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import UserProfileStore, CompactMemoryManager, extract_profile_updates, estimate_tokens


def make_config(tmp_path: Path):
    return replace(load_config(), state_dir=tmp_path / 'state', compact_threshold_tokens=100,
                   compact_keep_messages=2, live_mode=False)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path / 'profiles')
    assert store.read_text('Mai') == ''
    path = store.write_text('Mai', 'Osaka; Osaka')
    assert path.is_file()
    assert store.edit_text('Mai', 'Osaka', 'Kyoto')
    assert UserProfileStore(store.root_dir).read_text('Mai') == 'Kyoto; Osaka'
    assert not store.edit_text('Mai', 'Tokyo', 'Kyoto')
    assert store.file_size('Mai') == len('Kyoto; Osaka'.encode('utf-8'))


def test_compact_trigger(tmp_path: Path) -> None:
    manager = CompactMemoryManager(100, 2)
    manager.append('a', 'user', 'Mình tên là Trúc Mai.')
    for i in range(12):
        manager.append('a', 'user', f'{i} ' + 'Thảo luận kiến trúc phần mềm. ' * 20)
    recent = [{'role': 'user', 'content': 'Tin gần nhất'}, {'role': 'assistant', 'content': 'Đã nhận'}]
    for m in recent:
        manager.append('a', m['role'], m['content'])
    ctx = manager.context('a')
    assert ctx['messages'][-2:] == recent
    assert manager.compaction_count('a') >= 2
    assert 'Trúc Mai' in ctx['summary']
    assert estimate_tokens(ctx['summary']) < estimate_tokens('Thảo luận kiến trúc phần mềm. ' * 240)
    assert manager.compaction_count('b') == 0
    assert manager.context('b')['messages'] == []


def test_cross_session_recall(tmp_path: Path) -> None:
    cfg = make_config(tmp_path)
    baseline, advanced = BaselineAgent(cfg, True), AdvancedAgent(cfg, True)
    for agent in (baseline, advanced):
        agent.reply('mai', 'learn', 'Mình tên là Trúc Mai. Mình sống ở Kyoto.')
        assert 'Trúc Mai' in agent.reply('mai', 'learn', 'Mình tên gì?')['response']
    assert 'Trúc Mai' not in baseline.reply('mai', 'fresh', 'Mình tên gì?')['response']
    restarted = AdvancedAgent(cfg, True)
    answer = restarted.reply('mai', 'fresh', 'Tên mình và nơi mình sống là gì?')['response']
    assert 'Trúc Mai' in answer and 'Kyoto' in answer


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    cfg = make_config(tmp_path)
    baseline, advanced = BaselineAgent(cfg, True), AdvancedAgent(cfg, True)
    for i in range(25):
        message = ('Thiết kế hàng đợi và xử lý giao dịch phân tán. ' * 30) + str(i)
        baseline.reply('mai', 'long', message)
        advanced.reply('mai', 'long', message)
    assert advanced.compaction_count('long') > 0
    assert 0 < advanced.prompt_token_usage('long') < baseline.prompt_token_usage('long')


@pytest.mark.parametrize('message', [
    'Đồ uống yêu thích của mình là gì.',
    'Nhắc lại giúp mình: tên và mình nuôi con gì.',
    'Mình đang sống ở Kyoto phải không?',
])
def test_question_without_question_mark_is_not_a_fact(message):
    assert extract_profile_updates(message) == {}


def test_correction_and_noise_outside_dataset(tmp_path):
    agent = AdvancedAgent(make_config(tmp_path), True)
    agent.reply('mai', 'one', 'Mình sống ở Osaka. Mình làm data scientist.')
    agent.reply('mai', 'one', 'Mình không còn ở Osaka, giờ mình chuyển sang sống ở Kyoto.')
    agent.reply('mai', 'one', 'Tokyo chỉ là nơi đi họp, mình không sống ở đó.')
    agent.reply('mai', 'one', 'Giờ mình chuyển sang platform engineer.')
    result = AdvancedAgent(agent.config, True).reply('mai', 'new', 'Mình ở đâu và làm nghề gì?')['response']
    assert 'Kyoto' in result and 'platform engineer' in result
    assert all(x not in result for x in ('Osaka', 'Tokyo', 'data scientist'))


@pytest.mark.parametrize('cls', [BaselineAgent, AdvancedAgent])
def test_users_sharing_thread_name_stay_isolated(tmp_path, cls):
    agent = cls(make_config(tmp_path), True)
    agent.reply('A', 'shared', 'Mình tên là Trúc Mai.')
    agent.reply('a', 'shared', 'Mình tên là Hải Bình.')
    answer = agent.reply('A', 'shared', 'Mình tên gì?')['response']
    assert 'Trúc Mai' in answer and 'Hải Bình' not in answer


def test_unicode_and_interest_list(tmp_path):
    message = unicodedata.normalize('NFD', 'Mình tên là Trúc Mai. Mình thích Rust, robotics và toán.')
    updates = extract_profile_updates(message)
    assert updates['name'] == 'Trúc Mai'
    assert all(x in updates['interests'] for x in ('Rust', 'robotics', 'toán'))


def test_prompt_counts_current_message_once(tmp_path):
    agent = AdvancedAgent(make_config(tmp_path), True)
    message = 'Xin chào'
    result = agent.reply('mai', 'new', message)
    assert result['prompt_tokens'] == estimate_tokens(message)
    assert agent.token_usage('new') == estimate_tokens(message) + estimate_tokens(result['response'])


def test_profile_id_case_collision_and_path_safety(tmp_path):
    store = UserProfileStore(tmp_path)
    store.write_text('A', 'first')
    store.write_text('a', 'second')
    assert store.read_text('A') == 'first' and store.read_text('a') == 'second'
    with pytest.raises(ValueError):
        store.write_text('../outside', 'unsafe')
