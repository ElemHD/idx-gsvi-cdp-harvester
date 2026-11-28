"""
Google Trends Status Checker
Checks if Google Trends is accessible or still under temporary IP cooldown (HTTP 429).
"""

import sys
from playwright.sync_api import sync_playwright

def check_status():
    print("[*] Memeriksa status akses Google Trends dari IP Anda...")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()
            try:
                page.goto("https://trends.google.com", timeout=15000, wait_until="domcontentloaded")
            except Exception:
                pass
            page.goto("https://trends.google.com/trends/explore?geo=ID", timeout=15000, wait_until="domcontentloaded")
            title = page.title()
            browser.close()

            if "429" in title or "Too Many Requests" in title:
                print(f"[!] STATUS: MASIH COOLDOWN (Error 429: Too Many Requests)")
                print("    Google masih membatasi IP ini sementara waktu (biasanya 15-30 menit).")
                print("    Solusi cepat:")
                print("    1. Ganti jaringan (misal: aktifkan hotspot HP / reconnect data seluler)")
                print("    2. ATAU tunggu beberapa menit lagi hingga cooldown Google terbuka otomatis.")
                return False
            else:
                print(f"[OK] STATUS: NORMAL & SIAP! Judul Halaman: '{title}'")
                print("    Akses ke Google Trends sudah pulih. Siap melanjutkan harvesting!")
                return True
    except Exception as e:
        print(f"[!] Error saat memeriksa: {e}")
        return False

if __name__ == "__main__":
    is_ready = check_status()
    sys.exit(0 if is_ready else 1)
