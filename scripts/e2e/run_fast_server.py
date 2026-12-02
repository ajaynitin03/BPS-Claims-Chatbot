"""Starts the real app (port 8001) with a clock that runs 3x faster for the Academy watch rule, so a browser test needn't wait 11 minutes."""
import time, datetime as dt, uvicorn
from app.services.academy import service
t0 = time.time(); base = dt.datetime.now(dt.timezone.utc)
service.utcnow = lambda: base + dt.timedelta(seconds=(time.time() - t0) * 3)
from app.main import app
uvicorn.run(app, host="127.0.0.1", port=8001, log_level="warning")
