import asyncio

from mistralai import workflows

from amazonepub.workflow import AmazonEpubWorkflow


async def main() -> None:
    await workflows.run_worker([AmazonEpubWorkflow])


if __name__ == "__main__":
    asyncio.run(main())
