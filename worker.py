import os
import logging
from redis import Redis

from rq import Queue
from rq.worker import SimpleWorker

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    # Set environment variables for Java
    os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"
    os.environ["JAVA_TOOL_OPTIONS"] = "-Djava.awt.headless=true"

    # todo: check if this is needed on macos and make things more stable as it will force fork on macos
    # multiprocessing.set_start_method('spawn', force=True)
    redis_conn = Redis(
        host=os.getenv("REDIS_HOST"),
        port=os.getenv("REDIS_PORT"),
        password=os.getenv("REDIS_PASSWORD"),
    )

    # Specify queue name
    void_queue = Queue(
        "void_processing_queue", connection=redis_conn, default_timeout=3600
    )
    shex_queue = Queue(
        "shex_processing_queue", connection=redis_conn, default_timeout=3600
    )
    sample_queue = Queue(
        "sample_processing_queue", connection=redis_conn, default_timeout=3600
    )
    logging.info("Starting the worker for the queues")

    # Use SimpleWorker to avoid fork issues (can use Worker in linux environments)
    worker = SimpleWorker([void_queue, shex_queue, sample_queue], connection=redis_conn)
    worker.work(burst=False)
