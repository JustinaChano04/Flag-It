"""The Flag-It API. Each stage owns an APIRouter; this module only mounts them.

    uvicorn flag_it.api:app

To add a stage's routes, import its router and add one include_router line below.
"""

from fastapi import FastAPI

from flag_it.devtrace.events import enabled as dev_tools_enabled
from flag_it.intake.routes import router as intake_router
from flag_it.review.routes import router as review_router
from flag_it.understand.receipts.upload import router as receipts_router
from flag_it.workers.queue import warn_if_no_queue


def create_app() -> FastAPI:
    warn_if_no_queue()
    app = FastAPI(title="Flag-It")
    app.include_router(intake_router)
    app.include_router(receipts_router)
    app.include_router(review_router)
    if dev_tools_enabled():  # the developer trace (src/flag_it/devtrace/); never mounted otherwise
        from flag_it.devtrace.api import install

        install(app)
    return app


app = create_app()
