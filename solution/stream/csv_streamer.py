import pandas as pd
import asyncio
import httpx
from typing import Optional

API_URL = "http://localhost:5000/process-transaction"

async def send_row(client: httpx.AsyncClient, row: pd.Series) -> None:
    payload = {
    "memberId": str(row.get("memberID")) if pd.notna(row.get("memberID")) else None,
    "lastTransactionUtcTs": row.get("lastTransactionUtcTs") if pd.notna(row.get("lastTransactionUtcTs")) else None,
    "lastTransactionType": row.get("lastTransactionType") if pd.notna(row.get("lastTransactionType")) else None,
    "lastTransactionPointsBought": float(row.get("lastTransactionPointsBought")) if pd.notna(row.get("lastTransactionPointsBought")) else None,
    "lastTransactionRevenueUsd": float(row.get("lastTransactionRevenueUSD")) if pd.notna(row.get("lastTransactionRevenueUSD")) else None,
    }
    await client.post(API_URL, json=payload)


async def run_stream(path: str, chunk_size: int = 2000, concurrency: int = 100) -> None:
    semaphore = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=None) as client:
        for chunk in pd.read_csv(path, chunksize=chunk_size):
            tasks = []
            for _, row in chunk.iterrows():
                async def sem_task(r=row):
                    async with semaphore:
                        await send_row(client, r)

                tasks.append(asyncio.create_task(sem_task()))

            await asyncio.gather(*tasks)
            print(f"Processed {len(chunk)} rows")

if __name__ == "__main__":
    asyncio.run(run_stream("member_data.csv"))