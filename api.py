"""ResolveDesk API foundation. No customer or staff operations exposed yet."""
from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str


app = FastAPI(
    title='ResolveDesk API',
    version='0.1.0',
    description='Local demo API. This first stage provides a liveness check only.',
)


@app.get('/api/health/live', response_model=HealthResponse, tags=['Health'])
def liveness() -> HealthResponse:
    """Confirm the web server responds; does not check SQLite or Ollama."""
    return HealthResponse(status='ok', service='ResolveDesk')
