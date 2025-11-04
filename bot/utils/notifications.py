from aiogram import Bot


async def send_notification(bot: Bot, user_id: int, message: str) -> None:
    await bot.send_message(user_id, message)
