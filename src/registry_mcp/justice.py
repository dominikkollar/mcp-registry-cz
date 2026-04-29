"""Scraper pro or.justice.cz – hledání firem podle fyzické osoby."""
from __future__ import annotations

import re
import httpx
from bs4 import BeautifulSoup

OR_BASE = "https://or.justice.cz/ias/ui"


def _clean_ico(raw: str) -> str:
    return re.sub(r"\s+", "", raw).strip()


async def search_companies_by_person(
    client: httpx.AsyncClient,
    prijmeni: str,
    jmeno: str = "",
    datum_narozeni: str = "",
    jen_platne: bool = False,
    pocet: int = 50,
) -> list[dict]:
    """
    Vrátí seznam firem, ve kterých osoba figuruje.

    datum_narozeni: formát DD.MM.RRRR nebo RRRR-MM-DD (auto-konverze)
    """
    # Konverze formátu data RRRR-MM-DD → DD.MM.RRRR
    if datum_narozeni and re.match(r"\d{4}-\d{2}-\d{2}", datum_narozeni):
        y, m, d = datum_narozeni.split("-")
        datum_narozeni = f"{d}.{m}.{y}"

    params: dict = {
        "prijmeni": prijmeni,
        "jmeno": jmeno,
        "narozeni": datum_narozeni,
        "polozek": str(min(pocet, 500)),
    }
    if jen_platne:
        params["jenPlatne"] = "PLATNE"

    r = await client.get(f"{OR_BASE}/rejstrik-$osoba", params=params)
    r.raise_for_status()

    return _parse_person_results(r.text)


def _parse_person_results(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    results: list[dict] = []

    for li in soup.select("li.result"):
        entry: dict = {}

        # Osobní údaje
        rows = li.select("table.result-details tr")
        for row in rows:
            ths = row.find_all("th")
            tds = row.find_all("td")
            for th, td in zip(ths, tds):
                label = th.get_text(strip=True).rstrip(":")
                value = td.get_text(" ", strip=True)
                if "Jméno" in label:
                    entry["jmeno_cele"] = value
                elif "Datum narození" in label:
                    entry["datum_narozeni"] = value
                elif "Adresa" in label:
                    entry["adresa"] = value
                elif "Angažmá" in label:
                    entry["angazma"] = value
                elif "Název subjektu" in label:
                    entry["nazev_firmy"] = value
                elif "IČO" in label:
                    entry["ico"] = _clean_ico(value)
                elif "Spisová značka" in label:
                    entry["spisova_znacka"] = value

        # Odkaz na detail firmy
        detail_link = li.select_one('a[href*="rejstrik-firma"]')
        if detail_link:
            href = detail_link.get("href", "")
            entry["or_url"] = f"{OR_BASE}/{href.lstrip('./')}" if href.startswith(".") else href

        if entry.get("ico") or entry.get("nazev_firmy"):
            results.append(entry)

    return results


async def get_or_extract(client: httpx.AsyncClient, ico: str) -> dict:
    """Načte základní info z OR výpisu na justice.cz (jako doplněk k ARES)."""
    ico = ico.zfill(8)
    # Search by IČO
    r = await client.get(
        f"{OR_BASE}/rejstrik-$firma",
        params={"ico": ico, "polozek": "5", "typHledani": "STARTS_WITH"},
    )
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")

    results = []
    for li in soup.select("li.result"):
        entry: dict = {"ico": ico}
        for row in li.select("table.result-details tr"):
            ths = row.find_all("th")
            tds = row.find_all("td")
            for th, td in zip(ths, tds):
                label = th.get_text(strip=True).rstrip(":")
                value = td.get_text(" ", strip=True)
                if "Název" in label or "Firma" in label:
                    entry["nazev"] = value
                elif "Sídlo" in label:
                    entry["sidlo"] = value
                elif "Spisová" in label:
                    entry["spisova_znacka"] = value

        # Detail link
        detail = li.select_one("a.detail")
        if detail:
            entry["or_url"] = detail.get("href", "")

        results.append(entry)

    return results[0] if results else {}
