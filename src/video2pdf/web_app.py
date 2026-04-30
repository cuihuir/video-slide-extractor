from .web import DEFAULT_FRONTEND_DIST, RunManager, create_app

app = create_app(RunManager(), frontend_dist=DEFAULT_FRONTEND_DIST)
