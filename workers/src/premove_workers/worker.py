"""Worker entry point for `taskiq worker premove_workers.worker:broker`."""

from taskiq_redis import RedisStreamBroker

from premove.jobs.names import PING
from premove.settings import get_settings
from premove_workers.tasks import ping

# A stream broker acknowledges each job and redelivers it if the worker dies mid-task.
broker = RedisStreamBroker(str(get_settings().valkey_url))
broker.register_task(ping, task_name=PING)
