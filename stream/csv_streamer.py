import pandas as pd
import asyncio
import httpx
from typing import Optional
import random

API_URL = "http://localhost:8080/process-transaction"


from collections import Counter
results = Counter()
count = 0
async def send_row(client: httpx.AsyncClient, row: pd.Series) -> None:
    payload = {
    "memberId": str(row.get("memberId")) if pd.notna(row.get("memberId")) else None,
    "lastTransactionUtcTs": row.get("lastTransactionUtcTs") if pd.notna(row.get("lastTransactionUtcTs")) else None,
    "lastTransactionType": row.get("lastTransactionType") if pd.notna(row.get("lastTransactionType")) else None,
    "lastTransactionPointsBought": float(row.get("lastTransactionPointsBought")) if pd.notna(row.get("lastTransactionPointsBought")) else None,
    "lastTransactionRevenueUsd": float(row.get("lastTransactionRevenueUSD")) if pd.notna(row.get("lastTransactionRevenueUSD")) else None,
    }
    # if payload["memberId"] == "2567D20E":
    resp = await client.post(API_URL, json=payload)
    data = resp.json()
    results[data.get("status")] += 1

    print(f"Final Counts: {results}")


async def run_stream(path: str, chunk_size: int = 4241) -> None:
    """Stream rows from CSV to the API in order, one at a time, in quick succession."""

    async with httpx.AsyncClient(timeout=None) as client:
        for chunk in pd.read_csv(path, chunksize=chunk_size):
            tasks = []
            for _, row in chunk.iterrows():
                # Schedule each request as a task
                # print(".", end="")
                task = asyncio.create_task(send_row(client, row))
                tasks.append(task)

                # Tiny random sleep to simulate quick succession
                await asyncio.sleep(random.uniform(0.5, 1.5))

            # Wait for all tasks in the chunk to finish before moving to the next chunk
            await asyncio.gather(*tasks)
            print(f"Processed {len(chunk)} rows")

if __name__ == "__main__":
    asyncio.run(run_stream("member_data.csv"))