from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .service import Parcel


def postage(parcel: "Parcel") -> int:
    return 250 + 50 * ((parcel.grams + 99) // 100)
