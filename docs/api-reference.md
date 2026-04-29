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
- Statutární orgán (členové, funkce, datum vzniku/zániku)
- Dozorčí / správní rada
- Společníci s výší vkladu a podílem
- Akcionáři
- Základní kapitál

Záznamy se značkou `[zaniklé]` jsou historické – osoba nebo vazba již není aktivní.

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `ico` | string | IČO firmy |
| `zahrnout_zaniklych` | boolean? | Zobrazit i zaniklé záznamy (výchozí false) |

> **Poznámka:** `format_subject_vr` vždy zobrazuje celou historii VR s prefixem `[zaniklé]`. Parametr `zahrnout_zaniklych` ovlivňuje pouze to, které osoby vstupují do dalšího zpracování (reverse lookup, graf).

---

### `search_companies_by_person`
Reverse lookup: osoba → firmy přes or.justice.cz.

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `prijmeni` | string | Příjmení (povinné) |
| `jmeno` | string? | Jméno |
| `datum_narozeni` | string? | DD.MM.RRRR nebo RRRR-MM-DD (zpřesňuje výsledky) |
| `jen_platne` | boolean? | `true` = pouze aktivní angažmá; `false` = i zaniklá (výchozí false) |
| `pocet` | integer? | Max. výsledků (výchozí 50, max 500) |

**Výstup:** Výpis nalezených firem s IČO, angažmá, spisovou značkou a datem zániku angažmá (je-li k dispozici).

---

### `generate_company_network`
Hlavní analytický nástroj – celý pipeline na jedno volání.

**Pipeline:**
1. Načte VR data firmy (ARES)
2. Extrahuje osoby – aktivní, nebo i zaniklé (dle `zahrnout_zaniklych`)
3. Pro každou FO hledá další firmy (or.justice.cz)
4. Vygeneruje MD report

**Report obsahuje:**
- Identifikační tabulku firmy
- Tabulku FO a PO v angažmá se sloupcem **Stav**
- Tabulku souvisejících subjektů (přes osoby)
- **Mermaid graf vazeb** – aktivní uzly plnou hranou, zaniklé šedě s přerušovanou hranou

**Vstup:**
| Parametr | Typ | Popis |
|----------|-----|-------|
| `ico` | string | IČO výchozí firmy |
| `zahrnout_zaniklych` | boolean? | `true` = zahrnout zaniklé osoby z VR a ukončená angažmá z OR (výchozí false) |

**Výstup:** Kompletní Markdown dokument připravený k uložení nebo zobrazení v Obsidian.

**Příklad – pouze aktivní záznamy (výchozí):**
```
generate_company_network(ico="27082440")
→ 8 osob (aktuální představenstvo + dozorčí rada)
```

**Příklad – včetně historických záznamů:**
```
generate_company_network(ico="27082440", zahrnout_zaniklych=true)
→ 25 osob (včetně všech bývalých jednatelů a členů dozorčí rady)
```

---

## Barevné kódování grafu

| Barva | Styl hrany | Typ uzlu |
|-------|-----------|----------|
| Modrá `#1a6fbd` | `-->` | Výchozí firma (subjekt analýzy) |
| Oranžová `#e8a020` | `-->` | Fyzická osoba – aktivní angažmá |
| Zelená `#5a9a2e` | `-->` | Právnická osoba v angažmá (aktivní) |
| Fialová `#7a4a9a` | `-->` | Další firma nalezená přes osobu |
| Šedá `#c0c0c0` | `-.->` | Zaniklé angažmá (historické záznamy) |

---

## Zdroje dat

| Zdroj | URL | Použití |
|-------|-----|---------|
| ARES REST API | `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest` | Základní a VR data |
| OR justice.cz | `https://or.justice.cz/ias/ui` | Reverse lookup osob |
| Veřejný rejstřík MSP | `https://verejnerejstriky.msp.gov.cz` | Alternativní OR portál |

## Datová struktura ARES VR

ARES endpoint `/ekonomicke-subjekty-vr/{ico}` vrací `zaznamy[0]` s klíčovými poli:

| Pole | Typ | Popis |
|------|-----|-------|
| `obchodniJmeno[].hodnota` | string | Název firmy (aktivní = bez `datumVymazu`) |
| `adresy[]` | list | Adresy; `typAdresy=="SIDLO"` bez `datumVymazu` = aktuální sídlo |
| `pravniForma[].hodnota` | string | Kód právní formy (např. `"112"` = s.r.o.) |
| `datumZapisu` | date | Datum zápisu do OR |
| `stavSubjektu` | string | `AKTIVNI` / `ZANIKLÝ` |
| `statutarniOrgany[].clenoveOrganu[]` | list | Členové statutárního orgánu |
| `ostatniOrgany[].clenoveOrganu[]` | list | Dozorčí rada, správní rada apod. |
| `spolecnici[].spolecnik[].osoba` | object | Společníci (FO nebo PO) |
| `akcionari[].clenoveOrganu[]` | list | Akcionáři |

Záznamy bez `datumVymazu` jsou aktivní; s `datumVymazu` jsou historické.
