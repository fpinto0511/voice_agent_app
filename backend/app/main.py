from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    # No external calls and no rate limit (FR-BE-4): the frontend calls this on page load to wake the backend.
    return {"status": "ok"}
