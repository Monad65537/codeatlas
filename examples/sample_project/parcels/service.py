from asyncio import StreamWriter
from dataclasses import dataclass

from parcels.rates import postage


@dataclass(frozen=True)
class Parcel:
    grams: int

    def quote(self) -> int:
        return postage(self)


async def send_quote(parcel: Parcel, writer: StreamWriter) -> None:
    writer.write(f"{parcel.quote()} cents\n".encode())
    await writer.drain()
