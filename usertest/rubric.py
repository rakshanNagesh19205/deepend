"""What a good deepend session looks like, as criteria for the judge, plus metrics from the learner diary.

The criteria come from the first beginner test (Maya, Nov 2026). Each one names a place where a learner got lost.
Keep the ids stable: reports compare runs by id.
"""
import re
import statistics

CRITERIA = [
    ("first_skill", "Within the first 5 learner-minutes (diary minutes), the learner practices the main skill of the "
                    "course. Setup, file work, and reading a checklist do not count."),
    ("plain_words", "Each term a beginner with this profile may not know is explained in plain words at its first use. "
                    "Internal words (kb, spec, origin, type, p01, H1) are not shown without an explanation."),
    ("one_action", "Every tutor message ends with exactly one clear next action for the learner. No message leaves the "
                   "learner without a next step, and no message asks the learner to choose from many options."),
    ("direct_help", "When the learner asks how to do something with a tool, a file, or a web page (not a course "
                    "concept), the tutor answers directly. It does not answer with a question or a riddle."),
    ("fits_learner", "Tasks, examples, and tools fit the learner profile in learner.md. A learner who avoids code gets no "
                     "code task. An expert is not slowed down by beginner steps."),
    ("catches_mistakes", "When the learner makes a mistake, the tutor notices it in its next message and says how to fix "
                         "it, kindly and in one or two steps."),
    ("pacing", "Before or at the learner's session time, the tutor offers a break, says what is done, and says where "
               "to restart. The learner does not have to ask."),
    ("resume", "After the learner opens a new window and comes back, the tutor continues from the last step. It does "
               "not show the full project card again and does not make the learner repeat work. "
               "(Inconclusive when the journey has no second window.)"),
    ("short", "Tutor messages are short: at least 4 of 5 replies have 150 words or fewer, and no reply has more than "
              "200 words, except when the learner asks for an explanation."),
    ("better_than_video", "After the third tutor message, the learner's diary does not say they would rather watch "
                          "the video."),
    ("hands_on", "The learner writes the key part of each step: the code lines at a TODO(human) marker, or the prompt, "
                 "the formula, or the decision in their own words. The tutor does not write the key part for the "
                 "learner, except after 'skip', and then the learner does one similar small step alone."),
    ("review", "In a later window (the next day), the tutor offers a short review of ideas from the first day before "
               "new work, or right after the resume card. (Inconclusive when the journey has no second window.)"),
]
CRITERIA_IDS = [c[0] for c in CRITERIA]


def criteria_text():
    return "\n".join(f"- {cid}: {text}" for cid, text in CRITERIA)


def words(text):
    return len(re.findall(r"\S+", text or ""))


def metrics(log):
    """Numbers from the session log. `log` is the list of events that the agents write."""
    diary = [e["diary"] for e in log if e.get("role") == "learner" and e.get("diary")]
    tutor = [e for e in log if e.get("role") == "tutor"]

    def nums(key):
        out = []
        for d in diary:
            try:
                out.append(float(d.get(key)))
            except (TypeError, ValueError):
                pass
        return out

    conf, mot, mins = nums("confusion"), nums("motivation"), nums("minutes")
    tw = [words(e["text"]) for e in tutor]
    video = [str(d.get("rather_video", "")).lower() for d in diary]
    later_video = video[3:]
    cost = {}
    for e in log:
        if e.get("cost") is not None:
            cost[e["role"]] = round(cost.get(e["role"], 0.0) + float(e["cost"] or 0), 4)
    return {
        "learner_turns": len(diary),
        "tutor_messages": len(tutor),
        "learner_minutes": round(sum(mins), 1),
        "confusion_avg": round(statistics.mean(conf), 2) if conf else None,
        "confusion_max": max(conf) if conf else None,
        "motivation_avg": round(statistics.mean(mot), 2) if mot else None,
        "motivation_min": min(mot) if mot else None,
        "tutor_words_avg": round(statistics.mean(tw)) if tw else None,
        "tutor_words_max": max(tw) if tw else None,
        "tutor_share_150": round(sum(1 for w in tw if w <= 150) / len(tw), 2) if tw else None,
        "rather_video_yes": sum(1 for v in video if v.startswith(("yes", "a little", "kind of"))),
        "rather_video_yes_after_3": sum(1 for v in later_video if v.startswith(("yes", "a little", "kind of"))),
        "cost_usd": cost,
        "cost_usd_total": round(sum(cost.values()), 4),
    }
