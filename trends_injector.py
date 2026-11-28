"""
CDP session manager and in-page JavaScript fetch() injector for Google Trends.
"""

import time
import random
import sys
from typing import Dict, Any, Optional
from playwright.sync_api import sync_playwright, Browser, Page, Playwright

from config import (
    CDP_URL,
    TRENDS_URL,
    TIMEFRAME,
    GEO,
    HL,
    TIMEZONE_OFFSET,
    MIN_JITTER_DELAY,
    MAX_JITTER_DELAY,
    BATCH_COOLDOWN_SIZE,
    BATCH_COOLDOWN_SECONDS,
    MAX_RETRIES,
)

def play_alert_sound():
    """Emits an audible alert when rate-limiting occurs."""
    try:
        import winsound
        winsound.Beep(1000, 500)
        winsound.Beep(1500, 400)
    except Exception:
        sys.stdout.write("\a")
        sys.stdout.flush()

# Two-stage fetch executed inside the active browser tab so requests inherit user cookies and TLS state.
JS_INJECTION_SCRIPT = """
async (params) => {
    const { keyword, timeframe, geo, hl, tz } = params;

    try {
        if (document.title.includes('429') || document.title.includes('Too Many Requests') || document.title.toLowerCase().includes('sorry')) {
            return { status: "RATE_LIMITED", http_code: 429, error: document.title };
        }

        // Request the TIMESERIES widget token from /trends/api/explore before fetching multiline points.
        const exploreReq = {
            comparisonItem: [{ keyword: keyword, geo: geo, time: timeframe }],
            category: 0,
            property: ""
        };

        const exploreUrl = `/trends/api/explore?hl=${encodeURIComponent(hl)}&tz=${tz}&req=${encodeURIComponent(JSON.stringify(exploreReq))}`;

        const res1 = await window.fetch(exploreUrl, {
            method: "GET",
            headers: {
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest"
            },
            credentials: "include"
        });

        if (res1.status === 429 || res1.status === 403) {
            return { status: "RATE_LIMITED", http_code: res1.status };
        }

        const text1 = await res1.text();

        if (text1.toLowerCase().includes('captcha') || text1.trim().startsWith('<html') || text1.trim().startsWith('<!doctype')) {
            return { status: "CAPTCHA_DETECTED", http_code: res1.status, preview: text1.slice(0, 300) };
        }

        if (!res1.ok) {
            return { status: "HTTP_ERROR", http_code: res1.status, error: text1.slice(0, 300) };
        }

        // Google Trends responses begin with the 5-byte XSSI guard ")]}',\\n" before the JSON object.
        const jsonStart1 = text1.indexOf('{');
        if (jsonStart1 === -1) {
            return { status: "PARSE_ERROR", error: "No JSON object found in explore response", raw: text1.slice(0, 200) };
        }

        let data1;
        try {
            data1 = JSON.parse(text1.slice(jsonStart1));
        } catch (e) {
            return { status: "PARSE_ERROR", error: e.toString(), raw: text1.slice(0, 200) };
        }

        const widgets = data1.widgets || [];
        const timeWidget = widgets.find(w => w.id === 'TIMESERIES');

        if (!timeWidget || !timeWidget.token || !timeWidget.request) {
            return { status: "ZERO_VOLUME", timelineData: [] };
        }

        const multilineUrl = `/trends/api/widgetdata/multiline?hl=${encodeURIComponent(hl)}&tz=${tz}&req=${encodeURIComponent(JSON.stringify(timeWidget.request))}&token=${encodeURIComponent(timeWidget.token)}`;

        const res2 = await window.fetch(multilineUrl, {
            method: "GET",
            headers: {
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest"
            },
            credentials: "include"
        });

        if (res2.status === 429 || res2.status === 403) {
            return { status: "RATE_LIMITED", http_code: res2.status };
        }

        const text2 = await res2.text();

        if (text2.toLowerCase().includes('captcha') || text2.trim().startsWith('<html') || text2.trim().startsWith('<!doctype')) {
            return { status: "CAPTCHA_DETECTED", http_code: res2.status, preview: text2.slice(0, 300) };
        }

        if (!res2.ok) {
            return { status: "HTTP_ERROR", http_code: res2.status, error: text2.slice(0, 300) };
        }

        const jsonStart2 = text2.indexOf('{');
        if (jsonStart2 === -1) {
            return { status: "PARSE_ERROR", error: "No JSON object found in multiline response", raw: text2.slice(0, 200) };
        }

        let data2;
        try {
            data2 = JSON.parse(text2.slice(jsonStart2));
        } catch (e) {
            return { status: "PARSE_ERROR", error: e.toString(), raw: text2.slice(0, 200) };
        }

        const timelineData = (data2.default && data2.default.timelineData) ? data2.default.timelineData : [];

        if (!timelineData || timelineData.length === 0) {
            return { status: "ZERO_VOLUME", timelineData: [] };
        }

        return { status: "OK", timelineData: timelineData };

    } catch (err) {
        return { status: "EXCEPTION", error: err.toString() };
    }
};
"""

class TrendsInjector:
    """
    Attaches to a running Chromium browser over CDP and evaluates in-page Google Trends fetch calls.
    """
    def __init__(self, cdp_url: str = CDP_URL):
        self.cdp_url = cdp_url
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.request_count = 0

    def connect(self, auto_launch: bool = False, headless: bool = False) -> Page:
        """
        Attaches to the remote debugging port, or launches Chrome directly when auto_launch is enabled.
        """
        self.playwright = sync_playwright().start()

        connected_via_cdp = False
        try:
            print(f"[+] Menghubungkan ke peramban via CDP: {self.cdp_url} ...")
            self.browser = self.playwright.chromium.connect_over_cdp(self.cdp_url)
            connected_via_cdp = True
            print(f"[OK] Terhubung ke browser via CDP port {self.cdp_url}!")
        except Exception as e:
            if not auto_launch:
                raise ConnectionError(
                    f"\n[!] TIDAK DAPAT MENGHUBUNGI PORT DEBUGGING {self.cdp_url}!\n"
                    f"Cara 1: Buka peramban dengan menjalankan script: .\\launch_chrome_cdp.ps1\n"
                    f"Cara 2: Tambahkan flag --auto-launch agar skrip meluncurkan Chrome otomatis:\n"
                    f"        python gsvi_harvester.py --auto-launch\n"
                    f"Detail error: {e}"
                )
            print(f"[!] Port CDP tidak aktif. Meluncurkan Google Chrome secara otomatis (auto_launch=True, headless={headless})...")
            self.browser = self.playwright.chromium.launch(channel="chrome", headless=headless)

        if connected_via_cdp:
            target_page = None
            for context in self.browser.contexts:
                for p in context.pages:
                    if "trends.google.com" in p.url:
                        target_page = p
                        break
                if target_page:
                    break

            if not target_page:
                if self.browser.contexts and self.browser.contexts[0].pages:
                    target_page = self.browser.contexts[0].pages[0]
                else:
                    context = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
                    target_page = context.new_page()

                print(f"[+] Membuka Google Trends: {TRENDS_URL} ...")
                try:
                    target_page.goto("https://trends.google.com", wait_until="domcontentloaded")
                except Exception:
                    pass
                target_page.goto(TRENDS_URL, wait_until="domcontentloaded")
                time.sleep(2.0)
            else:
                print(f"[+] Menggunakan tab aktif yang sudah ada: {target_page.url}")

            self.page = target_page
        else:
            context = self.browser.new_context()
            self.page = context.new_page()
            print(f"[+] Membuka Google Trends: {TRENDS_URL} ...")
            try:
                self.page.goto("https://trends.google.com", wait_until="domcontentloaded")
            except Exception:
                pass
            self.page.goto(TRENDS_URL, wait_until="domcontentloaded")
            time.sleep(2.0)

        if self.page:
            title = self.page.title()
            if "429" in title or "Too Many Requests" in title:
                print(f"\n[!] PERINGATAN: Tab browser saat ini menampilkan '{title}'.")
                print("[!] Google membatasi IP sementara karena permintaan tanpa sesi login.")

        return self.page

    def harvest_ticker(
        self,
        keyword: str,
        timeframe: str = TIMEFRAME,
        geo: str = GEO,
        hl: str = HL,
        tz: int = TIMEZONE_OFFSET,
        max_retries: int = MAX_RETRIES
    ) -> Dict[str, Any]:
        """
        Executes the two-stage Trends fetch for a keyword with jitter, periodic batch cooldowns, and 429 backoff.
        """
        if not self.page:
            raise RuntimeError("Browser belum terhubung. Panggil connect() terlebih dahulu.")

        params = {
            "keyword": keyword,
            "timeframe": timeframe,
            "geo": geo,
            "hl": hl,
            "tz": tz
        }

        retries = 0
        while retries <= max_retries:
            self.request_count += 1

            if self.request_count > 1 and (self.request_count % BATCH_COOLDOWN_SIZE) == 0:
                print(f"\n[~] Rehat berkala (Cooldown {BATCH_COOLDOWN_SECONDS} detik setelah {self.request_count} request)...")
                time.sleep(BATCH_COOLDOWN_SECONDS)

            try:
                res = self.page.evaluate(JS_INJECTION_SCRIPT, params)
            except Exception as e:
                res = {"status": "EXCEPTION", "error": str(e)}

            status = res.get("status")

            if status == "OK" or status == "ZERO_VOLUME":
                delay = random.uniform(MIN_JITTER_DELAY, MAX_JITTER_DELAY)
                time.sleep(delay)
                return res

            elif status in ("RATE_LIMITED", "CAPTCHA_DETECTED"):
                backoff_time = 60.0 * (retries + 1)
                print(f"\n{'='*70}")
                print(f"[!] PERINGATAN: Terdeteksi {status} dari Google Trends (Status: {res.get('http_code')})")
                print(f"[!] Percobaan {retries + 1}/{max_retries}. Pendinginan otomatis selama {backoff_time:.0f} detik...")
                print(f"{'='*70}")
                play_alert_sound()

                try:
                    print("[+] Memuat ulang halaman Google Trends di peramban untuk me-refresh sesi...")
                    self.page.goto(TRENDS_URL, wait_until="domcontentloaded")
                except Exception as e:
                    print(f"[!] Gagal reload halaman: {e}")

                time.sleep(backoff_time)
                print("[+] Melanjutkan harvesting setelah pendinginan...")
                retries += 1

            else:
                print(f"[!] Warning on '{keyword}': {status} ({res.get('error') or res.get('http_code')}). Retry {retries + 1}/{max_retries}...")
                time.sleep(random.uniform(5.0, 10.0))
                retries += 1

        print(f"[!] Gagal mengambil data untuk keyword '{keyword}' setelah {max_retries} percobaan.")
        return {"status": "FAILED", "timelineData": []}

    def close(self):
        """Disconnects Playwright without closing the user's external browser process."""
        if self.browser:
            try:
                self.browser.close()
            except Exception:
                pass
        if self.playwright:
            try:
                self.playwright.stop()
            except Exception:
                pass
        self.page = None
        self.browser = None
        self.playwright = None
