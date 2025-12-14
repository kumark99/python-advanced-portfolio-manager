from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.routers import api, web
from app.database import engine, Base
import logging
import sys

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('app.log')
    ]
)
logger = logging.getLogger(__name__)

# Create Database Tables
logger.info("Initializing database tables...")
Base.metadata.create_all(bind=engine)
logger.info("Database tables created successfully")

app = FastAPI(title="ePortfolio Manager")
logger.info("FastAPI application initialized")

# Mount Static Files
app.mount("/static", StaticFiles(directory="app/static"), name="static")
logger.info("Static files mounted at /static")

# Include Routers
app.include_router(web.router)
app.include_router(api.router, prefix="/api", tags=["api"])
logger.info("Routers registered: web (/) and api (/api)")

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting uvicorn server on 0.0.0.0:8000")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
