"""The course as written in knowledge_base/academy: the video and its chapters, the transcript and the question bank.

Checked against the KC when loaded, so a chapter or question that points at a step the KC does not have is caught at once.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.services.kc import library as kclib


class CourseError(ValueError):
    pass


@dataclass(frozen=True)
class Course:
    data: dict
    questions: dict[str, dict]
    transcript: list[dict]
    folder: Path

    @property
    def id(self) -> str:
        return self.data["course_id"]

    @property
    def pass_mark(self) -> int:
        return int(self.data.get("pass_mark", 80))

    @property
    def video(self) -> dict:
        return self.data["video"]

    @property
    def chapters(self) -> list[dict]:
        return self.video["chapters"]

    def chapter_at(self, seconds: float) -> int:
        index = 0
        for i, c in enumerate(self.chapters):
            if seconds + 0.5 >= c["start"]:
                index = i
        return index

    def public(self) -> dict:
        kc = kclib.get(self.data["kc_id"])
        steps = {n: kc.step_text(n) for n in kc.numbers()} if kc else {}
        chapters = []
        for i, c in enumerate(self.chapters):
            end = self.chapters[i + 1]["start"] if i + 1 < len(self.chapters) else self.video["duration_seconds"]
            chapters.append({**c, "end": end, "kc": [{"step": n, "text": steps.get(n, "")} for n in c["kc_steps"]]})
        return {"course_id": self.id, "title": self.data["title"], "level": self.data.get("level", ""),
                "summary": self.data.get("summary", ""), "kc_id": self.data["kc_id"], "pass_mark": self.pass_mark,
                "duration_seconds": self.video["duration_seconds"],
                "watch_required_percent": self.video["watch_required_percent"],
                "chapters": chapters, "practice": self.data["practice"],
                "final": self.data["final"], "check": self.data["check"],
                "story": {k: self.data["story"][k] for k in ("title", "summary", "duration_seconds")} if self.data.get("story") else None}


def _validate(course: dict, questions: dict[str, dict]) -> None:
    kc = kclib.get(course["kc_id"])
    if kc is None:
        raise CourseError(f"course points at unknown KC {course['kc_id']}")
    known = set(kc.numbers())
    starts = [c["start"] for c in course["video"]["chapters"]]
    if starts != sorted(starts) or starts[0] != 0:
        raise CourseError("chapters must start at 0 and be in order")
    if starts[-1] >= course["video"]["duration_seconds"]:
        raise CourseError("the last chapter starts after the video ends")
    for c in course["video"]["chapters"]:
        bad = [n for n in c["kc_steps"] if n not in known]
        if bad:
            raise CourseError(f"chapter '{c['title']}' refers to KC steps {bad} that do not exist")
    for q in questions.values():
        if len(q["options"]) < 2 or not 0 <= q["answer"] < len(q["options"]):
            raise CourseError(f"question {q['id']}: the keyed answer is not one of the options")
        bad = [n for n in q.get("kc_steps", []) if n not in known]
        if bad:
            raise CourseError(f"question {q['id']} refers to KC steps {bad} that do not exist")
    need = course["final"]["questions_per_attempt"]
    if len(questions) < need:
        raise CourseError(f"the final assessment needs {need} questions and the bank has {len(questions)}")


@lru_cache(maxsize=1)
def _load(folder: str) -> Course:
    base = Path(folder)
    course = yaml.safe_load((base / "course_vpp_nar.yaml").read_text(encoding="utf-8"))
    raw = yaml.safe_load((base / "questions_vpp_nar.yaml").read_text(encoding="utf-8"))["questions"]
    ids = [q["id"] for q in raw]
    if len(ids) != len(set(ids)):
        raise CourseError("two questions share an id")
    questions = {q["id"]: q for q in raw}
    _validate(course, questions)
    transcript = json.loads((base / "transcript_vpp_nar.json").read_text(encoding="utf-8"))
    return Course(course, questions, transcript, base)


def course() -> Course:
    return _load(str(get_settings().knowledge_dir / "academy"))


def reload() -> None:
    _load.cache_clear()
