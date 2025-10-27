import asyncio
from typing import TYPE_CHECKING, cast

from aiogram import Dispatcher, F, Router, types
from aiogram.fsm.context import FSMContext
from aiogram.utils.callback_answer import CallbackAnswer
from aiogram.utils.formatting import Bold, Code, Text, TextLink, Url, as_line, as_list
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.utils.media_group import MediaGroupBuilder
from dishka.integrations.aiogram import FromDishka
from loguru import logger

from bot.handlers.annotate.utils import (
    AnnoReview,
    ApproveAnno,
    CloseAnno,
    CloseAnnoReason,
    ConfirmApproveAnno,
    ExpertAnno,
    ExpertCloseAnno,
    ReAnnoStudy,
    RejectAnno,
    ReportReasons,
    StudyAnnoReview,
    get_assigned_study_text,
)
from bot.states.reject import RejectState
from core.models.study import Study, StudyStatusEnum
from core.unit_of_work import IUnitOfWork
from core.utils.nextcloud import NextcloudUtils

async_lock = asyncio.Lock()


async def annotate_review(
    cq: types.CallbackQuery,
    callback_data: StudyAnnoReview,
    callback_answer: CallbackAnswer,
    uow: FromDishka[IUnitOfWork],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
        assert cq.bot

    study_id = callback_data.study_id
    user_tg_id = cq.from_user.id
    async with async_lock, uow:
        study = await uow.studies.get_by_id(study_id)
        if not study:
            logger.error("Study with id={} is not found", study_id)
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return

        if study.expert_id:
            callback_answer.text, callback_answer.show_alert = "Задача уже назначена другому эксперту", True
            return

        if await uow.studies.get_in_review_for_expert(cq.from_user.id):
            callback_answer.text, callback_answer.show_alert = "У ваc уже есть исследование в работе", True
            return

        user = await uow.users.get_by_id(user_tg_id)
        if not user:
            callback_answer.text, callback_answer.show_alert = "Вы не зарегистрированы в боте!", True
            return

        study.expert_id = user_tg_id
        await uow.commit()
        expert_data = as_line(
            Text("\n\nВзял в работу - "),
            as_line(
                TextLink(user.name, url=f"tg://user?id={user.tg_id}"),
                Text(f" (@{user.tg_username})") if user.tg_username else Text(),
            ),
        )
    text = cq.message.html_text + expert_data.as_html()
    await cq.message.edit_text(text=text)
    callback_answer.text = "Вам назначена задача ✅"

    review_text = get_anno_review_text(study)
    kb = get_anno_review_kb(study)
    await cq.bot.send_message(
        chat_id=user_tg_id,
        **review_text.as_kwargs(),
        reply_markup=kb,
    )
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=study.study_iuid,
        iteration_count=study.iteration_count,
    ):
        logger.info("Expert picked up study for validation")


def get_anno_review_text(study: Study) -> Text:
    text: Text = as_list(
        Bold("Проверка разметки"),
        as_line(Bold("Номер итерации: "), Text(study.iteration_count)),
        Url(study.nc_upload_link),
        sep="\n\n",
    )
    return text


def get_anno_review_kb(study: Study) -> types.InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Approve", callback_data=ApproveAnno(study_id=study.id))
    if study.iteration_count != 3:
        kb.button(text="Reject", callback_data=RejectAnno(study_id=study.id))
    else:
        kb.button(text="Разметить самому", callback_data=ExpertAnno(study_id=study.id))
    kb.button(text="Close", callback_data=CloseAnno(study_id=study.id))
    return cast("types.InlineKeyboardMarkup", kb.adjust(1).as_markup())


async def annotate_review_view_only(
    cq: types.CallbackQuery,
    callback_data: StudyAnnoReview,
    callback_answer: CallbackAnswer,
    uow: FromDishka[IUnitOfWork],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
    async with uow:
        study = await uow.studies.get_by_id(callback_data.study_id)
        if not study:
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return
        text = get_anno_review_text(study)
        kb = get_anno_review_kb(study)
    await cq.message.edit_text(
        **text.as_kwargs(),
        reply_markup=kb,
    )


async def approve_anno(cq: types.CallbackQuery, callback_data: StudyAnnoReview) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
    kb = InlineKeyboardBuilder()
    kb.button(text="Да", callback_data=ConfirmApproveAnno(study_id=callback_data.study_id))
    kb.button(text="Отмена", callback_data=AnnoReview(study_id=callback_data.study_id))
    reply_markup = cast("types.InlineKeyboardMarkup", kb.adjust(1).as_markup())
    await cq.message.edit_text(text="Вы точно желаете подтвердить корректность разметки?", reply_markup=reply_markup)


async def approve_anno_confirmed(
    cq: types.CallbackQuery,
    callback_data: StudyAnnoReview,
    callback_answer: CallbackAnswer,
    uow: FromDishka[IUnitOfWork],
    nc_util: FromDishka[NextcloudUtils],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
        assert cq.bot

    study_iuid = callback_data.study_id
    async with uow:
        study = await uow.studies.update(
            study_iuid,
            {
                "status": StudyStatusEnum.APPROVED,
            },
        )
        if not study:
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return
        if not study.annotator_id:
            callback_answer.text, callback_answer.show_alert = "Ошибка - у разметки нет разметчика", True
            return
        await uow.commit()
        expert = await uow.users.get_by_id(cq.from_user.id)
        if not expert:
            callback_answer.text, callback_answer.show_alert = "Вы не зарегистрированы в боте!", True
            return
        expert_data = as_line(
            TextLink(expert.name, url=f"tg://user?id={expert.tg_id}"),
            Text(f" (@{expert.tg_username})") if expert.tg_username else Text(),
        )
    text = as_list(
        get_anno_review_text(study),
        Text("Одобрено ✅"),
        sep="\n\n",
    )
    await cq.message.edit_text(**text.as_kwargs())
    text = as_line(Text("✅ Эксперт "), expert_data, Text(" одобрил разметку исследования - "), Code(study.study_iuid))
    await cq.bot.send_message(
        chat_id=study.annotator_id,
        **text.as_kwargs(),
    )
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=study.study_iuid,
        iteration_count=study.iteration_count,
    ):
        logger.info("Expert approved the annotation")

    upload_path = study.study_path.replace("1-original-data", "2-check")
    latest_upload = f"{upload_path}/version_{study.iteration_count}"
    dst_path = upload_path.replace("2-check", "3-research")
    await nc_util.copy_directory(src_dir=latest_upload, dst_dir=dst_path)
    with logger.contextualize(study_iuid=study.study_iuid, iteration_count=study.iteration_count):
        logger.info("The latest annotation version was copied to the 3-research directory")


async def close_anno(cq: types.CallbackQuery, callback_data: StudyAnnoReview) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
    kb = InlineKeyboardBuilder()
    kb.button(
        text="Normal",
        callback_data=CloseAnnoReason(study_id=callback_data.study_id, reason=ReportReasons.NORMAL),
    )
    kb.button(
        text="Incorrect",
        callback_data=CloseAnnoReason(study_id=callback_data.study_id, reason=ReportReasons.INCORRECT),
    )
    kb.button(
        text="Other",
        callback_data=CloseAnnoReason(study_id=callback_data.study_id, reason=ReportReasons.OTHER_PATHOLOGY),
    )
    kb.button(text="Отмена", callback_data=AnnoReview(study_id=callback_data.study_id))
    reply_markup = cast("types.InlineKeyboardMarkup", kb.adjust(1).as_markup())
    await cq.message.edit_text(text="Выберите причину закрытия", reply_markup=reply_markup)


async def close_anno_reason_choosen(
    cq: types.CallbackQuery,
    callback_data: CloseAnnoReason,
    callback_answer: CallbackAnswer,
    uow: FromDishka[IUnitOfWork],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
        assert cq.bot

    match callback_data.reason:
        case ReportReasons.NORMAL:
            status = StudyStatusEnum.CLOSED_N
        case ReportReasons.INCORRECT:
            status = StudyStatusEnum.CLOSED_I
        case ReportReasons.OTHER_PATHOLOGY:
            status = StudyStatusEnum.CLOSED_OP

    study_iuid = callback_data.study_id
    async with uow:
        study = await uow.studies.update(
            study_iuid,
            {
                "status": status,
            },
        )
        if not study:
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return
        if not study.annotator_id:
            callback_answer.text, callback_answer.show_alert = "Ошибка - у разметки нет разметчика", True
            return
        await uow.commit()
        expert = await uow.users.get_by_id(cq.from_user.id)
        if not expert:
            callback_answer.text, callback_answer.show_alert = "Вы не зарегистрированы в боте!", True
            return
        expert_data = as_line(
            TextLink(expert.name, url=f"tg://user?id={expert.tg_id}"),
            Text(f" (@{expert.tg_username})") if expert.tg_username else Text(),
        )
    text = as_list(
        get_anno_review_text(study),
        Text(f"Закрыто по причине - {callback_data.reason.name} ✅"),
        sep="\n\n",
    )
    await cq.message.edit_text(**text.as_kwargs())
    text = as_line(
        Text("❗️ Эксперт "),
        expert_data,
        Text(" закрыл разметку исследования: "),
        Code(study.study_iuid),
        Text(f"\nПричина: {callback_data.reason.name}"),
    )
    await cq.bot.send_message(
        chat_id=study.annotator_id,
        **text.as_kwargs(),
    )
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=study.study_iuid,
        iteration_count=study.iteration_count,
        reason=callback_data.reason.name,
    ):
        logger.info("Expert closed the study annotation")


async def reject_annotate(cq: types.CallbackQuery, callback_data: StudyAnnoReview, state: FSMContext) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
    await state.set_state(RejectState.waiting_for_comment)
    await state.update_data(study_id=callback_data.study_id)
    await cq.message.answer(text="Напишите комментарий")


async def reject_comment_writen(msg: types.Message, state: FSMContext) -> None:
    await state.update_data(comment=msg.text, photo_ids=[])
    await state.set_state(RejectState.waiting_for_screenshots)
    text = "Пришлите скриншот"
    kb = InlineKeyboardBuilder()
    kb.button(text="Пропустить", callback_data="send")
    await msg.answer(text=text)


async def reject_new_photo(msg: types.Message, state: FSMContext) -> None:
    if TYPE_CHECKING:
        assert msg.photo
    state_data = await state.get_data()
    photo_ids = state_data["photo_ids"]
    if len(photo_ids) < 10:
        photo_ids.append(msg.photo[-1].file_id)
        await state.update_data(photo_ids=photo_ids)
        text = "Пришлите еще изображение или нажмите на кнопку"
    else:
        text = "Максимум 10 изображений, больше добавить нельзя"

    mg = MediaGroupBuilder(caption=state_data["comment"])
    for photo_id in photo_ids:
        mg.add_photo(media=photo_id)
    await msg.answer_media_group(media=mg.build())

    kb = InlineKeyboardBuilder().button(text="Отправить", callback_data="send")
    await msg.answer(text=text, reply_markup=kb.adjust(1).as_markup())


async def send_reject(
    cq: types.CallbackQuery,
    callback_answer: CallbackAnswer,
    state: FSMContext,
    uow: FromDishka[IUnitOfWork],
) -> None:
    if TYPE_CHECKING:
        assert cq.bot
        assert isinstance(cq.message, types.Message)

    state_data = await state.get_data()
    study_id = state_data["study_id"]
    async with uow:
        study = await uow.studies.update(
            study_id,
            {
                "status": StudyStatusEnum.REWORK,
            },
        )
        if not study:
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return
        if not study.annotator_id:
            callback_answer.text, callback_answer.show_alert = "Ошибка - у разметки нет разметчика", True
            return
        await uow.commit()
        expert = await uow.users.get_by_id(cq.from_user.id)
        if not expert:
            callback_answer.text, callback_answer.show_alert = "Вы не зарегистрированы в боте!", True
            return
        expert_data = as_line(
            TextLink(expert.name, url=f"tg://user?id={expert.tg_id}"),
            Text(f" (@{expert.tg_username})") if expert.tg_username else Text(),
        )

    text = as_line(
        Text("❗️ Эксперт "),
        expert_data,
        Text(" запросил доразметку исследования: "),
        Code(study.study_iuid),
        Text("\n\nКомментарий в сообщении ниже"),
    )
    kb = InlineKeyboardBuilder()
    kb.button(text="Взять в работу", callback_data=ReAnnoStudy(study_id=study_id))
    reply_markup = kb.adjust(1).as_markup()
    await cq.bot.send_message(
        chat_id=study.annotator_id,
        **text.as_kwargs(),
        reply_markup=reply_markup,
    )
    mg = MediaGroupBuilder(caption=state_data["comment"])
    for photo_id in state_data["photo_ids"]:
        mg.add_photo(media=photo_id)
    await cq.bot.send_media_group(
        chat_id=study.annotator_id,
        media=mg.build(),
    )
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=study.study_iuid,
        iteration_count=study.iteration_count,
    ):
        logger.info("Expert requested re-annotation of the study")
    await state.clear()
    await cq.message.edit_text(text="Успешный запрос доразметки - разметчик получил ваш комментарий ✅")


async def expert_annotate(
    cq: types.CallbackQuery,
    callback_data: ExpertAnno,
    uow: FromDishka[IUnitOfWork],
    nc_util: FromDishka[NextcloudUtils],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)

    study_id = callback_data.study_id
    if cq.from_user is None:
        return

    async with uow:
        study = await uow.studies.get_by_id(study_id)
        if not study:
            return
        path_for_upload = study.study_path.replace("1-original-data", "2-check")
        new_iteration_count = study.iteration_count + 1
        upload_folder_name = f"version_{new_iteration_count}"

    await nc_util.create_folder(path=path_for_upload, new_folder=upload_folder_name)
    upload_link = await nc_util.create_public_link(
        path=f"{path_for_upload}/{upload_folder_name}",
        label=f"Upload for tg-id={cq.from_user.id}",
        permissions=7,
    )

    async with uow:
        updated_study = await uow.studies.update(
            study_id,
            {
                "nc_upload_link": upload_link,
                "iteration_count": new_iteration_count,
            },
        )
        await uow.commit()
        if not updated_study:
            return
    text = get_assigned_study_text(updated_study)
    kb = InlineKeyboardBuilder()
    kb.button(text="Закрыть", callback_data=ExpertCloseAnno(study_id=study_id))
    reply_markup = cast("types.InlineKeyboardMarkup", kb.adjust(1).as_markup())
    await cq.message.edit_text(**text.as_kwargs(), reply_markup=reply_markup)
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=updated_study.study_iuid,
        iteration_count=updated_study.iteration_count,
    ):
        logger.info("Expert rejected annotation v3 and self-assigned the task")


async def expert_annotate_finish(
    cq: types.CallbackQuery,
    callback_data: ExpertCloseAnno,
    callback_answer: CallbackAnswer,
    uow: FromDishka[IUnitOfWork],
    nc_util: FromDishka[NextcloudUtils],
) -> None:
    if TYPE_CHECKING:
        assert isinstance(cq.message, types.Message)
        assert cq.bot

    study_id = callback_data.study_id
    async with uow:
        study = await uow.studies.get_by_id(study_id)
        if not study:
            return
        if not study.annotator_id:
            callback_answer.text, callback_answer.show_alert = "Ошибка - у разметки нет разметчика", True
            return
        study_iteration = study.iteration_count
        upload_path = study.study_path.replace("1-original-data", "2-check")
        annotate_path = f"{upload_path}/version_{study_iteration}"

    empty = await nc_util.is_directory_empty(path=annotate_path)
    if empty:
        callback_answer.text, callback_answer.show_alert = "Вы ничего не выгрузили", True
        return

    async with uow:
        study = await uow.studies.update(
            study_id,
            {
                "status": StudyStatusEnum.CLOSED_F,
            },
        )
        if not study:
            callback_answer.text, callback_answer.show_alert = "Ошибка - нет такого исследования", True
            return
        await uow.commit()

    text = as_list(
        get_assigned_study_text(study),
        Text("Закрыто ✅"),
        sep="\n\n",
    )
    await cq.message.edit_text(**text.as_kwargs())
    with logger.contextualize(
        user_id=cq.from_user.id,
        study_iuid=study.study_iuid,
        iteration_count=study.iteration_count,
    ):
        logger.info("Expert finished the annotation personally")

    upload_path = study.study_path.replace("1-original-data", "2-check")
    latest_upload = f"{upload_path}/version_{study_iteration}"
    dst_path = upload_path.replace("2-check", "3-research")
    await nc_util.copy_directory(src_dir=latest_upload, dst_dir=dst_path)
    with logger.contextualize(study_iuid=study.study_iuid, iteration_count=study.iteration_count):
        logger.info("The latest annotation version was copied to the 3-research directory")


def register_handlers(dp: Dispatcher) -> None:
    router = Router(name=__name__)
    router.callback_query.register(annotate_review, StudyAnnoReview.filter())
    router.callback_query.register(approve_anno, ApproveAnno.filter())
    router.callback_query.register(annotate_review_view_only, AnnoReview.filter())
    router.callback_query.register(approve_anno_confirmed, ConfirmApproveAnno.filter())

    router.callback_query.register(close_anno, CloseAnno.filter())
    router.callback_query.register(close_anno_reason_choosen, CloseAnnoReason.filter())

    router.callback_query.register(reject_annotate, RejectAnno.filter())
    router.message.register(reject_comment_writen, F.text, RejectState.waiting_for_comment)
    router.message.register(reject_new_photo, F.photo, RejectState.waiting_for_screenshots)
    router.callback_query.register(send_reject, F.data == "send", RejectState.waiting_for_screenshots)

    router.callback_query.register(expert_annotate, ExpertAnno.filter())
    router.callback_query.register(expert_annotate_finish, ExpertCloseAnno.filter())

    dp.include_router(router)
