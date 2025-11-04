from typing import Annotated, Union

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, Header, HTTPException, status
from loguru import logger

from core.config import Settings
from core.unit_of_work import IUnitOfWork
from core.utils.nextcloud import NextcloudUtils
from web_api.schemas import IncomingPayload
from web_api.schemas.cvat import CreateTaskWebhook, UpdateJobWebhook
from web_api.services.cvat_webhook_service import CVATWebhookService
from web_api.services.exceptions import WebhookServiceError
from web_api.services.webhook_service import WebhookService
from web_api.utils.path_filter import PathFilter

router = APIRouter(tags=["webhooks"], route_class=DishkaRoute)


async def verify_token(
    x_webhook_token: Annotated[str, Header(alias="X-Webhook-Token")],
    settings: FromDishka[Settings],
) -> None:
    if x_webhook_token != settings.NEXTCLOUD_WEBHOOK_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный токен вебхука",
        )


@router.post(
    "/webhook/nextcloud",
    dependencies=[Depends(verify_token)],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def receive_nextcloud_webhook(
    webhook_payload: IncomingPayload,
    path_filter: Annotated[PathFilter, Depends(PathFilter)],
    uow: FromDishka[IUnitOfWork],
    nc_util: FromDishka[NextcloudUtils],
    settings: FromDishka[Settings],
) -> None:
    if not path_filter.should_process_event(webhook_payload, settings.NEXTCLOUD_DIRECTORIES):
        return
    webhook_service = WebhookService(uow, nc_util, settings)
    logger.debug("Process webhook: {}", webhook_payload)
    try:
        await webhook_service.process_nextcloud_webhook(webhook_payload)
    except WebhookServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {e}",
        ) from e


@router.post("/webhook/cvat", status_code=status.HTTP_204_NO_CONTENT)
async def receive_cvat_webhook(
    webhook_payload: Union[CreateTaskWebhook, UpdateJobWebhook],
    uow: FromDishka[IUnitOfWork],
    settings: FromDishka[Settings],
) -> None:
    webhook_service = CVATWebhookService(uow, settings)
    logger.debug("Process CVAT webhook: {}", webhook_payload)
    try:
        if webhook_payload.event == "create:task":
            await webhook_service.process_create_task_webhook(webhook_payload)
        elif webhook_payload.event == "update:job":
            await webhook_service.process_update_job_webhook(webhook_payload)
    except WebhookServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {e}",
        ) from e


@router.get("/webhook/test")
async def webhook_status(
    path_filter: Annotated[PathFilter, Depends(PathFilter)],
    uow: FromDishka[IUnitOfWork],
    nc_util: FromDishka[NextcloudUtils],
    settings: FromDishka[Settings],
) -> None:
    webhook_service = WebhookService(uow, nc_util, settings)
    webhook_payload = IncomingPayload(
        **{
            "event": {
                "class": "NodeCreatedEvent",
                "node": {
                    "path": "/maksim.zhdanov/files/Exchange/tmp_diag_dev/Ishemic/"
                    "2025-09-23-ct-head-ishemic.3DSlicer.CheckReannotated_batch_2",
                    "id": 1,
                },
            },
            "user": {
                "uid": "1",
                "displayName": "maksim.zhdanov",
            },
            "time": 1727337600,
        },
    )
    logger.debug("Process webhook: {}", webhook_payload)
    if not path_filter.should_process_event(webhook_payload, settings.NEXTCLOUD_DIRECTORIES):
        return
    try:
        await webhook_service.process_nextcloud_webhook(webhook_payload)
    except WebhookServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
