import os
from redis import Redis
from rq import Queue
from rq.worker import SimpleWorker

if __name__ == '__main__':
    # Set environment variables for Java
    os.environ['OBJC_DISABLE_INITIALIZE_FORK_SAFETY'] = 'YES'
    os.environ['JAVA_TOOL_OPTIONS'] = '-Djava.awt.headless=true'

    # todo: check if this is needed on macos and make things more stable as it will force fork on macos
    # multiprocessing.set_start_method('spawn', force=True)
    
    redis_conn = Redis()
    
    # Specify queue name
    queue = Queue('void_processing_queue', connection=redis_conn, default_timeout=3600)
    
    # Use SimpleWorker to avoid fork issues (can use Worker in linux environments)
    worker = SimpleWorker([queue], connection=redis_conn)
    worker.work(burst=False)