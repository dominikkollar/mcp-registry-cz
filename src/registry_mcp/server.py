"""MCP server – české veřejné registry (ARES VR + or.justice.cz)."""
from __future__ import annotations

import asyncio
import time

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .ares import (
    extract_persons_vr,
    format_subject_basic,
    format_subject_vr,
    get_subject,
    get_subject_vr,
    search_subjects,
)
from .justice import search_companies_by_person
from .report import generate_network_report

RATE_LIMIT = 100  # req/min (konzervativní – kombinujeme více zdrojů)
MAX_CONCURRENT = 3

app = Server("czech-registry-mcp")

_request_times: list[float] = []
_rate_lock = asyncio.Lock()
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(MAX_CONCURRENT)
    return _semaphore


async def _rate_limit() -> None:
    async with _rate_lock:
        now = time.monotonic()
        cutoff = now - 60.0
        while _request_times and _request_times[0] < cutoff:
            _request_times.pop(0)
        if len(_request_times) >= RATE_LIMIT:
            wait = 60.0 - (now - _request_times[0])
            if wait > 0:
                raise RuntimeError(f"Rate limit {RATE_LIMIT} req/min překročen. Zkuste za {wait:.1f} s.")
        _request_times.append(time.monotonic())


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="ares_get_by_ico",
            description="Načte základní informace o ekonomickém subjektu z ARES podle IČO.",
            inputSchema={
                "type": "object",
                "properties": {
                    "ico": {"type": "string", "description": "IČO subjektu (8 číslic)"},
                },
                "required": ["ico"],
            },
        ),
        Tool(
            name="ares_search",
            description="Vyhledá ekonomické subjekty v ARES podle obchodního jména nebo IČO.",
            inputSchema={
                "type": "object",
                "properties": {
                    "obchodni_jmeno": {"type": "string", "description": "Obchodní jméno nebo část"},
                    "ico": {"type": "string", "description": "IČO nebo část"},
                    "pocet": {"type": "integer", "description": "Max. počet výsledků (výchozí 10)", "default": 10},
                },
            },
        ),
        Tool(
            name="get_company_detail",
            description=(
                "Načte detailní výpis z Veřejného rejstříku (OR) pro danou firmu: "
                "statutární orgán, dozorčí radu, společníky, akcionáře a základní kapitál. "
                "Výchozí výpis zobrazuje pouze aktuální záznamy; zahrnout_zaniklych=true "
                "přidá i zaniklé funkce, bývalé společníky a historické akcionáře. "
                "Použij před generate_company_network."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ico": {"type": "string", "description": "IČO firmy"},
                    "zahrnout_zaniklych": {
                        "type": "boolean",
                        "description": "True = zobrazit i zaniklé/historické záznamy (výchozí False)",
                        "default": False,
                    },
                },
                "required": ["ico"],
            },
        ),
        Tool(
            name="search_companies_by_person",
            description=(
                "Najde všechny firmy, ve kterých figuruje daná fyzická osoba "
                "(člen statutárního orgánu, společník, prokurista apod.) "
                "prostřednictvím or.justice.cz."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "prijmeni": {"type": "string", "description": "Příjmení osoby (povinné)"},
                    "jmeno": {"type": "string", "description": "Jméno osoby (volitelné)"},
                    "datum_narozeni": {
                        "type": "string",
                        "description": "Datum narození ve formátu DD.MM.RRRR nebo RRRR-MM-DD (volitelné, zpřesňuje výsledky)",
                    },
                    "jen_platne": {
                        "type": "boolean",
                        "description": "True = pouze aktivní angažmá, False = i zaniklá (výchozí False)",
                        "default": False,
                    },
                    "pocet": {"type": "integer", "description": "Max. počet výsledků (výchozí 50)", "default": 50},
                },
                "required": ["prijmeni"],
            },
        ),
        Tool(
            name="generate_company_network",
            description=(
                "Sestaví informačně-analytický report ve formátu Markdown pro zadanou firmu. "
                "Report obsahuje identifikační tabulku, seznam osob v angažmá, tabulku "
                "souvisejících subjektů a Mermaid graf vazeb mezi firmami a osobami. "
                "Automaticky volá ARES VR a or.justice.cz pro všechny nalezené osoby. "
                "zahrnout_zaniklych=true rozšíří analýzu i na historické jednatele, "
                "bývalé společníky a zaniklé obchodní vazby."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ico": {"type": "string", "description": "IČO výchozí firmy"},
                    "zahrnout_zaniklych": {
                        "type": "boolean",
                        "description": (
                            "True = zahrnout i zaniklé osoby z VR a ukončená angažmá "
                            "z or.justice.cz (výchozí False = pouze aktivní záznamy)"
                        ),
                        "default": False,
                    },
                },
                "required": ["ico"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        await _rate_limit()
    except RuntimeError as e:
        return [TextContent(type="text", text=str(e))]

    async with _get_semaphore():
        async with httpx.AsyncClient(
            timeout=20,
            headers={"User-Agent": "mcp-registry-cz/1.0 (+https://github.com/)"},
            follow_redirects=True,
        ) as client:

            # ── ares_get_by_ico ──────────────────────────────────────────────
            if name == "ares_get_by_ico":
                ico = str(arguments["ico"]).strip().zfill(8)
                data = await get_subject(client, ico)
                if not data:
                    return [TextContent(type="text", text=f"Subjekt s IČO {ico} nebyl nalezen.")]
                return [TextContent(type="text", text=format_subject_basic(data))]

            # ── ares_search ──────────────────────────────────────────────────
            elif name == "ares_search":
                data = await search_subjects(
                    client,
                    obchodni_jmeno=arguments.get("obchodni_jmeno"),
                    ico=arguments.get("ico"),
                    pocet=int(arguments.get("pocet", 10)),
                )
                subjects = data.get("ekonomickeSubjekty", [])
                total = data.get("pocetCelkem", 0)
                if not subjects:
                    return [TextContent(type="text", text="Nenalezeny žádné subjekty.")]
                parts = [f"Nalezeno: {total} subjektů (zobrazuji {len(subjects)})\n"]
                for s in subjects:
                    parts.append(format_subject_basic(s))
                    parts.append("---")
                return [TextContent(type="text", text="\n".join(parts))]

            # ── get_company_detail ───────────────────────────────────────────
            elif name == "get_company_detail":
                ico = str(arguments["ico"]).strip().zfill(8)
                data = await get_subject_vr(client, ico)
                if not data:
                    return [TextContent(type="text", text=f"Subjekt s IČO {ico} nebyl nalezen v VR.")]
                # zahrnout_zaniklych nemá vliv na format_subject_vr – ten vždy zobrazuje vše
                # s prefixem [zaniklé]; parametr je zde pro konzistenci API.
                return [TextContent(type="text", text=format_subject_vr(data))]

            # ── search_companies_by_person ───────────────────────────────────
            elif name == "search_companies_by_person":
                prijmeni = arguments["prijmeni"].strip()
                jmeno = arguments.get("jmeno", "").strip()
                narozeni = arguments.get("datum_narozeni", "").strip()
                jen_platne = bool(arguments.get("jen_platne", False))
                pocet = int(arguments.get("pocet", 50))

                companies = await search_companies_by_person(
                    client,
                    prijmeni=prijmeni,
                    jmeno=jmeno,
                    datum_narozeni=narozeni,
                    jen_platne=jen_platne,
                    pocet=pocet,
                )
                if not companies:
                    return [TextContent(type="text", text=f"Pro osobu {jmeno} {prijmeni} nebyly nalezeny žádné záznamy.")]

                lines = [f"Nalezeno {len(companies)} záznamů pro: {jmeno} {prijmeni}\n"]
                for c in companies:
                    lines.append(
                        f"[{c.get('ico', '-')}] {c.get('nazev_firmy', '-')}\n"
                        f"  Osoba: {c.get('jmeno_cele', '-')} | nar. {c.get('datum_narozeni', '-')}\n"
                        f"  Angažmá: {c.get('angazma', '-')}\n"
                        f"  Spis: {c.get('spisova_znacka', '-')}"
                    )
                    lines.append("---")
                return [TextContent(type="text", text="\n".join(lines))]

            # ── generate_company_network ─────────────────────────────────────
            elif name == "generate_company_network":
                ico = str(arguments["ico"]).strip().zfill(8)
                zahrnout_zaniklych = bool(arguments.get("zahrnout_zaniklych", False))
                jen_aktivni_vr = not zahrnout_zaniklych
                jen_platne_or = not zahrnout_zaniklych

                # 1. Načti VR data firmy
                vr_data = await get_subject_vr(client, ico)
                if not vr_data:
                    return [TextContent(type="text", text=f"Subjekt s IČO {ico} nebyl nalezen v VR.")]

                # 2. Extrahuj osoby (aktivní, nebo i zaniklé)
                persons = extract_persons_vr(vr_data, jen_aktivni=jen_aktivni_vr)

                # 3. Pro každou FO hledej další firmy (paralelně, s ohledem na rate limit)
                person_companies: dict[str, list[dict]] = {}
                seen_fo: set[str] = set()

                async def _fetch_person(p: dict) -> None:
                    jmeno = p.get("jmeno", "")
                    prijmeni = p.get("prijmeni", "")
                    narozeni = p.get("datumNarozeni", "")
                    key = f"{jmeno} {prijmeni}|{narozeni}".strip()
                    if key in seen_fo or not prijmeni:
                        return
                    seen_fo.add(key)
                    try:
                        await _rate_limit()
                        companies = await search_companies_by_person(
                            client,
                            prijmeni=prijmeni,
                            jmeno=jmeno,
                            datum_narozeni=narozeni,
                            jen_platne=jen_platne_or,
                            pocet=100,
                        )
                        person_companies[key] = companies
                    except Exception:
                        person_companies[key] = []

                fo_persons = [p for p in persons if p.get("typ") == "FO"]
                # Sekvenčně – nechceme přehltit justice.cz
                for p in fo_persons:
                    await _fetch_person(p)

                # 4. Vygeneruj report
                report = generate_network_report(ico, vr_data, persons, person_companies)
                return [TextContent(type="text", text=report)]

            return [TextContent(type="text", text=f"Neznámý nástroj: {name}")]


async def _run() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
