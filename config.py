"""
Configuration parameters for IDX GSVI CDP Harvester.
"""

import os
from enum import Enum

class KeywordMode(str, Enum):
    RAW_TICKER = "RAW_TICKER"
    SMART_HYBRID = "SMART_HYBRID"
    ALL_PREFIX_SAHAM = "ALL_PREFIX_SAHAM"

class KseiMode(str, Enum):
    LATEST_FILE_ONLY = "LATEST_FILE_ONLY"
    ALL_FILES_UNION = "ALL_FILES_UNION"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KSEI_FOLDER = BASE_DIR
QUEUE_EXPORT_FILE = os.path.join(BASE_DIR, "ksei_equity_tickers_extracted.csv")
CHECKPOINT_FILE = os.path.join(BASE_DIR, "gsvi_injected_checkpoint.csv")
OUTPUT_CSV_FILE = os.path.join(BASE_DIR, "parsed_google_trends_gsvi_2021_2024.csv")
FINANCIAL_EXCLUSION_FILE = os.path.join(BASE_DIR, "financial_tickers_exclusion.txt")

START_DATE = "2021-01-01"
END_DATE = "2024-12-31"
TIMEFRAME = f"{START_DATE} {END_DATE}"
GEO = "ID"
HL = "id"
TIMEZONE_OFFSET = -420  # WIB (UTC+7) offset in minutes for Google Trends API

MIN_JITTER_DELAY = 5.0
MAX_JITTER_DELAY = 9.5
BATCH_COOLDOWN_SIZE = 40
BATCH_COOLDOWN_SECONDS = 60.0
MAX_RETRIES = 3

CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
TRENDS_URL = "https://trends.google.com/trends/explore?geo=ID"

# Tickers that collide with everyday Indonesian or English words require the "saham " prefix in SMART_HYBRID mode.
DEFAULT_AMBIGUOUS_TICKERS = {
    "AMAN", "BACA", "BANK", "BOLA", "BOSS", "BUAH", "BUMI", "CAMP", "CARE",
    "CARS", "DAYA", "DEWA", "FILM", "FOOD", "GOOD", "HOPE", "KIDS", "KOTA",
    "LIFE", "LUCY", "MAIN", "MARI", "NASA", "PADI", "PLAN", "POOL", "RISE",
    "SATU", "SINI", "SOUL", "STAR", "TAXI", "TOYS", "TRUE", "UANG", "WIFI",
    "WINE", "WOOD", "ZONE"
}

DEFAULT_FINANCIAL_TICKERS = {
    # Commercial and digital banks
    "AGRO", "AMAR", "ARTO", "BABP", "BACA", "BANK", "BBCA", "BBHI", "BBKP",
    "BBMD", "BBNI", "BBRI", "BBSI", "BBTN", "BBYB", "BCIC", "BDMN", "BEKS",
    "BGTG", "BINA", "BJBR", "BJTM", "BKSW", "BMAS", "BMRI", "BNBA", "BNGA",
    "BNII", "BNLI", "BRIS", "BSIM", "BSWD", "BTPS", "BTPN", "BVIC", "DNAR",
    "INPC", "MASB", "MAYA", "MCOR", "MEGA", "NISP", "NOBU", "PNBN", "SDRA",
    # Multifinance
    "ADMF", "BBLD", "BFIN", "BPFI", "CFIN", "DEFI", "FINN", "FUJI", "HDFA",
    "IMFI", "MFIN", "POLA", "TIFA", "TRUS", "VTNY", "WOMF",
    # Insurance
    "ABDA", "AHAP", "AMAG", "ASBI", "ASDM", "ASJT", "ASMI", "ASRM", "JMAS",
    "LIFE", "LPGI", "MREI", "MTWI", "PNLF", "VINS",
    # Securities, brokerage, and financial holdings
    "APIC", "BCAP", "BHAT", "GSMF", "KREN", "PADI", "PANS", "PEGE", "PLAS",
    "RELI", "SMMA", "TRIM", "TRIN", "VRNA", "YULE"
}
