"""ARES API client – základní a VR data."""
from __future__ import annotations

import httpx

ARES_BASE = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest"

# Kódy právní formy (nejčastější)
_LEGAL_FORMS = {
    "101": "fyzická osoba",
    "112": "společnost s ručením omezeným",
    "121": "akciová společnost",
    "141": "obecně prospěšná společnost",
    "161": "spolek",
    "301": "státní podnik",
    "311": "státní příspěvková organizace",
    "325": "příspěvková organizace",
    "331": "veřejná obchodní společnost",
    "332": "komanditní společnost",
    "421": "evropská akciová společnost",
    "422": "evropská společnost s r.o.",
    "501": "družstvo",
    "601": "nadace",
    "641": "nadační fond",
    "706": "spolek",
    "721": "evidovaná právnická osoba",
    "745": "evidovaná právnická osoba",
    "801": "organizační složka státu",
}


async def get_subject(client: httpx.AsyncClient, ico: str) -> dict:
    r = await client.get(f"{ARES_BASE}/ekonomicke-subjekty/{ico.zfill(8)}")
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return r.json()


async def get_subject_vr(client: httpx.AsyncClient, ico: str) -> dict:
    r = await client.get(f"{ARES_BASE}/ekonomicke-subjekty-vr/{ico.zfill(8)}")
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return r.json()


async def search_subjects(
    client: httpx.AsyncClient,
    obchodni_jmeno: str | None = None,
    ico: str | None = None,
    pocet: int = 10,
) -> dict:
    body: dict = {"pocet": min(pocet, 100)}
    if obchodni_jmeno:
        body["obchodniJmeno"] = obchodni_jmeno
    if ico:
        body["ico"] = ico.strip()
    r = await client.post(
        f"{ARES_BASE}/ekonomicke-subjekty/vyhledat",
        json=body,
        headers={"Content-Type": "application/json"},
    )
    r.raise_for_status()
    return r.json()


# ── helpers ──────────────────────────────────────────────────────────────────

def _is_active(record: dict) -> bool:
    """Záznam bez datumVymazu nebo s prázdným datumVymazu je aktivní."""
    dv = record.get("datumVymazu")
    return not dv


def _capital_str(zaznam: dict) -> str:
    zk_list = zaznam.get("zakladniKapital", [])
    if not zk_list:
        return ""
    zk = zk_list[0].get("vklad", {})
    hodnota = zk.get("hodnota", "").replace(";", ".").replace(",", ".")
    return f"{hodnota} Kč" if hodnota else ""


def _sidlo_str(zaznam: dict) -> str:
    for adr in zaznam.get("adresy", []):
        if adr.get("typAdresy") == "SIDLO" and _is_active(adr):
            return adr.get("adresa", {}).get("textovaAdresa", "-")
    # Fallback: first address
    adresy = zaznam.get("adresy", [])
    if adresy:
        return adresy[-1].get("adresa", {}).get("textovaAdresa", "-")
    return "-"


def _pf_str(zaznam: dict) -> str:
    pf_list = zaznam.get("pravniForma", [])
    if not pf_list:
        return "-"
    kod = str(pf_list[0].get("hodnota", "-"))
    return _LEGAL_FORMS.get(kod, f"kód {kod}")


def _nazev_str(zaznam: dict) -> str:
    names = zaznam.get("obchodniJmeno", [])
    if not names:
        return "-"
    # Prefer active (no datumVymazu)
    for n in reversed(names):
        if _is_active(n):
            return n.get("hodnota", "-")
    return names[-1].get("hodnota", "-")


def _person_name(fo: dict) -> str:
    parts = [
        fo.get("titulPredJmenem", ""),
        fo.get("jmeno", ""),
        fo.get("prijmeni", ""),
        fo.get("titulZaJmenem", ""),
    ]
    return " ".join(p for p in parts if p).strip()


def _format_clen(clen: dict) -> str:
    fo = clen.get("fyzickaOsoba")
    po = clen.get("pravnickaOsoba")
    funkce = (clen.get("clenstvi") or {}).get("funkce", {}).get("nazev", "")
    nazev_angazma = clen.get("nazevAngazma", "")
    role = funkce or nazev_angazma

    if fo:
        jmeno = _person_name(fo)
        narozeni = fo.get("datumNarozeni", "")
        adresa_text = fo.get("adresa", {}).get("textovaAdresa", "")
        parts = [jmeno]
        if narozeni:
            parts.append(f"nar. {narozeni}")
        if adresa_text:
            parts.append(adresa_text)
        return f"  [{role}] {', '.join(parts)}" if role else f"  {', '.join(parts)}"
    elif po:
        ico_po = str(po.get("ico", "-"))
        nazev_po = po.get("obchodniJmeno", "-")
        return f"  [{role}] {nazev_po} (IČO: {ico_po})"
    return ""


# ── formatters ───────────────────────────────────────────────────────────────

def format_subject_basic(s: dict) -> str:
    sidlo = s.get("sidlo", {})
    reg = s.get("seznamRegistraci", {})
    aktivni = reg.get("stavZdrojeRos") == "AKTIVNI"
    lines = [
        f"IČO: {s.get('ico', '-')}",
        f"Název: {s.get('obchodniJmeno', '-')}",
        f"DIČ: {s.get('dic', '-')}",
        f"Sídlo: {sidlo.get('textovaAdresa', '-')}",
        f"Právní forma: {s.get('pravniForma', '-')}",
        f"Datum vzniku: {s.get('datumVzniku', '-')}",
        f"Stav (ROS): {'AKTIVNÍ' if aktivni else reg.get('stavZdrojeRos', '-')}",
        f"Primární zdroj: {s.get('primarniZdroj', '-')}",
    ]
    nace = s.get("czNace2008") or s.get("czNace", [])
    if nace:
        lines.append(f"CZ-NACE: {', '.join(nace)}")
    return "\n".join(lines)


def format_subject_vr(s: dict) -> str:
    """Formátuje detailní výpis z VR."""
    zaznamy = s.get("zaznamy", [])
    if not zaznamy:
        return format_subject_basic(s)

    zaznam = zaznamy[0]
    ico = s.get("icoId", "-")
    nazev = _nazev_str(zaznam)
    sidlo = _sidlo_str(zaznam)
    pf = _pf_str(zaznam)
    vznik = zaznam.get("datumZapisu", "-")
    stav = zaznam.get("stavSubjektu", "-")
    kapital = _capital_str(zaznam)

    spz_list = zaznam.get("spisovaZnacka", [])
    spz = ""
    if spz_list:
        s0 = spz_list[0]
        soud = s0.get("soud", "")
        spz = f"{s0.get('oddil', '')} {s0.get('vlozka', '')} vedená u {soud}"

    lines = [
        f"IČO: {ico}",
        f"Název: {nazev}",
        f"Sídlo: {sidlo}",
        f"Právní forma: {pf}",
        f"Datum zápisu: {vznik}",
        f"Stav: {stav}",
    ]
    if kapital:
        lines.append(f"Základní kapitál: {kapital}")
    if spz.strip():
        lines.append(f"Spisová značka: {spz.strip()}")

    # Statutární orgány
    for organ in zaznam.get("statutarniOrgany", []):
        nazev_organu = organ.get("nazevOrganu") or organ.get("typOrganu", "Statutární orgán")
        lines.append(f"\n{nazev_organu.upper()}:")
        for clen in organ.get("clenoveOrganu", []):
            line = _format_clen(clen)
            if line:
                active = "  " if _is_active(clen) else "  [zaniklé] "
                lines.append(active.rstrip() + line.lstrip())

    # Ostatní orgány
    for organ in zaznam.get("ostatniOrgany", []):
        nazev_organu = organ.get("nazevOrganu") or organ.get("typOrganu", "Orgán")
        lines.append(f"\n{nazev_organu.upper()}:")
        for clen in organ.get("clenoveOrganu", []):
            line = _format_clen(clen)
            if line:
                lines.append(line)

    # Společníci
    for sp_group in zaznam.get("spolecnici", []):
        lines.append("\nSPOLEČNÍCI:")
        for sp in sp_group.get("spolecnik", []):
            if not _is_active(sp):
                continue
            osoba = sp.get("osoba", {})
            fo = osoba.get("fyzickaOsoba")
            po = osoba.get("pravnickaOsoba")
            podily = sp.get("podil", [])
            podil_str = ""
            if podily:
                p = podily[0]
                vklad = p.get("vklad", {}).get("hodnota", "").replace(";", ".")
                vel = p.get("velikostPodilu", {}).get("hodnota", "")
                if vklad:
                    podil_str = f" | vklad: {vklad} Kč, podíl: {vel}%"
            if fo:
                lines.append(f"  {_person_name(fo)}{podil_str}")
            elif po:
                lines.append(f"  {po.get('obchodniJmeno', '-')} (IČO: {po.get('ico', '-')}){podil_str}")

    # Akcionáři (aktivní)
    for ak_group in zaznam.get("akcionari", []):
        if not _is_active(ak_group):
            continue
        nazev_organu = ak_group.get("nazevOrganu", "Akcionáři")
        lines.append(f"\n{nazev_organu.upper()}:")
        for clen in ak_group.get("clenoveOrganu", []):
            if _is_active(clen):
                line = _format_clen(clen)
                if line:
                    lines.append(line)

    return "\n".join(lines)


def extract_persons_vr(s: dict) -> list[dict]:
    """Vrátí seznam osob z VR záznamu pro další analýzu."""
    persons: list[dict] = []
    zaznamy = s.get("zaznamy", [])
    if not zaznamy:
        return persons

    zaznam = zaznamy[0]
    ico_firmy = s.get("icoId", "")
    nazev_firmy = _nazev_str(zaznam)

    def _add_clen(clen: dict, role: str) -> None:
        if not _is_active(clen):
            return
        fo = clen.get("fyzickaOsoba")
        po = clen.get("pravnickaOsoba")
        if fo:
            persons.append({
                "typ": "FO",
                "jmeno": fo.get("jmeno", ""),
                "prijmeni": fo.get("prijmeni", ""),
                "datumNarozeni": fo.get("datumNarozeni", ""),
                "role": role,
                "ico_firmy": ico_firmy,
                "nazev_firmy": nazev_firmy,
            })
        elif po:
            persons.append({
                "typ": "PO",
                "nazev": po.get("obchodniJmeno", "-"),
                "ico": str(po.get("ico", "")),
                "role": role,
                "ico_firmy": ico_firmy,
                "nazev_firmy": nazev_firmy,
            })

    seen_fo: set[str] = set()
    seen_po: set[str] = set()

    def _add_dedup(clen: dict, role: str) -> None:
        if not _is_active(clen):
            return
        fo = clen.get("fyzickaOsoba")
        po = clen.get("pravnickaOsoba")
        if fo:
            key = f"{fo.get('jmeno','')}|{fo.get('prijmeni','')}|{fo.get('datumNarozeni','')}"
            if key in seen_fo:
                return
            seen_fo.add(key)
            persons.append({
                "typ": "FO",
                "jmeno": fo.get("jmeno", ""),
                "prijmeni": fo.get("prijmeni", ""),
                "datumNarozeni": fo.get("datumNarozeni", ""),
                "role": role,
                "ico_firmy": ico_firmy,
                "nazev_firmy": nazev_firmy,
            })
        elif po:
            ico_po = str(po.get("ico", ""))
            key = ico_po or po.get("obchodniJmeno", "")
            if key and key in seen_po:
                return
            if key:
                seen_po.add(key)
            persons.append({
                "typ": "PO",
                "nazev": po.get("obchodniJmeno", "-"),
                "ico": ico_po,
                "role": role,
                "ico_firmy": ico_firmy,
                "nazev_firmy": nazev_firmy,
            })

    for organ in zaznam.get("statutarniOrgany", []):
        role = organ.get("nazevOrganu") or organ.get("typOrganu", "statutární orgán")
        for clen in organ.get("clenoveOrganu", []):
            _add_dedup(clen, role)

    for organ in zaznam.get("ostatniOrgany", []):
        role = organ.get("nazevOrganu") or organ.get("typOrganu", "orgán")
        for clen in organ.get("clenoveOrganu", []):
            _add_dedup(clen, role)

    for sp_group in zaznam.get("spolecnici", []):
        for sp in sp_group.get("spolecnik", []):
            if _is_active(sp):
                _add_dedup(sp.get("osoba", {}), "společník")

    for ak_group in zaznam.get("akcionari", []):
        if _is_active(ak_group):
            for clen in ak_group.get("clenoveOrganu", []):
                _add_dedup(clen, "akcionář")

    return persons
