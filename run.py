import asyncio
import selectors
import uvicorn

if __name__ == "__main__":
    # Принудительно стартуем SelectorEventLoop, как просит psycopg
    asyncio.run(
        uvicorn.run("main:app", host="127.0.0.1", port=8000),
        loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
    )