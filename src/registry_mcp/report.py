"""Generátor informačně-analytického MD reportu se vztahovým grafem (Mermaid)."""
from __future__ import annotations

import re
from datetime import date


def _safe_id(text: str) -> str:
    """Mermaid node ID – pouze alfanumerika a podtržítka."""
    return re.sub(r"[^A-Za-z0-9_]", "_", text)[:40]


def _truncate(text: str, n: int = 35) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def generate_network_report(
    root_ico: str,
    root_data: dict,
    persons: list[dict],
    person_companies: dict[str, list[dict]],
) -> str:
    """
    Vygeneruje MD stránku s analytickým přehledem a Mermaid grafem vazeb.

    root_ico        – IČO výchozí firmy
    root_data       – ARES VR data výchozí firmy
    persons         – seznam osob z extract_persons_vr()
    person_companies – {klíč_osoby: [{"ico", "nazev_firmy", "angazma", ...}, ...]}
    """
    zaznamy = root_data.get("zaznamy", [])
    zaznam = zaznamy[0] if zaznamy else {}

    # Company name: obchodniJmeno[].hodnota
    jmena = zaznam.get("obchodniJmeno", [])
    nazev_root = root_ico
    for n in reversed(jmena):
        if not n.get("datumVymazu"):
            nazev_root = n.get("hodnota", root_ico)
            break
    if not jmena and root_data.get("obchodniJmeno"):
        nazev_root = root_data["obchodniJmeno"]

    # Address: adresy with typAdresy==SIDLO and no datumVymazu
    sidlo = "-"
    for adr in zaznam.get("adresy", []):
        if adr.get("typAdresy") == "SIDLO" and not adr.get("datumVymazu"):
            sidlo = adr.get("adresa", {}).get("textovaAdresa", "-")
            break
    if sidlo == "-" and zaznam.get("adresy"):
        sidlo = zaznam["adresy"][-1].get("adresa", {}).get("textovaAdresa", "-")

    vznik = zaznam.get("datumZapisu", root_data.get("datumVzniku", "-"))

    # Legal form: pravniForma[].hodnota is a code
    _LEGAL_FORMS_SHORT = {
        "112": "s.r.o.", "121": "a.s.", "331": "v.o.s.", "332": "k.s.",
        "501": "družstvo", "601": "nadace", "161": "spolek", "301": "státní podnik",
    }
    pf_list = zaznam.get("pravniForma", [])
    pf_kod = str(pf_list[0].get("hodnota", "")) if pf_list else ""
    pf = _LEGAL_FORMS_SHORT.get(pf_kod, f"kód {pf_kod}" if pf_kod else "-")

    dnes = date.today().strftime("%-d. %-m. %Y")

    lines: list[str] = [
        f"# Analytická karta: {nazev_root}",
        "",
        f"> Vygenerováno: {dnes}  ",
        f"> Zdroj dat: ARES (VR), or.justice.cz",
        "",
        "---",
        "",
        "## Základní identifikace",
        "",
        f"| Atribut | Hodnota |",
        f"|---------|---------|",
        f"| **IČO** | `{root_ico}` |",
        f"| **Název** | {nazev_root} |",
        f"| **Sídlo** | {sidlo} |",
        f"| **Právní forma** | {pf} |",
        f"| **Datum vzniku** | {vznik} |",
        "",
    ]

    # ── Osoby ────────────────────────────────────────────────────────────────
    fo_persons = [p for p in persons if p.get("typ") == "FO"]
    po_persons = [p for p in persons if p.get("typ") == "PO"]

    if fo_persons:
        lines += [
            "## Fyzické osoby v angažmá",
            "",
            "| Jméno | Datum nar. | Role | Stav |",
            "|-------|-----------|------|------|",
        ]
        for p in fo_persons:
            jmeno = f"{p.get('jmeno', '')} {p.get('prijmeni', '')}".strip()
            narozeni = p.get("datumNarozeni", "-")
            role = p.get("role", "-")
            stav = "aktivní" if p.get("aktivni", True) else "zaniklé"
            lines.append(f"| {jmeno} | {narozeni} | {role} | {stav} |")
        lines.append("")

    if po_persons:
        lines += [
            "## Právnické osoby v angažmá",
            "",
            "| Název | IČO | Role | Stav |",
            "|-------|-----|------|------|",
        ]
        for p in po_persons:
            nazev = p.get("nazev", "-")
            ico = p.get("ico", "-")
            role = p.get("role", "-")
            stav = "aktivní" if p.get("aktivni", True) else "zaniklé"
            lines.append(f"| {nazev} | `{ico}` | {role} | {stav} |")
        lines.append("")

    # ── Další firmy nalezených osob ──────────────────────────────────────────
    all_related: list[dict] = []
    for key, companies in person_companies.items():
        for c in companies:
            if c.get("ico") and c.get("ico") != root_ico:
                all_related.append({**c, "_person_key": key})

    if all_related:
        lines += [
            "## Související subjekty (přes osoby)",
            "",
            "| Firma | IČO | Osoba | Angažmá |",
            "|-------|-----|-------|---------|",
        ]
        seen: set[str] = set()
        for c in all_related:
            ico_c = c.get("ico", "-")
            if ico_c in seen:
                continue
            seen.add(ico_c)
            nazev_c = c.get("nazev_firmy", "-")
            person_key = c.get("_person_key", "")
            angazma = c.get("angazma", "-")
            lines.append(f"| {nazev_c} | `{ico_c}` | {person_key} | {angazma} |")
        lines.append("")

    # ── Mermaid graf ─────────────────────────────────────────────────────────
    lines += [
        "## Graf vazeb",
        "",
        "```mermaid",
        "graph LR",
    ]

    root_node = _safe_id(f"F_{root_ico}")
    lines.append(f'    {root_node}["{_truncate(nazev_root)}<br/>IČO: {root_ico}"]')
    lines.append(f'    style {root_node} fill:#1a6fbd,color:#fff,stroke:#0d4a8a')

    person_nodes: dict[str, str] = {}
    company_nodes: dict[str, str] = {}

    for p in fo_persons:
        jmeno = f"{p.get('jmeno', '')} {p.get('prijmeni', '')}".strip()
        narozeni = p.get("datumNarozeni", "")
        aktivni = p.get("aktivni", True)
        key = f"{jmeno}|{narozeni}"
        if key not in person_nodes:
            node_id = _safe_id(f"P_{jmeno}")
            person_nodes[key] = node_id
            label = _truncate(jmeno)
            if narozeni:
                label += f"<br/>nar. {narozeni}"
            if not aktivni:
                label += "<br/>(zaniklé)"
            lines.append(f'    {node_id}(("{label}"))')
            if aktivni:
                lines.append(f'    style {node_id} fill:#e8a020,color:#000,stroke:#b87000')
            else:
                lines.append(f'    style {node_id} fill:#c0c0c0,color:#555,stroke:#909090,stroke-dasharray:4')
        role = p.get("role", "")
        edge = f'    {root_node} -->|"{_truncate(role, 25)}"| {person_nodes[key]}'
        if not aktivni:
            edge = f'    {root_node} -.->|"{_truncate(role, 25)}"| {person_nodes[key]}'
        lines.append(edge)

    for p in po_persons:
        ico_po = p.get("ico", "")
        nazev_po = p.get("nazev", "-")
        aktivni = p.get("aktivni", True)
        if ico_po and ico_po not in company_nodes:
            node_id = _safe_id(f"PO_{ico_po}")
            company_nodes[ico_po] = node_id
            lines.append(f'    {node_id}["{_truncate(nazev_po)}<br/>IČO: {ico_po}"]')
            if aktivni:
                lines.append(f'    style {node_id} fill:#5a9a2e,color:#fff,stroke:#3a6a10')
            else:
                lines.append(f'    style {node_id} fill:#a0c090,color:#333,stroke:#608050,stroke-dasharray:4')
        if ico_po in company_nodes:
            role = p.get("role", "")
            edge = f'    {root_node} -->|"{_truncate(role, 25)}"| {company_nodes[ico_po]}'
            if not aktivni:
                edge = f'    {root_node} -.->|"{_truncate(role, 25)}"| {company_nodes[ico_po]}'
            lines.append(edge)

    # Vazby osoba → další firmy
    for key, companies in person_companies.items():
        p_node = person_nodes.get(key)
        if not p_node:
            continue
        for c in companies:
            ico_c = c.get("ico", "")
            if not ico_c or ico_c == root_ico:
                continue
            if ico_c not in company_nodes:
                node_id = _safe_id(f"F_{ico_c}")
                company_nodes[ico_c] = node_id
                nazev_c = _truncate(c.get("nazev_firmy", ico_c))
                lines.append(f'    {node_id}["{nazev_c}<br/>IČO: {ico_c}"]')
                lines.append(f'    style {node_id} fill:#7a4a9a,color:#fff,stroke:#4a1a6a')
            angazma = _truncate(c.get("angazma", ""), 20)
            lines.append(f'    {p_node} -->|"{angazma}"| {company_nodes[ico_c]}')

    lines.append("```")
    lines.append("")

    # ── Zdroje ───────────────────────────────────────────────────────────────
    lines += [
        "---",
        "",
        "## Zdroje",
        "",
        f"- [ARES – detail subjektu](https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty-vr/{root_ico})",
        f"- [OR.justice.cz – výpis](https://or.justice.cz/ias/ui/rejstrik-firma.vysledky?ico={root_ico}&typ=PLATNY)",
        f"- [Veřejný rejstřík MSP](https://verejnerejstriky.msp.gov.cz/ias/ui/rejstrik-firma.vysledky?ico={root_ico}&typ=PLATNY)",
        "",
    ]

    return "\n".join(lines)
