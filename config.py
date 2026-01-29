import os
from rq import Queue
from redis import Redis
from pydantic_settings import BaseSettings, SettingsConfigDict

from dotenv import load_dotenv

load_dotenv()


class ApplicationSettings(BaseSettings):
    redis_conn: Redis = Redis(
        host=os.getenv("REDIS_HOST"),
        port=os.getenv("REDIS_PORT"),
        password=os.getenv("REDIS_PASSWORD"),
    )
    void_processing_queue: Queue = Queue("void_processing_queue", connection=redis_conn)
    shex_processing_queue: Queue = Queue("shex_processing_queue", connection=redis_conn)
    sample_processing_queue: Queue = Queue(
        "sample_processing_queue", connection=redis_conn
    )
