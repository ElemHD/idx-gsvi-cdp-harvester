"""
Atomic CSV checkpoint persistence and dataset finalization.
"""

import os
from typing import Set, Tuple
import pandas as pd

from config import CHECKPOINT_FILE, OUTPUT_CSV_FILE

class CheckpointManager:
    """
    Appends per-ticker monthly series to disk and tracks completed tickers across restarts.
    """
    def __init__(
        self,
        checkpoint_path: str = CHECKPOINT_FILE,
        final_output_path: str = OUTPUT_CSV_FILE
    ):
        self.checkpoint_path = checkpoint_path
        self.final_output_path = final_output_path

    def load_completed_codes(self) -> Set[str]:
        """
        Returns stock codes that already have all 48 monthly rows recorded in the checkpoint file.
        """
        if not os.path.exists(self.checkpoint_path):
            return set()

        try:
            df_cp = pd.read_csv(self.checkpoint_path, usecols=['Code', 'YearMonth'])
            # A ticker is complete only when all 48 monthly observations are present.
            counts = df_cp.groupby('Code')['YearMonth'].nunique()
            completed = set(counts[counts >= 48].index)
            return completed
        except Exception as e:
            print(f"[!] Warning reading checkpoint file: {e}")
            return set()

    def append_ticker_data(self, df_ticker: pd.DataFrame) -> None:
        if df_ticker is None or df_ticker.empty:
            return

        file_exists = os.path.exists(self.checkpoint_path) and os.path.getsize(self.checkpoint_path) > 0
        
        df_ticker.to_csv(
            self.checkpoint_path,
            mode='a',
            header=not file_exists,
            index=False,
            encoding='utf-8'
        )

    def finalize_dataset(self) -> Tuple[str, int, int]:
        """
        Deduplicates, sorts by (Code, YearMonth), and writes the final panel CSV.
        """
        if not os.path.exists(self.checkpoint_path):
            raise FileNotFoundError(f"Checkpoint file '{self.checkpoint_path}' tidak ditemukan.")

        df = pd.read_csv(self.checkpoint_path)
        df = df.drop_duplicates(subset=['Code', 'YearMonth'], keep='last')
        df = df.sort_values(by=['Code', 'YearMonth']).reset_index(drop=True)

        df.to_csv(self.final_output_path, index=False, encoding='utf-8')
        
        total_tickers = df['Code'].nunique()
        total_rows = len(df)

        return self.final_output_path, total_tickers, total_rows

if __name__ == "__main__":
    cm = CheckpointManager()
    completed = cm.load_completed_codes()
    print(f"Selesai di checkpoint: {len(completed)} emiten")
