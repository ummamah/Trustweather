"""Collector scheduler - the 24/7 process.

Runs in its own container (`collectors`), separate from the API, so the
dashboard can be restarted or rebuilt without interrupting data collection.

PHASE 0: this registers zero jobs. It starts, proves it can reach the database,
logs that it is idle, and stays alive under the restart policy. Phase 1 adds the
real collectors (IMD CAP, SACHET, Open-Meteo forecast + flood, GDACS, GDELT,
USGS, social replay).

Deliberately does NOT run migrations: the api container is the single schema
owner, so two processes can never race on `alembic upgrade`.
"""

import logging
import signal
import sys
import time

from sqlalchemy import text

from app.config import get_settings
from app.db.session import SessionLocal

settings = get_settings()

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
log = logging.getLogger("trustweather.collectors")

_running = True


def _handle_signal(signum, _frame) -> None:
    """Shut down cleanly so an in-flight fetch is not half-written."""
    global _running
    log.info("Received signal %s, shutting down.", signum)
    _running = False


def wait_for_db(max_attempts: int = 30, delay_seconds: int = 2) -> None:
    """Block until the database answers.

    Compose already gates us on the db healthcheck, but on a small always-on
    server a reboot can bring this container up first, and crash-looping is a
    worse failure mode than waiting.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            log.info("Database reachable (attempt %d).", attempt)
            return
        except Exception as exc:
            log.warning(
                "Database not ready (attempt %d/%d): %s", attempt, max_attempts, exc
            )
            time.sleep(delay_seconds)
    log.error("Database unreachable after %d attempts; exiting.", max_attempts)
    sys.exit(1)


def main() -> None:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    log.info("Collector scheduler starting (env=%s).", settings.app_env)
    wait_for_db()

    # --- Phase 1 will register jobs on an APScheduler BackgroundScheduler here.
    # Intervals already live in config (poll_* settings) so that adding a
    # collector is a registration, not a config change.
    registered_jobs: list[str] = []

    log.info(
        "Phase 0: %d collector jobs registered. Idling - this is expected.",
        len(registered_jobs),
    )

    while _running:
        time.sleep(5)

    log.info("Collector scheduler stopped.")


if __name__ == "__main__":
    main()
