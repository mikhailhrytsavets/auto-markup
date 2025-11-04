from aiogram import Dispatcher, F, Router, types
from dishka.integrations.aiogram import FromDishka

from core.config import Settings
from core.unit_of_work import IUnitOfWork
from core.utils.cvat_client import CvatClient


async def get_job(
    msg: types.Message,
    uow: FromDishka[IUnitOfWork],
    settings: FromDishka[Settings],
) -> None:
    cvat_client = CvatClient(
        base_url=settings.CVAT_API_URL,
        token=settings.CVAT_API_TOKEN.get_secret_value(),
    )
    async with uow.atomic():
        user = await uow.users.find_one(tg_id=msg.from_user.id)
        if user and user.cvat_login:
            # This is a simplified logic. In a real-world scenario, you would need to
            # paginate through jobs and handle cases where no jobs are available.
            jobs = await cvat_client.get_jobs(state="new", stage="annotation")
            if jobs:
                job = jobs[0]
                await cvat_client.update_job(job["id"], {"assignee_id": user.cvat_id})
                await msg.answer(f"Вам назначен job #{job['id']}")
            else:
                await msg.answer("Свободных jobs нет.")
        else:
            await msg.answer("Вы не зарегистрированы или не указали свой CVAT-логин.")


def register_handlers(dp: Dispatcher) -> None:
    router = Router(name=__name__)
    router.message.register(get_job, F.text == "/job")
    dp.include_router(router)
