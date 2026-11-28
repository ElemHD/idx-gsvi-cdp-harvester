"""
Keyword disambiguation for IDX equity tickers on Google Trends.
"""

from typing import Set, Optional
from config import KeywordMode, DEFAULT_AMBIGUOUS_TICKERS

class KeywordResolver:
    """
    Resolves stock tickers into Google Trends queries and prefixes ambiguous words with "saham ".
    """
    def __init__(
        self,
        mode: str = KeywordMode.SMART_HYBRID.value,
        custom_ambiguous_tickers: Optional[Set[str]] = None
    ):
        self.mode = mode
        self.ambiguous_tickers = set(DEFAULT_AMBIGUOUS_TICKERS)
        if custom_ambiguous_tickers:
            self.ambiguous_tickers.update(custom_ambiguous_tickers)

    def resolve(self, code: str) -> str:
        """
        Maps a 4-letter ticker to its search query according to the active mode:
        RAW_TICKER ('TLKM'), SMART_HYBRID ('saham BACA' if ambiguous, else 'TLKM'), or ALL_PREFIX_SAHAM ('saham TLKM').
        """
        clean_code = code.strip().upper()

        if self.mode == KeywordMode.RAW_TICKER.value or self.mode == "RAW_TICKER":
            return clean_code

        elif self.mode == KeywordMode.ALL_PREFIX_SAHAM.value or self.mode == "ALL_PREFIX_SAHAM":
            return f"saham {clean_code}"

        elif self.mode == KeywordMode.SMART_HYBRID.value or self.mode == "SMART_HYBRID":
            if clean_code in self.ambiguous_tickers:
                return f"saham {clean_code}"
            return clean_code

        return clean_code

    def is_ambiguous(self, code: str) -> bool:
        return code.strip().upper() in self.ambiguous_tickers

if __name__ == "__main__":
    resolver = KeywordResolver(mode=KeywordMode.SMART_HYBRID.value)
    test_codes = ["TLKM", "ASII", "BACA", "FILM", "BBCA", "WOOD", "ADRO", "BUMI"]
    for c in test_codes:
        kw = resolver.resolve(c)
        amb = resolver.is_ambiguous(c)
        print(f"Code: {c:5s} -> Keyword: '{kw:12s}' (Ambiguous: {amb})")
