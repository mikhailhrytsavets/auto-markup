from core.config import Settings
from core.models.billing_record import ActivityTypeEnum, BillingRecord
from core.models.job_record import JobRecord, JobStatusEnum
from core.models.task_record import TaskRecord
from core.unit_of_work import IUnitOfWork
from core.utils.cvat_client import CvatClient
from core.utils.mattermost_client import MattermostClient
from core.utils.tracker_client import TrackerClient
from web_api.schemas.cvat import CreateTaskWebhook, UpdateJobWebhook


class CVATWebhookService:
    def __init__(self, uow: IUnitOfWork, settings: Settings) -> None:
        self._uow = uow
        self._settings = settings
        self._cvat_client = CvatClient(
            base_url=self._settings.CVAT_API_URL,
            token=self._settings.CVAT_API_TOKEN.get_secret_value(),
        )
        self._tracker_client = TrackerClient(
            base_url=self._settings.TRACKER_API_URL,
            token=self._settings.TRACKER_API_TOKEN.get_secret_value(),
            org_id=self._settings.TRACKER_ORG_ID,
        )
        self._mattermost_client = MattermostClient(
            base_url=self._settings.MATTERMOST_API_URL,
            token=self._settings.MATTERMOST_API_TOKEN.get_secret_value(),
        )

    async def process_create_task_webhook(self, webhook_payload: CreateTaskWebhook) -> None:
        async with self._uow.atomic():
            task_record = await self._uow.task_records.find_one(task_id=webhook_payload.task.id)
            if not task_record:
                task_record = TaskRecord(
                    task_id=webhook_payload.task.id,
                    task_name=webhook_payload.task.name,
                    project_id=webhook_payload.task.project_id,
                )
                await self._uow.task_records.create(task_record)
                await self._uow.commit()

    async def process_update_job_webhook(self, webhook_payload: UpdateJobWebhook) -> None:
        async with self._uow.atomic():
            job_record = await self._uow.job_records.find_one(job_id=webhook_payload.job.id)

            if webhook_payload.job.stage == "annotation" and webhook_payload.job.state == "new":
                job_data = await self._cvat_client.get_job(webhook_payload.job.id)
                frame_count = job_data.get("frame_count") or (
                    job_data.get("stop_frame", 0) - job_data.get("start_frame", 0) + 1
                )
                user = await self._uow.users.find_one(cvat_login=webhook_payload.job.assignee.username)
                if user:
                    task_record = await self._uow.task_records.find_one(task_id=job_data["task_id"])
                    if task_record and not job_record:
                        job_record = JobRecord(
                            job_id=webhook_payload.job.id,
                            task_id=task_record.id,
                            annotator_id=user.tg_id,
                            frame_count=frame_count,
                        )
                        await self._uow.job_records.create(job_record)
                        await self._uow.commit()

            elif webhook_payload.job.stage == "annotation" and webhook_payload.job.state == "completed":
                await self._cvat_client.update_job(webhook_payload.job.id, {"stage": "validation", "state": "new"})

            elif webhook_payload.job.stage == "validation" and webhook_payload.job.state == "in_progress":
                if job_record and webhook_payload.job.assignee:
                    user = await self._uow.users.find_one(cvat_login=webhook_payload.job.assignee.username)
                    if user:
                        job_record.validator_id = user.tg_id
                        await self._uow.commit()

            elif webhook_payload.job.stage == "validation" and webhook_payload.job.state == "completed":
                issues = await self._cvat_client.get_issues(webhook_payload.job.id)
                if not issues:
                    await self._cvat_client.update_job(
                        webhook_payload.job.id, {"stage": "acceptance", "state": "completed"}
                    )
                else:
                    await self._cvat_client.update_job(
                        webhook_payload.job.id, {"stage": "annotation", "state": "in_progress"}
                    )

            elif webhook_payload.job.stage == "acceptance" and webhook_payload.job.state == "completed":
                if job_record:
                    issues = await self._cvat_client.get_issues(webhook_payload.job.id)
                    unsolved_issues = [issue for issue in issues if issue["state"] == "unsolved"]

                    if not unsolved_issues:
                        job_record.status = JobStatusEnum.APPROVED
                        await self._uow.billing_records.create(
                            BillingRecord(
                                job_record_id=job_record.id,
                                user_id=job_record.annotator_id,
                                activity_type=ActivityTypeEnum.ANNOTATION,
                                frame_count=job_record.frame_count,
                            )
                        )
                        if job_record.validator_id:
                            await self._uow.billing_records.create(
                                BillingRecord(
                                    job_record_id=job_record.id,
                                    user_id=job_record.validator_id,
                                    activity_type=ActivityTypeEnum.VALIDATION,
                                    frame_count=job_record.frame_count,
                                )
                            )
                    else:
                        job_record.status = JobStatusEnum.CLOSED_BY_VALIDATOR
                        unsolved_frames = {issue["frame"] for issue in unsolved_issues}
                        validator_frames_count = len(unsolved_frames)
                        annotator_frames_count = job_record.frame_count - validator_frames_count

                        if annotator_frames_count > 0:
                            await self._uow.billing_records.create(
                                BillingRecord(
                                    job_record_id=job_record.id,
                                    user_id=job_record.annotator_id,
                                    activity_type=ActivityTypeEnum.ANNOTATION,
                                    frame_count=annotator_frames_count,
                                )
                            )
                        if job_record.validator_id:
                            await self._uow.billing_records.create(
                                BillingRecord(
                                    job_record_id=job_record.id,
                                    user_id=job_record.validator_id,
                                    activity_type=ActivityTypeEnum.VALIDATION,
                                    frame_count=job_record.frame_count,
                                )
                            )
                            if validator_frames_count > 0:
                                await self._uow.billing_records.create(
                                    BillingRecord(
                                        job_record_id=job_record.id,
                                        user_id=job_record.validator_id,
                                        activity_type=ActivityTypeEnum.ANNOTATION,
                                        frame_count=validator_frames_count,
                                    )
                                )
                    await self._uow.commit()

                    # Send reports
                    task_record = await self._uow.task_records.get_by_id(job_record.task_id)
                    if task_record and task_record.tracker_task_id:
                        report = f"Job {job_record.job_id} завершен со статусом {job_record.status.value}."
                        await self._tracker_client.create_comment(task_record.tracker_task_id, report)
                        await self._mattermost_client.post_message(
                            self._settings.MATTERMOST_CHANNEL_ID, report
                        )
