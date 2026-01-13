from rq import Queue
from redis import Redis
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApplicationSettings(BaseSettings):
    redis_conn: Redis = Redis(host="localhost", port=6379)
    void_processing_queue: Queue = Queue("void_processing_queue", connection=redis_conn)
    shex_processing_queue: Queue = Queue("shex_processing_queue", connection=redis_conn)
    sample_processing_queue: Queue = Queue("sample_processing_queue", connection=redis_conn)
