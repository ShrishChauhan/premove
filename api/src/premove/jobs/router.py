from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel
from taskiq import AsyncBroker, AsyncTaskiqTask
from taskiq.kicker import AsyncKicker

from premove.jobs.names import PING

router = APIRouter(prefix="/jobs")


class JobQueued(BaseModel):
    task_id: str


def get_broker(request: Request) -> AsyncBroker:
    # create_app's lifespan puts the broker on app.state.
    broker: AsyncBroker = request.app.state.broker
    return broker


@router.post("/ping", status_code=status.HTTP_202_ACCEPTED)
async def queue_ping(broker: Annotated[AsyncBroker, Depends(get_broker)]) -> JobQueued:
    # Send by task name. The API never imports worker code.
    task: AsyncTaskiqTask[str] = await AsyncKicker(task_name=PING, broker=broker, labels={}).kiq()
    return JobQueued(task_id=task.task_id)
