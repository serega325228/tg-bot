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

        return self._format_day(selection.group_number, target_date, day)

    @staticmethod
    def _format_day(group_number: str, target_date: date, day: dict[str, Any]) -> str:
        weekday = WEEKDAYS[target_date.weekday()]
        lines = [
            f"📚 Расписание группы {group_number}",
            f"{weekday}, {target_date:%d.%m.%Y}",
            "",
        ]
        lessons = day.get("lessons", [])
        if not lessons:
            lines.append("Занятий нет.")
            return "\n".join(lines)

        for lesson in sorted(lessons, key=lambda item: str(item.get("start_time", ""))):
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
