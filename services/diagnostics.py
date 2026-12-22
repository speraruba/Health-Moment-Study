"""Project-local diagnostics without form data, URLs or database messages."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import monotonic
from traceback import extract_tb

from flask import Flask, g, request


log = logging.getLogger('health_moment_study.diagnostics')


def record_exception(exc):
    # A connector's message can include participant data or SQL parameters.
    frames = extract_tb(exc.__traceback__)
    locations = ' > '.join(
        f'{Path(frame.filename).name}:{frame.lineno}' for frame in frames[-8:]
    )
    log.error('endpoint=%s exception=%s errno=%s trace=%s', request.endpoint,
              type(exc).__name__, getattr(exc, 'errno', None), locations)


class StudyApp(Flask):
    def log_exception(self, exc_info):
        # Avoid Flask's default logging of raw exception messages.
        record_exception(exc_info[1])


def configure_diagnostics(app, started):
    if not log.handlers:
        try:
            folder = Path(app.instance_path)
            folder.mkdir(mode=0o700, exist_ok=True)
            handler = RotatingFileHandler(folder / 'health-moment-study.log',
                                          maxBytes=1024 * 1024, backupCount=3,
                                          encoding='utf-8')
        except OSError:
            # An unwritable instance directory must not prevent a worker starting.
            handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            '%(asctime)s pid=%(process)d %(levelname)s %(message)s'))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
    log.info('worker_ready factory_ms=%d', (monotonic() - started) * 1000)

    @app.before_request
    def start_timer():
        g.started_at = monotonic()

    @app.after_request
    def observe_response(response):
        elapsed = (monotonic() - g.started_at) * 1000
        if response.status_code >= 400 or elapsed >= 2000:
            log.warning('endpoint=%s status=%d elapsed_ms=%d',
                        request.endpoint, response.status_code, elapsed)
        if request.blueprint in ('auth', 'dashboard'):
            response.cache_control.no_store = True
        return response
