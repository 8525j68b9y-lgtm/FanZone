import logging, sys

logger = logging.getLogger("fanzone")

def setup_logging():
    if getattr(setup_logging, "_done", False):
        return
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    fmt = logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
    handler.setFormatter(fmt)
    if not logger.handlers:
        logger.addHandler(handler)
    setup_logging._done = True
