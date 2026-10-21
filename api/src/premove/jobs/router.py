"""Routes that put jobs on the queue."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel
from taskiq import AsyncBroker, AsyncTaskiqTask
from taskiq.kicker import AsyncKicker

from premove.jobs.names import PING

router = APIRouter(prefix="/jobs")


class JobQueued(BaseModel):
    """Body of a 202 answer: the ID of the queued job."""

    task_id: str


def get_broker(request: Request) -> AsyncBroker:
    """Return the broker that the `create_app` lifespan put on `app.state`."""
    broker: AsyncBroker = request.app.state.broker
    return broker


@router.post("/ping", status_code=status.HTTP_202_ACCEPTED)
async def queue_ping(broker: Annotated[AsyncBroker, Depends(get_broker)]) -> JobQueued:
    """Queue a ping job to check that the worker runs jobs."""
    # Send by task name. The API never imports worker code.
    task: AsyncTaskiqTask[str] = await AsyncKicker(task_name=PING, broker=broker, labels={}).kiq()
    return JobQueued(task_id=task.task_id)
