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
| `get_company_detail` | Detailní VR výpis: orgány, společníci, kapitál |
| `search_companies_by_person` | Firmy, ve kterých osoba figuruje (OR justice.cz) |
| `generate_company_network` | **Celý analytický pipeline** – MD report + Mermaid graf vazeb |

---

## Instalace

```bash
cd mcp-registry-cz
pip install -e .
```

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

## Příklad výstupu `generate_company_network`

```
# Analytická karta: Alza.cz a.s.

> Vygenerováno: 29. 4. 2026
> Zdroj dat: ARES (VR), or.justice.cz

## Základní identifikace

| Atribut | Hodnota |
|---------|---------|
| IČO | `27082440` |
| Název | Alza.cz a.s. |
| Sídlo | Jankovcova 1522/53, Praha 7 |
| ...

## Fyzické osoby v angažmá
...

## Graf vazeb
```mermaid
graph LR
    F_27082440["Alza.cz a.s.<br/>IČO: 27082440"]
    P_Ales_Zavoral(("Aleš Zavoral<br/>nar. 1976-10-24"))
    ...
```
```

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
