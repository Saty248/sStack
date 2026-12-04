"""Root-owned queue daemon with separate worker and notification loops."""
import argparse
import os
from pathlib import Path
import threading
import time

from .config import SERVER_PATH, load
from .notify import deliver
from .service import serve
from .worker import Worker


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',type=Path,default=SERVER_PATH)
    args=parser.parse_args()
    if os.geteuid()!=0:
        parser.error('the installed control daemon requires root')
    config=load(args.config)
    worker=Worker(config)
    def build_loop():
        try:
            worker.run()
        except BaseException:
            os._exit(1)
    def notifications():
        while True:
            try:
                deliver(worker.store)
            except Exception as exc:
                print('remote Maven maintenance failed: '+type(exc).__name__,flush=True)
            time.sleep(5)
    def expire_waiting():
        while True:
            try:
                worker.store.expire()
            except Exception as exc:
                print('remote Maven expiry failed: '+type(exc).__name__,flush=True)
            time.sleep(1)
    threading.Thread(target=build_loop,daemon=True).start()
    threading.Thread(target=notifications,daemon=True).start()
    threading.Thread(target=expire_waiting,daemon=True).start()
    serve(config)


if __name__=='__main__':
    main()
