# API Reference – mcp-registry-cz

## Nástroje

### `ares_get_by_ico`
Základní informace o ekonomickém subjektu z ARES.

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `ico` | string | IČO subjektu (8 číslic, doplní se nulami) |

**Výstup:** Textový přehled – IČO, název, DIČ, sídlo, právní forma, datum vzniku, stav, CZ-NACE.

---

### `ares_search`
Vyhledávání v ARES podle jména nebo IČO.

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `obchodni_jmeno` | string? | Obchodní jméno nebo část |
| `ico` | string? | IČO nebo část |
| `pocet` | integer? | Max. výsledků (výchozí 10, max 100) |

---

### `get_company_detail`
Detailní výpis z Veřejného rejstříku (VR) přes ARES.

Vrací kompletní strukturu:
- Statutární orgán (členové, funkce, datum)
- Dozorčí / správní rada
- Společníci s výší vkladu a podílem
- Akcionáři
- Základní kapitál

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `ico` | string | IČO firmy |

---

### `search_companies_by_person`
Reverse lookup: osoba → firmy přes or.justice.cz.

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `prijmeni` | string | Příjmení (povinné) |
| `jmeno` | string? | Jméno |
| `datum_narozeni` | string? | DD.MM.RRRR nebo RRRR-MM-DD |
| `jen_platne` | boolean? | Pouze aktivní angažmá (výchozí false) |
| `pocet` | integer? | Max. výsledků (výchozí 50) |

**Výstup:** Tabulkový výpis nalezených firem s IČO, angažmá a spisovou značkou.

---

### `generate_company_network`
Hlavní analytický nástroj – celý pipeline na jedno volání.

1. Načte VR data firmy (ARES)
2. Extrahuje všechny osoby (FO i PO)
3. Pro každou FO hledá další firmy (or.justice.cz)
4. Vygeneruje MD report s:
   - Identifikační tabulkou firmy
   - Tabulkou FO a PO v angažmá
   - Tabulkou souvisejících subjektů
   - **Mermaid grafem vazeb** (firma → osoby → další firmy)

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `ico` | string | IČO výchozí firmy |
| `jen_platne_angazma` | boolean? | Pouze aktivní angažmá (výchozí false) |

**Výstup:** Kompletní Markdown dokument připravený k uložení nebo zobrazení.

---

## Barevné kódování grafu

| Barva | Typ uzlu |
|-------|----------|
| Modrá | Výchozí firma (subjekt analýzy) |
| Oranžová | Fyzická osoba |
| Zelená | Právnická osoba v angažmá (jako člen orgánu) |
| Fialová | Další firma nalezená přes osobu |

## Zdroje dat

| Zdroj | URL | Použití |
|-------|-----|---------|
| ARES REST API | `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest` | Základní a VR data |
| OR justice.cz | `https://or.justice.cz/ias/ui` | Reverse lookup osob |
| Veřejný rejstřík MSP | `https://verejnerejstriky.msp.gov.cz` | Alternativní OR portál |
