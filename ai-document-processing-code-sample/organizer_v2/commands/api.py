import os

import uvicorn


def main():
    uvicorn.run(
        "organizer_v2.api.app:app",
        host=os.getenv("FASTAPI_HOST", "127.0.0.1"),
        port=int(os.getenv("FASTAPI_PORT", "8000")),
        reload=False,
    )


if __name__ == "__main__":
    main()
