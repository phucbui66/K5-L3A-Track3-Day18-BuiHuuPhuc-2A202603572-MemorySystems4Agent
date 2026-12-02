from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import hashlib
import re
from vi_text import normalize_text, split_sentences

PROFILE_FIELDS = {
    'name': 'Tên', 'location': 'Nơi ở hiện tại',
    'profession': 'Nghề nghiệp hiện tại', 'response_style': 'Style trả lời mong muốn',
    'interests': 'Mối quan tâm kỹ thuật', 'favorite_drink': 'Đồ uống yêu thích',
    'favorite_food': 'Món ăn yêu thích', 'pet': 'Thú cưng',
}


def estimate_tokens(text: str) -> int:
    return (len(text.strip()) + 3) // 4


@dataclass
class UserProfileStore:
    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        if not user_id or any(c in user_id for c in '/\\:') or user_id in {'.', '..'}:
            raise ValueError('Unsafe user ID')
        # Hash preserves distinct IDs, including case, on Windows filesystems.
        path = self.root_dir / hashlib.sha256(user_id.encode('utf-8')).hexdigest() / 'User.md'
        if not path.resolve().is_relative_to(self.root_dir.resolve()):
            raise ValueError('Profile escapes root')
        return path

    def read_text(self, user_id: str) -> str:
        path = self.path_for(user_id)
        return path.read_text(encoding='utf-8') if path.exists() else ''

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8', newline='\n')
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        text = self.read_text(user_id)
        if not search_text or search_text not in text:
            return False
        self.write_text(user_id, text.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        path = self.path_for(user_id)
        return path.stat().st_size if path.exists() else 0

    def facts(self, user_id: str) -> dict[str, str]:
        return parse_facts(self.read_text(user_id))

    def update(self, user_id: str, updates: dict[str, str]) -> None:
        if updates:
            facts = self.facts(user_id)
            facts.update(updates)
            self.write_text(user_id, '# User profile\n' + render_facts(facts))


def render_facts(facts: dict[str, str]) -> str:
    return '\n'.join(f'- {key}: {value}' for key, value in facts.items())


def parse_facts(text: str) -> dict[str, str]:
    return dict(re.findall(r'^- (\w+): (.+)$', text, re.M))


def extract_profile_updates(message: str) -> dict[str, str]:
    facts: dict[str, str] = {}
    patterns = {
        'name': r'(?:mình|tôi)\s+tên\s+(?:là\s+)?(.+)',
        'location': r'(?:(?:mình|tôi)\s+(?:(?:hiện tại|hiện|đang|vẫn)\s+)*(?:(?:chuyển sang|chuyển đến)\s+)?(?:sống\s+)?ở|(?:hiện|hiện tại)\s+ở|nơi ở hiện tại là)\s+(.+)',
        'profession': r'(?:(?:mình|tôi)\s+(?:đang\s+)?làm|^đang làm|giờ\s+(?:mình\s+)?chuyển sang|nghề(?: nghiệp)?(?: hiện tại)?(?: của mình)?\s*(?:thì\s+)?(?:vẫn\s+)?là)\s+(.+)',
        'favorite_drink': r'đồ uống yêu thích(?: của mình)?\s+là\s+(.+)',
        'favorite_food': r'món ăn yêu thích(?: của mình)?\s+là\s+(.+)',
        'pet': r'(?:mình|tôi)\s+nuôi\s+(.+)',
    }
    for sentence in split_sentences(normalize_text(message)):
        if '?' in sentence or re.search(r'\b(?:gì|đâu|nhắc lại|hỏi lại|thử nhớ)\b', sentence, re.I):
            continue
        interest = re.search(r'(?:mình|tôi)\s+(?:vẫn\s+)?(?:thích|đang quan tâm(?: nhiều)? đến)\s+(.+)', sentence, re.I)
        if interest and not any(x in interest[1].casefold() for x in ('giải thích', 'trả lời', 'kiểu', 'markdown')):
            facts['interests'] = interest[1].strip(' .')
        for clause in re.split(r'[,;]|\b(?:nhưng|chứ|và)\b', sentence, flags=re.I):
            clause = clause.strip(' .!:')
            low = clause.casefold()
            if any(x in low for x in ('không còn', 'không sống', 'không phải', 'câu đùa', 'đi họp', 'bay ra họp', 'nơi đi họp', 'nếu ', 'đừng ')):
                continue
            for key, pattern in patterns.items():
                match = re.search(pattern, clause, re.I)
                if match:
                    value = re.split(r'\b(?:cho|chứ|dù|trong giai đoạn|mỗi ngày|vài tháng|để)\b', match[1], maxsplit=1, flags=re.I)[0].strip(' .!:')
                    if key == 'profession' and re.match(r'(?:việc|sạch|code|bài|đúng)', value, re.I):
                        continue
                    if value:
                        facts[key] = value
        low = sentence.casefold()
        if any(x in low for x in ('trả lời', 'giải thích', 'style')) and any(x in low for x in ('mình muốn', 'mình thích', 'hãy trả lời', 'style trả lời cũng')):
            parts = []
            if any(x in low for x in ('ngắn', 'gọn', 'bullet')):
                parts.append('ngắn gọn')
            if '3 bullet' in low:
                parts.append('3 bullet')
            elif 'bullet' in low:
                parts.append('bullet')
            if 'ví dụ' in low:
                parts.append('có ví dụ thực tế / thực chiến')
            if 'trade-off' in low:
                parts.append('so sánh trade-off')
            if parts:
                facts['response_style'] = ', '.join(parts)
    return facts

def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    facts: dict[str, str] = {}
    notes = []
    for message in messages:
        if message['role'] == 'summary':
            facts.update(parse_facts(message['content']))
            notes.extend(re.findall(r'^Note: (.+)$', message['content'], re.M))
        elif message['role'] == 'user':
            facts.update(extract_profile_updates(message['content']))
            # Bounded extractive topical notes; never copy a whole long transcript.
            words = list(dict.fromkeys(message['content'].split()))
            notes.append(' '.join(words[:18]))
    return render_facts(facts) + '\n' + '\n'.join('Note: ' + n for n in notes[-max(0, max_items):])


@dataclass
class CompactMemoryManager:
    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def append(self, thread_id: str, role: str, content: str) -> None:
        ctx = self.state.setdefault(thread_id, {'messages': [], 'summary': '', 'compactions': 0})
        ctx['messages'].append({'role': role, 'content': content})
        keep = max(1, self.keep_messages)
        size = estimate_tokens(ctx['summary']) + sum(estimate_tokens(m['content']) for m in ctx['messages'])
        if size > self.threshold_tokens and len(ctx['messages']) > keep:
            old = ctx['messages'][:-keep]
            ctx['summary'] = summarize_messages([{'role': 'summary', 'content': ctx['summary']}] + old)
            ctx['messages'] = ctx['messages'][-keep:]
            ctx['compactions'] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        ctx = self.state.get(thread_id, {'messages': [], 'summary': '', 'compactions': 0})
        return {**ctx, 'messages': [dict(m) for m in ctx['messages']]}

    def compaction_count(self, thread_id: str) -> int:
        return self.context(thread_id)['compactions']


def answer_from_facts(facts: dict[str, str], message: str) -> str:
    low = message.casefold()
    if not any(x in low for x in ('?', 'nhắc', 'tóm tắt', 'là ai')):
        return 'Mình đã ghi nhận thông tin bạn chia sẻ.'
    cues = {
        'name': ('tên', 'là ai'), 'location': ('đâu', 'nơi ở', 'sống', 'còn ở'),
        'profession': ('nghề', 'công việc'), 'response_style': ('style', 'kiểu trả lời', 'trả lời như'),
        'interests': ('quan tâm', 'kỹ thuật'), 'favorite_drink': ('đồ uống',),
        'favorite_food': ('món ăn',), 'pet': ('nuôi', 'thú cưng'),
    }
    keys = [key for key, terms in cues.items() if any(term in low for term in terms)]
    if 'tóm tắt' in low or 'là ai' in low:
        keys = list(PROFILE_FIELDS)
    lines = [f'{PROFILE_FIELDS[key]}: {facts[key]}' for key in keys if key in facts]
    return '; '.join(lines) if lines else 'Mình chưa có thông tin này trong bộ nhớ.'

