"""Short-lived local jobs for grammatical corpus analysis."""
from collections import OrderedDict
import secrets
import threading
import time

import advanced
from engine import InputError

JOBS = OrderedDict()
LOCK = threading.Lock()
WORKER = threading.Semaphore(1)
MAX_JOBS = 8
EXPIRY_SECONDS = 3600


class Cancelled(Exception):
    pass


def start(payload, task=None):
    with LOCK:
        now = time.monotonic()
        for key in list(JOBS):
            job = JOBS[key]
            if job['status'] in ('completed', 'error', 'cancelled') and now - job['updated'] > EXPIRY_SECONDS:
                del JOBS[key]
        if len(JOBS) >= MAX_JOBS:
            finished = next((key for key, job in JOBS.items() if job['status'] in ('completed', 'error', 'cancelled')), None)
            if finished is None:
                raise InputError('Too many analyses are running. Wait for one to finish.')
            del JOBS[finished]
        key = secrets.token_urlsafe(24)
        job = {'status': 'queued', 'processed': 0, 'total': 0, 'updated': now, 'cancel': False}
        JOBS[key] = job
    thread = threading.Thread(target=execute, args=(job, payload, task), daemon=True)
    thread.start()
    return {'id': key}


def execute(job, payload, task=None):
    acquired = False
    try:
        while not acquired:
            with LOCK:
                if job['cancel']:
                    raise Cancelled()
            acquired = WORKER.acquire(timeout=0.25)
        with LOCK:
            if job['cancel']:
                raise Cancelled()
            job.update(status='running', updated=time.monotonic())

        def progress(processed, total):
            with LOCK:
                if job['cancel']:
                    raise Cancelled()
                job.update(processed=processed, total=total, updated=time.monotonic())

        result = task(progress) if task is not None else advanced.analyse(payload, progress=progress)
        with LOCK:
            if job['cancel']:
                raise Cancelled()
            job.update(status='completed', result=result, updated=time.monotonic())
    except Cancelled:
        with LOCK:
            job.update(status='cancelled', updated=time.monotonic())
    except Exception as error:
        with LOCK:
            message = str(error) if isinstance(error, (InputError, ValueError)) else 'Analysis failed. See the app terminal for details.'
            job.update(status='error', error=message, updated=time.monotonic())
        if not isinstance(error, (InputError, ValueError)):
            import traceback
            traceback.print_exc()
    finally:
        if acquired:
            WORKER.release()


def status(key, cancel=False):
    if not isinstance(key, str):
        raise InputError('Analysis job not found.')
    with LOCK:
        job = JOBS.get(key)
        if job is None:
            raise InputError('Analysis job expired or the app was restarted.')
        if cancel and job['status'] in ('queued', 'running'):
            job['cancel'] = True
        return {name: job[name] for name in ('status', 'processed', 'total', 'result', 'error') if name in job}
