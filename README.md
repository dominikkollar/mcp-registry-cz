# mcp-registry-cz

MCP server pro analytické dotazy do českých veřejných registrů.

**Zdroje dat:**
- **ARES** – Administrativní registr ekonomických subjektů (základní data + Veřejný rejstřík)
- **or.justice.cz** – Obchodní rejstřík (reverse lookup: osoba → firmy)

**Inspirace:** [rejstrik-firem.kurzy.cz](https://rejstrik-firem.kurzy.cz) – grafické znázornění vazeb mezi subjekty

---

## Funkce

| Nástroj | Popis |
|---------|-------|
| `ares_get_by_ico` | Základní info o firmě z ARES |
| `ares_search` | Vyhledání firem podle jména nebo IČO |
| `get_company_detail` | Detailní VR výpis: orgány, společníci, kapitál (vč. historických) |
| `search_companies_by_person` | Firmy, ve kterých osoba figuruje (OR justice.cz) |
| `generate_company_network` | **Celý analytický pipeline** – MD report + Mermaid graf vazeb |

---

## Instalace

```bash
cd mcp-registry-cz
pip install -e .
```

Závislosti: `mcp`, `httpx`, `beautifulsoup4`, `lxml`

## Konfigurace v Claude Desktop

`claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "registry-cz": {
      "command": "registry-mcp"
    }
  }
}
```

---

## Parametr `zahrnout_zaniklych`

Nástroje `get_company_detail` a `generate_company_network` podporují parametr **`zahrnout_zaniklych`** (bool, výchozí `false`).

| Hodnota | Chování |
|---------|---------|
| `false` (výchozí) | Pouze aktivní záznamy – aktuální jednatelé, platní společníci |
| `true` | Přidá zaniklé záznamy – bývalí jednatelé, historičtí akcionáři, ukončená angažmá |

Při `zahrnout_zaniklych=true`:
- VR záznamy bez `datumVymazu` i s ním jsou zahrnuty do analýzy
- or.justice.cz vyhledávání nezafiltruje ukončená angažmá
- Tabulky osob obsahují sloupec **Stav** (aktivní / zaniklé)
- Mermaid graf: zaniklé uzly jsou **šedé s přerušovanou hranou** (`-.->`)

---

## Příklad výstupu `generate_company_network`

```markdown
# Analytická karta: Alza.cz a.s.

> Vygenerováno: 29. 4. 2026
> Zdroj dat: ARES (VR), or.justice.cz

## Základní identifikace

| Atribut | Hodnota |
|---------|---------|
| IČO | `27082440` |
| Název | Alza.cz a.s. |
| Sídlo | Jankovcova 1522/53, Praha 7 |
| Právní forma | a.s. |
| Datum vzniku | 2003-08-26 |

## Fyzické osoby v angažmá

| Jméno | Datum nar. | Role | Stav |
|-------|-----------|------|------|
| ALEŠ ZAVORAL | 1976-10-24 | Statutární orgán | aktivní |
| Josef Zavoral | 1948-03-15 | Statutární orgán | zaniklé |

## Graf vazeb
```mermaid
graph LR
    F_27082440["Alza.cz a.s.<br/>IČO: 27082440"]
    P_ALE__ZAVORAL(("ALEŠ ZAVORAL<br/>nar. 1976-10-24"))
    F_27082440 -->|"Statutární orgán"| P_ALE__ZAVORAL
    P_Josef_Zavoral(("Josef Zavoral<br/>nar. 1948-03-15<br/>(zaniklé)"))
    style P_Josef_Zavoral fill:#c0c0c0,stroke-dasharray:4
    F_27082440 -.->|"Statutární orgán"| P_Josef_Zavoral
```
```

---

## Barevné kódování grafu

| Barva | Styl | Typ uzlu |
|-------|------|----------|
| Modrá | plná hrana | Výchozí firma (subjekt analýzy) |
| Oranžová | plná hrana | Fyzická osoba – aktivní angažmá |
| Zelená | plná hrana | Právnická osoba v angažmá (aktivní) |
| Fialová | plná hrana | Další firma nalezená přes osobu |
| Šedá | přerušovaná hrana `-.->` | Zaniklé angažmá (historické) |

---

## Architektura

```
src/registry_mcp/
├── server.py    # MCP server, tool routing, rate limiting
├── ares.py      # ARES REST API klient + formátovací funkce
├── justice.py   # or.justice.cz HTML scraper (BeautifulSoup)
└── report.py    # Generátor MD reportu + Mermaid grafu
```

## Omezení

- **or.justice.cz** nemá veřejné API – server parsuje HTML. Při změně struktury portálu může být nutná úprava parseru.
- Rate limit: 100 req/min (kombinace ARES + justice.cz).
- Reverse lookup fyzických osob prohledává pouze obchodní rejstřík; ARES přímé vyhledávání podle osoby nepodporuje.
- Při `zahrnout_zaniklych=true` může být výsledný počet osob výrazně vyšší a analýza trvá déle.
