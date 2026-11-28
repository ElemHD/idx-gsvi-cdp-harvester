"""
CLI orchestrator for IDX GSVI CDP Harvester.
"""

import sys
import os
import argparse
import time
from typing import List

# Reconfigure Windows console streams to UTF-8 so Rich table borders render without cp1252 errors.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeRemainingColumn

from config import (
    KSEI_FOLDER,
    CDP_URL,
    CDP_PORT,
    TIMEFRAME,
    GEO,
    HL,
    TIMEZONE_OFFSET,
    KeywordMode,
    KseiMode,
)
from ksei_loader import load_equity_codes_from_ksei
from keyword_resolver import KeywordResolver
from trends_injector import TrendsInjector
from gsvi_aggregator import aggregate_timeline_data
from checkpoint_manager import CheckpointManager

console = Console(force_terminal=True, legacy_windows=False) if sys.platform == "win32" else Console()

def display_banner():
    banner_text = (
        "[bold cyan]Local Browser-Injected GSVI Harvester (BEI 2021-2024)[/bold cyan]\n"
        "[dim]Analisis Prediktabilitas Dampak Pasar Akibat Partisipasi Berlebih Investor Ritel Lokal[/dim]\n"
        "[green]CDP Attach + In-Page JS fetch() Injection | Sesi Google Browser Asli[/green]"
    )
    console.print(Panel(banner_text, border_style="cyan"))

def parse_args():
    parser = argparse.ArgumentParser(
        description="Local Browser-Injected GSVI Harvester (BEI 2021-2024)"
    )
    parser.add_argument(
        "--ksei-folder",
        type=str,
        default=KSEI_FOLDER,
        help="Folder tempat file Balancepos*.txt berada (default: direktori saat ini)"
    )
    parser.add_argument(
        "--ksei-mode",
        type=str,
        choices=[KseiMode.LATEST_FILE_ONLY.value, KseiMode.ALL_FILES_UNION.value],
        default=KseiMode.LATEST_FILE_ONLY.value,
        help="Mode pembacaan KSEI (LATEST_FILE_ONLY atau ALL_FILES_UNION)"
    )
    parser.add_argument(
        "--keyword-mode",
        type=str,
        choices=[KeywordMode.SMART_HYBRID.value, KeywordMode.RAW_TICKER.value, KeywordMode.ALL_PREFIX_SAHAM.value],
        default=KeywordMode.SMART_HYBRID.value,
        help="Mode kata kunci Google Trends (SMART_HYBRID, RAW_TICKER, ALL_PREFIX_SAHAM)"
    )
    parser.add_argument(
        "--exclude-financials",
        action="store_true",
        default=False,
        help="Kecualikan saham sektor keuangan (perbankan, asuransi, pembiayaan, sekuritas)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=CDP_PORT,
        help=f"Port remote debugging browser (default: {CDP_PORT})"
    )
    parser.add_argument(
        "--auto-launch",
        action="store_true",
        help="Luncurkan Chrome otomatis jika port CDP 9222 tidak aktif"
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Jalankan Chrome dalam mode headless (latar belakang) saat auto-launch"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Ekstrak KSEI dan tampilkan antrean tanpa menghubungkan ke browser"
    )
    parser.add_argument(
        "--test-ticker",
        type=str,
        default=None,
        help="Uji coba harvesting 1 kode emiten (contoh: --test-ticker TLKM)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Batasi harvesting ke N emiten pertama untuk pengujian bertahap"
    )
    return parser.parse_args()

def main():
    display_banner()
    args = parse_args()

    console.print("[bold yellow][Step 1/5][/bold yellow] Memindai dan mengekstrak kode saham EQUITY dari file KSEI...")
    try:
        equity_codes, df_ksei = load_equity_codes_from_ksei(
            folder_path=args.ksei_folder,
            mode=args.ksei_mode,
            exclude_financials=args.exclude_financials,
            export_queue=True
        )
    except Exception as e:
        console.print(f"[bold red][!] Error ekstraksi KSEI:[/bold red] {e}")
        sys.exit(1)

    total_extracted = len(equity_codes)
    console.print(f"[green][OK] Berhasil mengekstrak {total_extracted} emiten EQUITY (4 huruf biasa).[/green]")

    resolver = KeywordResolver(mode=args.keyword_mode)
    console.print(f"[bold yellow][Step 2/5][/bold yellow] Mode Kata Kunci: [cyan]{args.keyword_mode}[/cyan]")

    checkpoint_mgr = CheckpointManager()
    completed_codes = checkpoint_mgr.load_completed_codes()
    remaining_codes = [c for c in equity_codes if c not in completed_codes]

    table = Table(title="Ringkasan Parameter & Antrean Harvesting")
    table.add_column("Parameter", style="cyan", no_wrap=True)
    table.add_column("Nilai", style="magenta")
    table.add_row("Total Emiten KSEI Terdaftar", str(total_extracted))
    table.add_row("Filter Sektor Keuangan", "Aktif (Dikecualikan)" if args.exclude_financials else "Non-Aktif (Semua Sektor)")
    table.add_row("Mode Pembacaan KSEI", args.ksei_mode)
    table.add_row("Mode Keyword Google Trends", args.keyword_mode)
    table.add_row("Emiten Sudah Selesai di Checkpoint", f"{len(completed_codes)} emiten")
    table.add_row("Emiten Tersisa untuk Dipanen", f"{len(remaining_codes)} emiten")
    table.add_row("Rentang Waktu Observasi", TIMEFRAME)
    table.add_row("Wilayah Geografis (Geo)", GEO)
    table.add_row("Port CDP Browser", str(args.port))
    console.print(table)

    if args.dry_run:
        console.print("\n[bold green][DRY RUN SELESAI][/bold green] Ekstraksi KSEI berhasil. File antrean tersimpan di 'ksei_equity_tickers_extracted.csv'.")
        console.print("Contoh 10 kata kunci yang dihasilkan:")
        for code in equity_codes[:10]:
            kw = resolver.resolve(code)
            amb = resolver.is_ambiguous(code)
            console.print(f"  - {code:5s} -> '{kw}' (Disambiguasi: {amb})")
        return

    if args.test_ticker:
        test_code = args.test_ticker.strip().upper()
        test_keyword = resolver.resolve(test_code)
        console.print(f"\n[bold yellow]Mode Pengujian Ticker Tunggal:[/bold yellow] {test_code} (Keyword: '{test_keyword}')")
        injector = TrendsInjector(cdp_url=f"http://127.0.0.1:{args.port}")
        try:
            injector.connect(auto_launch=args.auto_launch, headless=args.headless)
            res = injector.harvest_ticker(test_keyword)
            df_res = aggregate_timeline_data(test_code, test_keyword, res.get("timelineData", []), fetch_status=res.get("status", "OK"))
            console.print(f"\n[green]Hasil Pengujian '{test_code}':[/green] (Status: {res.get('status')})")
            console.print(df_res.head(6))
            console.print(f"Total baris bulan: {len(df_res)} | Rata-rata GSVI_Raw: {df_res['GSVI_Raw'].mean():.2f}")
        finally:
            injector.close()
        return

    if args.limit:
        remaining_codes = remaining_codes[:args.limit]
        console.print(f"[yellow]Membatasi antrean ke {len(remaining_codes)} emiten pertama (--limit {args.limit}).[/yellow]")

    if not remaining_codes:
        console.print("\n[bold green]Semua emiten ({total_extracted}) sudah selesai dipanen![/bold green]")
        final_path, t_count, r_count = checkpoint_mgr.finalize_dataset()
        console.print(f"[green]Dataset final siap di: {final_path} ({t_count} emiten, {r_count} baris bulan).[/green]")
        return

    console.print(f"\n[bold yellow][Step 3/5][/bold yellow] Menghubungkan ke Google Chrome / Edge via CDP port {args.port}...")
    injector = TrendsInjector(cdp_url=f"http://127.0.0.1:{args.port}")
    try:
        injector.connect(auto_launch=args.auto_launch, headless=args.headless)
    except ConnectionError as ce:
        console.print(f"[bold red]{ce}[/bold red]")
        sys.exit(1)

    if injector.page:
        while "429" in injector.page.title() or "Too Many Requests" in injector.page.title():
            console.print("[yellow][~] Google Trends saat ini masih dalam masa pendinginan IP sementara (Error 429).[/yellow]")
            console.print("[dim]Menunggu 45 detik otomatis... (Atau Anda dapat mengganti koneksi/hotspot HP untuk akses langsung).[/dim]")
            time.sleep(45.0)
            try:
                injector.page.goto(TRENDS_URL, wait_until="domcontentloaded")
            except Exception:
                pass
        console.print("[green][OK] Google Trends terverifikasi aktif & siap merespons.[/green]")

    console.print(f"\n[bold yellow][Step 4/5][/bold yellow] Memulai proses harvesting {len(remaining_codes)} emiten tersisa...\n")
    
    harvested_count = 0
    start_time = time.time()

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TextColumn("({task.completed}/{task.total})"),
            TimeRemainingColumn(),
            console=console
        ) as progress:
            task = progress.add_task("[cyan]Memanen GSVI...", total=len(remaining_codes))

            for idx, code in enumerate(remaining_codes, start=1):
                keyword = resolver.resolve(code)
                progress.update(task, description=f"[cyan]Panen: [bold]{code}[/bold] ('{keyword}')...")

                res = injector.harvest_ticker(
                    keyword=keyword,
                    timeframe=TIMEFRAME,
                    geo=GEO,
                    hl=HL,
                    tz=TIMEZONE_OFFSET
                )

                timeline_data = res.get("timelineData", [])
                fetch_status = res.get("status", "OK")

                df_ticker_monthly = aggregate_timeline_data(
                    code=code,
                    keyword_used=keyword,
                    timeline_data=timeline_data,
                    fetch_status=fetch_status
                )

                checkpoint_mgr.append_ticker_data(df_ticker_monthly)
                harvested_count += 1
                progress.advance(task)

                avg_val = df_ticker_monthly["GSVI_Raw"].mean()
                status_color = "green" if fetch_status == "OK" else "yellow"
                console.print(
                    f"  [{status_color}][OK] [{idx}/{len(remaining_codes)}] {code:5s}[/{status_color}] | "
                    f"Keyword: '{keyword:12s}' | Status: {fetch_status:12s} | "
                    f"Rata-rata GSVI: {avg_val:6.2f} | 48 Bulan Ditambahkan"
                )

    except KeyboardInterrupt:
        console.print("\n\n[bold yellow][!] Harvesting dihentikan manual oleh pengguna (Ctrl+C).[/bold yellow]")
        console.print(f"[green]Data {harvested_count} emiten yang berhasil tetap aman di checkpoint CSV.[/green]")
        console.print("Jalankan skrip kembali kapan saja untuk melanjutkan secara otomatis.")
    finally:
        injector.close()

    console.print(f"\n[bold yellow][Step 5/5][/bold yellow] Menyinkronkan dan memfinalisasi dataset...")
    try:
        final_path, t_count, r_count = checkpoint_mgr.finalize_dataset()
        elapsed = time.time() - start_time
        console.print(Panel(
            f"[bold green][OK] PROSES HARVESTING SELESAI![/bold green]\n\n"
            f"File Output Final: [bold cyan]{final_path}[/bold cyan]\n"
            f"Total Emiten Terproses: [magenta]{t_count}[/magenta] emiten\n"
            f"Total Baris Data Bulanan: [magenta]{r_count}[/magenta] baris (48 bulan per emiten)\n"
            f"Waktu Eksekusi: [yellow]{elapsed/60:.1f} menit[/yellow]",
            border_style="green"
        ))
    except Exception as e:
        console.print(f"[!] Warning saat finalisasi: {e}")

if __name__ == "__main__":
    main()
