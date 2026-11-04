"""Interactive local launcher; prompts for the runtime role password without echo."""

import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from krishinetra_api.core.config import DatabaseSettings, runtime_database_url
from krishinetra_api.db.session import make_database_probe
from krishinetra_api.main import create_app
from krishinetra_api.security.prompts import secure_getpass


def run() -> None:
    settings = DatabaseSettings()
    password = secure_getpass("Password for krishinetra_app: ")
    database_url = runtime_database_url(settings, password)
    del password
    engine = create_engine(
        database_url,
        connect_args={"connect_timeout": settings.connect_timeout},
        hide_parameters=True,
        pool_pre_ping=True,
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    application = create_app(
        make_database_probe(session_factory),
        shutdown_callback=engine.dispose,
    )
    uvicorn.run(application, host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    run()
