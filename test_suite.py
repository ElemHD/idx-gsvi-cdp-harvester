"""
Unit and integration tests for IDX GSVI CDP Harvester.
"""

import os
import tempfile
import unittest
import numpy as np
import pandas as pd

from config import KeywordMode, KseiMode
from ksei_loader import load_equity_codes_from_ksei, load_financial_exclusion_list
from keyword_resolver import KeywordResolver
from gsvi_aggregator import aggregate_timeline_data, TARGET_MONTHS_48
from checkpoint_manager import CheckpointManager

class TestGSVIHarvester(unittest.TestCase):

    def test_fr01_ksei_equity_extraction(self):
        """Verifies strict equity filtering and 4-letter alphabetic ticker validation."""
        codes, df = load_equity_codes_from_ksei(
            mode=KseiMode.LATEST_FILE_ONLY.value,
            exclude_financials=False,
            export_queue=False
        )
        self.assertGreater(len(codes), 900)
        for c in codes:
            self.assertEqual(len(c), 4, f"Ticker '{c}' is not 4 letters")
            self.assertTrue(c.isalpha(), f"Ticker '{c}' contains non-alphabetic chars")
            self.assertTrue(c.isupper(), f"Ticker '{c}' is not uppercase")

        for excluded in ["EDJSA", "EDJSB", "MAMIP", "MYRXP"]:
            self.assertNotIn(excluded, codes)

        for col in ['Date', 'Code', 'Price', 'Sec. Num', 'Local ID', 'Total_Shares', 'Retail_Local_Pct']:
            self.assertIn(col, df.columns)

    def test_fr01_financial_exclusion(self):
        """Verifies optional financial sector exclusion."""
        codes_all, _ = load_equity_codes_from_ksei(exclude_financials=False, export_queue=False)
        codes_non_fin, _ = load_equity_codes_from_ksei(exclude_financials=True, export_queue=False)

        self.assertLess(len(codes_non_fin), len(codes_all))
        for fin in ["BBCA", "BBRI", "BMRI", "BBNI", "ABDA", "ADMF", "LIFE"]:
            self.assertNotIn(fin, codes_non_fin)
            self.assertIn(fin, codes_all)

    def test_fr03_keyword_resolver(self):
        """Verifies keyword resolution across SMART_HYBRID, RAW_TICKER, and ALL_PREFIX_SAHAM modes."""
        resolver_hybrid = KeywordResolver(mode=KeywordMode.SMART_HYBRID.value)
        self.assertEqual(resolver_hybrid.resolve("TLKM"), "TLKM")
        self.assertEqual(resolver_hybrid.resolve("ASII"), "ASII")
        self.assertEqual(resolver_hybrid.resolve("BACA"), "saham BACA")
        self.assertEqual(resolver_hybrid.resolve("FILM"), "saham FILM")
        self.assertEqual(resolver_hybrid.resolve("WOOD"), "saham WOOD")

        resolver_raw = KeywordResolver(mode=KeywordMode.RAW_TICKER.value)
        self.assertEqual(resolver_raw.resolve("BACA"), "BACA")
        self.assertEqual(resolver_raw.resolve("TLKM"), "TLKM")

        resolver_all = KeywordResolver(mode=KeywordMode.ALL_PREFIX_SAHAM.value)
        self.assertEqual(resolver_all.resolve("TLKM"), "saham TLKM")
        self.assertEqual(resolver_all.resolve("BACA"), "saham BACA")

    def test_fr05_zero_volume_handling(self):
        """Verifies that empty timelineData produces a balanced 48-month zero-filled series."""
        df_zero = aggregate_timeline_data(
            code="ZERO",
            keyword_used="ZERO",
            timeline_data=[],
            fetch_status="ZERO_VOLUME"
        )
        self.assertEqual(len(df_zero), 48)
        self.assertEqual(df_zero["YearMonth"].tolist(), TARGET_MONTHS_48)
        self.assertTrue((df_zero["GSVI_Raw"] == 0.0).all())
        self.assertTrue((df_zero["Ln_GSVI"] == 0.0).all())
        self.assertTrue((df_zero["GSVI_Max_Week"] == 0).all())
        self.assertTrue((df_zero["Weeks_Count"] == 0).all())
        self.assertTrue((df_zero["Fetch_Status"] == "ZERO_VOLUME").all())

    def test_section5_aggregation_and_log_transform(self):
        """Verifies weekly-to-monthly arithmetic mean, max week, and ln(1 + GSVI_Raw) calculations."""
        # 4 weeks in Jan 2021 ([40, 50, 60, 50] -> mean 50.0, max 60) and 1 week in Feb 2021 ([20]).
        mock_timeline = [
            {"time": "1609632000", "value": [40]},
            {"time": "1610236800", "value": [50]},
            {"time": "1610841600", "value": [60]},
            {"time": "1611446400", "value": [50]},
            {"time": "1612656000", "value": [20]},
        ]
        df = aggregate_timeline_data(
            code="TEST",
            keyword_used="TEST",
            timeline_data=mock_timeline,
            fetch_status="OK"
        )
        self.assertEqual(len(df), 48)

        jan = df[df["YearMonth"] == "2021-01"].iloc[0]
        self.assertAlmostEqual(jan["GSVI_Raw"], 50.0, places=2)
        self.assertEqual(jan["GSVI_Max_Week"], 60)
        self.assertEqual(jan["Weeks_Count"], 4)
        expected_ln_jan = round(float(np.log(1.0 + 50.0)), 4)
        self.assertAlmostEqual(jan["Ln_GSVI"], expected_ln_jan, places=4)
        self.assertEqual(jan["Fetch_Status"], "OK")

        feb = df[df["YearMonth"] == "2021-02"].iloc[0]
        self.assertAlmostEqual(feb["GSVI_Raw"], 20.0, places=2)
        self.assertEqual(feb["GSVI_Max_Week"], 20)
        self.assertEqual(feb["Weeks_Count"], 1)

        mar = df[df["YearMonth"] == "2021-03"].iloc[0]
        self.assertEqual(mar["GSVI_Raw"], 0.0)
        self.assertEqual(mar["Ln_GSVI"], 0.0)
        self.assertEqual(mar["Weeks_Count"], 0)

    def test_fr07_checkpoint_atomic_append_and_resume(self):
        """Verifies atomic checkpoint appending, completion detection, and final dataset export."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cp_path = os.path.join(tmpdir, "test_checkpoint.csv")
            out_path = os.path.join(tmpdir, "test_output.csv")
            cm = CheckpointManager(checkpoint_path=cp_path, final_output_path=out_path)

            self.assertEqual(len(cm.load_completed_codes()), 0)

            df1 = aggregate_timeline_data("AADI", "AADI", [], fetch_status="ZERO_VOLUME")
            cm.append_ticker_data(df1)
            self.assertEqual(cm.load_completed_codes(), {"AADI"})

            df2 = aggregate_timeline_data("BBCA", "BBCA", [], fetch_status="ZERO_VOLUME")
            cm.append_ticker_data(df2)
            self.assertEqual(cm.load_completed_codes(), {"AADI", "BBCA"})

            final_p, n_tickers, n_rows = cm.finalize_dataset()
            self.assertTrue(os.path.exists(final_p))
            self.assertEqual(n_tickers, 2)
            self.assertEqual(n_rows, 96)

if __name__ == "__main__":
    unittest.main()
