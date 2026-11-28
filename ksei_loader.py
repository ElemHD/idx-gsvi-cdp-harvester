"""
KSEI Balancepos parser and ordinary equity ticker filter.
"""

import os
import re
import glob
from typing import List, Tuple, Set, Optional
import pandas as pd

from config import (
    KSEI_FOLDER,
    QUEUE_EXPORT_FILE,
    FINANCIAL_EXCLUSION_FILE,
    DEFAULT_FINANCIAL_TICKERS,
    KseiMode,
)

def load_financial_exclusion_list(filepath: Optional[str] = None) -> Set[str]:
    """
    Loads financial sector tickers from an external file, falling back to built-in defaults.
    """
    exclusion_file = filepath or FINANCIAL_EXCLUSION_FILE
    tickers = set(DEFAULT_FINANCIAL_TICKERS)
    
    if os.path.exists(exclusion_file):
        try:
            with open(exclusion_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip().upper()
                    if line and not line.startswith('#'):
                        if re.match(r'^[A-Z]{4}$', line):
                            tickers.add(line)
        except Exception as e:
            print(f"[!] Warning reading financial exclusion file: {e}")
            
    return tickers

def find_ksei_files(folder_path: str = KSEI_FOLDER) -> List[Tuple[str, str]]:
    """
    Finds pipe-delimited KSEI Balancepos files sorted chronologically by filename date or mtime.
    """
    candidates = []
    patterns = [
        os.path.join(folder_path, "Balancepos*.txt"),
        os.path.join(folder_path, "Balancepos*.csv"),
        os.path.join(folder_path, "*.txt"),
    ]
    
    seen = set()
    found_files = []
    for pattern in patterns:
        for fp in glob.glob(pattern):
            norm = os.path.normpath(fp)
            if norm not in seen:
                seen.add(norm)
                found_files.append(norm)

    for fp in found_files:
        fname = os.path.basename(fp)
        try:
            with open(fp, 'r', encoding='utf-8', errors='ignore') as f:
                first_line = f.readline()
                if '|' not in first_line or 'Code' not in first_line:
                    continue
        except Exception:
            continue

        match = re.search(r'Balancepos(\d{8})', fname, re.IGNORECASE)
        if match:
            date_key = match.group(1)
        else:
            mtime = os.path.getmtime(fp)
            date_key = str(int(mtime))

        candidates.append((fp, date_key))

    candidates.sort(key=lambda x: x[1])
    return candidates

def load_equity_codes_from_ksei(
    folder_path: str = KSEI_FOLDER,
    mode: str = KseiMode.LATEST_FILE_ONLY.value,
    exclude_financials: bool = False,
    export_queue: bool = True,
    queue_filepath: str = QUEUE_EXPORT_FILE,
) -> Tuple[List[str], pd.DataFrame]:
    """
    Extracts ordinary 4-letter IDX equity tickers and computes local retail ownership share
    from KSEI Balancepos snapshots.
    """
    ksei_files = find_ksei_files(folder_path)
    if not ksei_files:
        raise FileNotFoundError(
            f"Tidak ditemukan file KSEI berpemisah pipa (Balancepos*.txt) di folder: '{folder_path}'"
        )

    if mode == KseiMode.LATEST_FILE_ONLY.value or mode == "LATEST_FILE_ONLY":
        selected_files = [ksei_files[-1]]
        print(f"[+] Mode KSEI: LATEST_FILE_ONLY -> Membaca: {os.path.basename(selected_files[0][0])}")
    else:
        selected_files = ksei_files
        print(f"[+] Mode KSEI: ALL_FILES_UNION -> Membaca {len(selected_files)} file KSEI")

    all_dfs = []
    for fp, date_key in selected_files:
        try:
            df = pd.read_csv(fp, sep='|', dtype=str)
            df['Source_File'] = os.path.basename(fp)
            all_dfs.append(df)
        except Exception as e:
            print(f"[!] Gagal membaca {fp}: {e}")

    if not all_dfs:
        raise ValueError("Gagal memuat data dari file KSEI manapun.")

    combined_df = pd.concat(all_dfs, ignore_index=True)

    if 'Type' not in combined_df.columns or 'Code' not in combined_df.columns:
        raise KeyError("File KSEI tidak memiliki kolom 'Type' atau 'Code' yang valid.")

    equity_df = combined_df[combined_df['Type'].str.strip().str.upper() == 'EQUITY'].copy()

    # Keep only 4-letter ordinary share codes, dropping warrants (-W), rights (-R), preferred (P), and ETFs (X*).
    equity_df['Code'] = equity_df['Code'].str.strip().str.upper()
    valid_mask = equity_df['Code'].str.match(r'^[A-Z]{4}$')
    equity_df = equity_df[valid_mask].copy()

    equity_df = equity_df.drop_duplicates(subset=['Code'], keep='last')

    numeric_cols = ['Sec. Num', 'Price', 'Local ID', 'Total']
    for col in numeric_cols:
        if col in equity_df.columns:
            equity_df[col] = pd.to_numeric(equity_df[col], errors='coerce').fillna(0)

    # KSEI pipe files contain two 'Total' columns (Local and Foreign); pandas renames the second to 'Total.1'.
    if 'Total.1' in equity_df.columns:
        equity_df['Total.1'] = pd.to_numeric(equity_df['Total.1'], errors='coerce').fillna(0)
        equity_df['Total_Shares'] = equity_df['Total'] + equity_df['Total.1']
    elif 'Total' in equity_df.columns:
        equity_df['Total_Shares'] = equity_df['Total']
    else:
        equity_df['Total_Shares'] = equity_df.get('Sec. Num', 0)

    if 'Local ID' in equity_df.columns and 'Total_Shares' in equity_df.columns:
        denom = equity_df['Total_Shares'].replace(0, pd.NA)
        equity_df['Retail_Local_Pct'] = ((equity_df['Local ID'] / denom) * 100).fillna(0).round(4)
    else:
        equity_df['Retail_Local_Pct'] = 0.0

    financial_set = load_financial_exclusion_list()
    equity_df['Is_Financial'] = equity_df['Code'].isin(financial_set)

    if exclude_financials:
        initial_count = len(equity_df)
        equity_df = equity_df[~equity_df['Is_Financial']].copy()
        dropped = initial_count - len(equity_df)
        print(f"[+] Filter Sektor Keuangan Aktif: Mengeluarkan {dropped} emiten keuangan.")

    equity_df = equity_df.sort_values(by='Code').reset_index(drop=True)
    equity_codes = equity_df['Code'].tolist()

    if export_queue:
        cols_to_export = [
            col for col in [
                'Date', 'Code', 'Type', 'Price', 'Sec. Num', 'Local ID',
                'Total_Shares', 'Retail_Local_Pct', 'Is_Financial', 'Source_File'
            ] if col in equity_df.columns
        ]
        equity_df[cols_to_export].to_csv(queue_filepath, index=False)
        print(f"[+] Daftar antrean diekspor ke: {queue_filepath} (Total: {len(equity_codes)} emiten)")

    return equity_codes, equity_df

if __name__ == "__main__":
    codes, df_out = load_equity_codes_from_ksei(exclude_financials=False)
    print(f"Ekstraksi selesai. Total emiten: {len(codes)}")
    print("Contoh 10 emiten pertama:", codes[:10])
