"""Worker and scheduler entry points.

- `taskiq worker premove_workers.worker:broker` runs jobs.
- `taskiq scheduler premove_workers.worker:scheduler` sends cron jobs. Run only one scheduler.
"""

from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_redis import RedisStreamBroker

from premove.settings import get_settings
from premove_workers.tasks import register

# A stream broker acknowledges each job and redelivers it if the worker dies mid-task.
broker = RedisStreamBroker(str(get_settings().valkey_url))
register(broker)

# Reads the cron labels set in `register`.
scheduler = TaskiqScheduler(broker, sources=[LabelScheduleSource(broker)])
