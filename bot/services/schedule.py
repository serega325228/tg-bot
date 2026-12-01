from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from bot.providers.etu_api import EtuScheduleApi


MOSCOW = ZoneInfo("Europe/Moscow")
WEEKDAYS = (
    "Понедельник",
    "Вторник",
    "Среда",
    "Четверг",
    "Пятница",
    "Суббота",
    "Воскресенье",
)
WEEK_LABELS = {
    "1": "нечётная неделя",
    "2": "чётная неделя",
    "3": "каждую неделю",
}


@dataclass(frozen=True, slots=True)
class GroupSelection:
    group_id: int
    group_number: str




class ScheduleUnavailable(Exception):
    pass


class AcademicWeekUnavailable(Exception):
    pass


class ScheduleService:
    def __init__(self, api: EtuScheduleApi) -> None:
        self._api = api

    async def find_group(self, group_number: str) -> GroupSelection | None:
        group_number = group_number.strip()
        if not group_number or len(group_number) > 32:
            return None

        faculties = await self._api.get_groups()
        for faculty in faculties:
            for department in faculty.get("departments", []):
                for group in department.get("groups", []):
                    if str(group.get("number", "")).strip() == group_number:
                        return GroupSelection(
                            group_id=int(group["id"]),
                            group_number=group_number,
                        )
        return None

    async def schedule_for_group(
        self,
        selection: GroupSelection,
        days_ahead: int = 0,
    ) -> str:
        target_date = datetime.now(MOSCOW).date() + timedelta(days=days_ahead)
        semester = await self._api.get_semester()
        week_parity = self._academic_week_parity(target_date, semester)
        schedule = await self._api.get_schedule(selection.group_id)
        group_schedule = schedule.get(selection.group_number)
        if not isinstance(group_schedule, dict):
            raise ScheduleUnavailable

        days = group_schedule.get("days")
        if not isinstance(days, dict):
            raise ScheduleUnavailable
        day = days.get(str(target_date.weekday()))
        if not isinstance(day, dict):
            raise ScheduleUnavailable

        return self._format_day(
            selection.group_number,
            target_date,
            day,
            week_parity,
        )

    async def exam_schedule_for_group(self, selection: GroupSelection) -> str:
        exam_schedule = await self._api.get_exams(selection.group_id)
        exams = exam_schedule.get(selection.group_number, [])
        if not isinstance(exams, list):
            raise ScheduleUnavailable
        return self._format_exams(selection.group_number, exams)

    @staticmethod
    def _academic_week_parity(target_date: date, semester: dict[str, Any]) -> int:
        start_date = semester.get("startDate")
        if not isinstance(start_date, str):
            raise AcademicWeekUnavailable
        try:
            start = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AcademicWeekUnavailable from exc
        if start.tzinfo is None:
            raise AcademicWeekUnavailable

        first_week_monday = start.astimezone(MOSCOW).date()
        first_week_monday -= timedelta(days=first_week_monday.weekday())
        target_week_monday = target_date - timedelta(days=target_date.weekday())
        week_index = (target_week_monday - first_week_monday).days // 7
        if week_index < 0:
            raise AcademicWeekUnavailable
        return week_index % 2 + 1

    @staticmethod
    def _format_day(
        group_number: str,
        target_date: date,
        day: dict[str, Any],
        week_parity: int,
    ) -> str:
        weekday = WEEKDAYS[target_date.weekday()]
        lines = [
            f"📚 Расписание группы {group_number}",
            (
                f"{weekday}, {target_date:%d.%m.%Y} · "
                f"{WEEK_LABELS[str(week_parity)].capitalize()}"
            ),
            "",
        ]
        lessons = sorted(
            (
                lesson
                for lesson in day.get("lessons", [])
                if str(lesson.get("week", "")) in {str(week_parity), "3"}
            ),
            key=lambda item: str(item.get("start_time", "")),
        )
        if not lessons:
            lines.append("Занятий нет.")
            return "\n".join(lines)

        for lesson in lessons:
            start = lesson.get("start_time", "")
            end = lesson.get("end_time", "")
            subject_type = lesson.get("subjectType", "")
            week = WEEK_LABELS.get(str(lesson.get("week", "")), "")
            header = f"{start}–{end} · {subject_type}"
            if week:
                header += f" · {week}"
            lines.extend((header, str(lesson.get("name", "Без названия"))))

            room = lesson.get("room")
            if room:
                lines.append(f"Аудитория: {room}")
            teachers = [
                teacher
                for teacher in (lesson.get("teacher"), lesson.get("second_teacher"))
                if teacher
            ]
            if teachers:
                lines.append(f"Преподаватель: {' / '.join(teachers)}")
            if lesson.get("is_distant"):
                lines.append("Дистанционно")
            if lesson.get("comment"):
                lines.append(f"Комментарий: {lesson['comment']}")
            for change in lesson.get("temp_changes", []):
                change_type = change.get("type")
                value = change.get("room") if change_type == "room" else change.get("teacher")
                if value:
                    period = f"{change.get('start_date', '')}–{change.get('end_date', '')}"
                    lines.append(f"Изменение ({period}): {value}")
            lines.append("")

        return "\n".join(lines).rstrip()

    @staticmethod
    def _format_exams(group_number: str, exams: list[dict[str, Any]]) -> str:
        lines = [f"📝 Экзамены группы {group_number}", ""]
        if not exams:
            lines.append("Экзамены пока не опубликованы.")
            return "\n".join(lines)

        for exam in sorted(exams, key=lambda item: item.get("timestamp", 0)):
            raw_date = exam.get("date", "")
            try:
                exam_date = datetime.strptime(raw_date, "%d-%m-%Y").date()
                date_label = f"{WEEKDAYS[exam_date.weekday()]}, {exam_date:%d.%m.%Y}"
            except (TypeError, ValueError):
                date_label = str(raw_date or "Дата не указана")
            lines.extend(
                (
                    f"{date_label} · {exam.get('start_time', '')}",
                    str(exam.get("name", "Экзамен")),
                )
            )
            teachers = [
                teacher
                for teacher in (exam.get("teacher"), exam.get("secondTeacher"))
                if teacher
            ]
            if teachers:
                lines.append(f"Преподаватель: {' / '.join(teachers)}")
            if exam.get("room"):
                lines.append(f"Аудитория: {exam['room']}")
            lines.append("")

        return "\n".join(lines).rstrip()
