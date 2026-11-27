"""
Shared Pydantic v2 scalar types ensuring string-decimal serialization on the wire.

Why this is designed this way:
Section 0 Rule 5 mandates `Decimal` in Python and string-decimals on the JSON wire
(never floats) so monetary values like `"43.1250"` or `"7875.00"` never suffer IEEE-754
binary rounding drift across HTTP boundaries.
"""

from decimal import Decimal
from typing import Annotated

from pydantic import PlainSerializer

DecimalStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: format(v, "f"), return_type=str, when_used="json"),
]
