from pydantic import BaseModel, Field


class CVATUser(BaseModel):
    id: int
    username: str
    first_name: str
    last_name: str


class CVATWebhookRequest(BaseModel):
    event: str
    webhook_id: int
    sender: CVATUser


class TaskData(BaseModel):
    id: int
    name: str
    project_id: int


class JobData(BaseModel):
    id: int
    assignee: CVATUser | None
    status: str
    stage: str
    state: str
    start_frame: int | None
    stop_frame: int | None
    frame_count: int | None

class CreateTaskWebhook(CVATWebhookRequest):
    event: str = Field("create:task", const=True)
    task: TaskData


class UpdateJobWebhook(CVATWebhookRequest):
    event: str = Field("update:job", const=True)
    job: JobData
    before_update: dict
