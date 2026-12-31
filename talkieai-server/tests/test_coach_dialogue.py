from mas.common.coach_dialogue import follow_up


def test_repeated_question_with_new_preface_uses_latest_barrier():
    history = [{"role": "assistant", "content": "How did it go?"},
               {"role": "user", "content": "I was working overtime."}]
    reply = follow_up("Thanks for sharing. How did it go?", history, "How did it go?")
    assert "busy day" in reply
    history.extend([{"role": "assistant", "content": reply},
                    {"role": "user", "content": "Tomorrow I plan to walk before work."}])
    assert "plan workable" in follow_up(reply, history, "How did it go?")


def test_chinese_fallback_and_decline():
    history = [{"role": "user", "content": "这周一直加班，没时间"}]
    assert "忙" in follow_up("fallback", history, "fallback")
    history.append({"role": "user", "content": "不想聊这个"})
    assert "？" not in follow_up("fallback", history, "fallback")


def test_keep_specific_model_reply():
    reply = "Would a walk before your late shift work?"
    assert follow_up(reply, [{"role": "user", "content": "I'm busy."}], "fallback") == reply
