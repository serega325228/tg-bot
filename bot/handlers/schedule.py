import logging
import random

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from dishka import FromDishka

from bot.menu import (
    EXAMS_BUTTON,
    SET_GROUP_BUTTON,
    TODAY_BUTTON,
    TOMORROW_BUTTON,
    main_menu,
)
from bot.providers.etu_api import EtuApiError
from bot.services.schedule import (
    AcademicWeekUnavailable,
    GroupSelection,
    ScheduleService,
    ScheduleUnavailable,
)

SPECIAL_GROUP_NUMBERS = frozenset({"1488", "69", "67"})
GROUP_NUMBER_STICKERS = (
    "CAACAgIAAxkBAAIDQGsO09ny8m3HX8nqnDVipyPBDTYgAAJypgAC_2FQSM9Pjl9n7BRkPQQ",
    "CAACAgIAAxkBAAIDSWsO0_XjTOHgeNxM_em1Xu0DAyChAAJkmAACYUtRSMntYYhGfTOdPQQ",
    "CAACAgIAAxkBAAIDMGsO0ojGw2lb5U_RrOlzYmV9izYSAAJRpwACDAABUUi4tYFUr-Q3dT0E",
)


logger = logging.getLogger(__name__)
router = Router(name="schedule")


class GroupSetup(StatesGroup):
    waiting_for_group = State()


@router.message(CommandStart())
async def start(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await message.answer(
        "Привет! Я показываю расписание ЛЭТИ. Сначала укажите номер учебной группы.",
        reply_markup=main_menu(),
    )


@router.message(Command("menu"))
async def show_menu(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await message.answer("Меню расписания:", reply_markup=main_menu())


@router.message(Command("cancel"))
async def cancel_group_setup(message: Message, state: FSMContext) -> None:
    await state.set_state(None)
    await message.answer("Ввод группы отменён.", reply_markup=main_menu())


@router.message(F.text == SET_GROUP_BUTTON)
async def begin_group_setup(message: Message, state: FSMContext) -> None:
    await state.set_state(GroupSetup.waiting_for_group)
    await message.answer(
        "Отправьте номер группы, например: 6304. Для отмены используйте /cancel."
    )


@router.message(F.text == TODAY_BUTTON)
@router.message(Command("today"))
async def show_today(
    message: Message,
    state: FSMContext,
    schedule_service: FromDishka[ScheduleService],
) -> None:
    await _send_schedule(message, state, schedule_service, days_ahead=0)


@router.message(F.text == TOMORROW_BUTTON)
@router.message(Command("tomorrow"))
async def show_tomorrow(
    message: Message,
    state: FSMContext,
    schedule_service: FromDishka[ScheduleService],
) -> None:
    await _send_schedule(message, state, schedule_service, days_ahead=1)


@router.message(F.text == EXAMS_BUTTON)
@router.message(Command("exams"))
async def show_exams(
    message: Message,
    state: FSMContext,
    schedule_service: FromDishka[ScheduleService],
) -> None:
    await _send_exams(message, state, schedule_service)


@router.message(GroupSetup.waiting_for_group, F.text)
async def save_group(
    message: Message,
    state: FSMContext,
    schedule_service: FromDishka[ScheduleService],
) -> None:
    if message.text is None:
        return

    if message.text.strip() in SPECIAL_GROUP_NUMBERS:
        await message.answer_sticker(random.choice(GROUP_NUMBER_STICKERS))

    try:
        selection = await schedule_service.find_group(message.text)
    except EtuApiError:
        logger.exception("Failed to look up LETI groups")
        await message.answer("Не удалось связаться с сервисом ЛЭТИ. Попробуйте позже.")
        return

    if selection is None:
        await message.answer(
            "Группа не найдена. Проверьте номер и отправьте его ещё раз."
        )
        return

    await state.update_data(
        group_id=selection.group_id,
        group_number=selection.group_number,
    )
    await state.set_state(None)
    await message.answer(
        f"Группа {selection.group_number} выбрана.",
        reply_markup=main_menu(),
    )


async def _selected_group(state: FSMContext) -> GroupSelection | None:
    data = await state.get_data()
    group_id = data.get("group_id")
    group_number = data.get("group_number")
    if not isinstance(group_id, int) or not isinstance(group_number, str):
        return None
    return GroupSelection(group_id=group_id, group_number=group_number)


async def _send_schedule(
    message: Message,
    state: FSMContext,
    schedule_service: ScheduleService,
    *,
    days_ahead: int,
) -> None:
    selection = await _selected_group(state)
    if selection is None:
        await message.answer(
            "Сначала выберите группу кнопкой «Изменить группу».",
            reply_markup=main_menu(),
        )
        return

    try:
        text = await schedule_service.schedule_for_group(
            selection,
            days_ahead=days_ahead,
        )
    except AcademicWeekUnavailable:
        await message.answer(
            "Не удалось определить текущую учебную неделю по данным ЛЭТИ."
        )
        return
    except ScheduleUnavailable:
        await message.answer("Расписание для этой группы пока недоступно.")
        return
    except EtuApiError:
        logger.exception("Failed to fetch LETI schedule")
        await message.answer("Не удалось получить расписание. Попробуйте позже.")
        return

    for part in _split_message(text):
        await message.answer(part, reply_markup=main_menu())


async def _send_exams(
    message: Message,
    state: FSMContext,
    schedule_service: ScheduleService,
) -> None:
    selection = await _selected_group(state)
    if selection is None:
        await message.answer(
            "Сначала выберите группу кнопкой «Изменить группу».",
            reply_markup=main_menu(),
        )
        return

    try:
        text = await schedule_service.exam_schedule_for_group(selection)
    except ScheduleUnavailable:
        await message.answer("Расписание экзаменов для этой группы пока недоступно.")
        return
    except EtuApiError:
        logger.exception("Failed to fetch LETI exam schedule")
        await message.answer(
            "Не удалось получить расписание экзаменов. Попробуйте позже."
        )
        return

    for part in _split_message(text):
        await message.answer(part, reply_markup=main_menu())


def _split_message(text: str, limit: int = 4000):
    while len(text) > limit:
        split_at = text.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        yield text[:split_at]
        text = text[split_at:].lstrip("\n")
    if text:
        yield text
