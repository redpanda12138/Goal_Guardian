"""Keep follow-ups grounded in the current exchange, including on model outages."""
import re


STYLE = (
    "Respond in the client's language. Answer their question or acknowledge a correction first. "
    "Use one concrete detail they actually gave. Read earlier answers before choosing a follow-up. "
    "Treat the proposed question as optional: skip anything already answered, even indirectly. "
    "Ask at most one new question that helps with their specific obstacle or plan. "
    "If they decline, do not press. Avoid stock praise, forced positivity and repeated openings. "
    "Never invent progress or imply that a change was saved."
)


def question(text):
    if not re.search(r'[?？]', text):
        return ''
    return re.sub(r'[^\w]', '', re.split(r'[.!。！\n]', re.split('[?？]', text)[0])[-1].casefold())


def follow_up(reply, history, fallback):
    previous = [str(m.get('content') or '') for m in history if m.get('role') == 'assistant'][-5:]
    asked = {question(text) for text in previous} - {''}
    if reply != fallback and reply not in previous and question(reply) not in asked:
        return reply
    latest = next((str(m.get('content') or '') for m in reversed(history) if m.get('role') == 'user'), '')
    zh = bool(re.search(r'[\u4e00-\u9fff]', latest))
    if re.search(r"不想聊|跳过|不想说|\b(skip|rather not|don't want to talk)\b", latest, re.I):
        return "好，这部分我们先放下。" if zh else "We can leave that part there."
    options = []
    if re.search(r'下次|明天|下周|\b(tomorrow|next week|I plan to)\b', latest, re.I):
        options.append("这个安排里，哪一点最能帮你坚持下去？" if zh else
                       "What makes that plan workable for you?")
    if re.search(r'加班|没时间|太忙|\b(overtime|busy|no time|late shift)\b', latest, re.I):
        options.append("忙起来的时候，哪一步最容易保留下来？" if zh else
                       "On a busy day, which part would be easiest to keep?")
    if re.search(r'累|疲惫|\b(tired|exhausted|fatigue)\b', latest, re.I):
        options.append("你一天里什么时候精力会好一点？" if zh else
                       "When in the day do you tend to have more energy?")
    if re.search(r'下雨|天气|\b(rain|raining|weather)\b', latest, re.I):
        options.append("天气不合适时，有什么室内替代方案适合你？" if zh else
                       "What indoor alternative would fit when the weather gets in the way?")
    options.extend(["下次你想保留哪一点？", "有什么地方想换个做法？"] if zh else
                   [fallback, "What would you keep next time?", "What would you do differently?"])
    return next((line for line in options if line not in previous and question(line) not in asked),
                "我们可以先停在这里。" if zh else "We can leave it there for now.")
