"""Drug identity for the brief and the CPF: structure-derived values (RDKit) and the PubChem record (plan §6 B).

MS-01 §2.2 cross-checks identity with RDKit: the molecular weight computed from the structure against the stated one,
and the halogen counts PK-Sim needs for its effective molecular weight (`phys.halogens.*`). PubChem is reached over
its public PUG REST API; the answer is stored as a retrieved-record document so every value taken from it is quoted
from exactly what PubChem returned. The HTTP call is injectable (a test transport, or None when the host has no
outbound access: the build container blocks PubChem; the server must allow it, decision D-17).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

PUBCHEM_PROPERTIES = "MolecularFormula,MolecularWeight,CanonicalSMILES,IsomericSMILES,InChIKey,IUPACName"
PUBCHEM_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{name}/property/{props}/JSON"
HALOGENS = {"F": 9, "Cl": 17, "Br": 35, "I": 53}


@dataclass(frozen=True)
class StructureIdentity:
    smiles: str
    formula: str
    mw: float
    inchikey: str
    halogens: dict[str, int]
    # T25: a salt's structure ("CN(C)C(=N)N=C(N)N.Cl") is read as its parent, the largest fragment: formula, mw and
    # halogens are the free base's (PK-Sim's compound); the whole structure's MW and the fragments left out are kept
    salt_mw: float | None = None
    counterions: tuple[str, ...] = ()
    # more than one fragment left once the known counterions are removed (a pamoate): which is the drug is not guessed
    ambiguous: bool = False


# the acids and counterions a salt or hydrate adds to its base, by the mass it adds (g/mol, average atomic weights): an MW
# stated as the base's that is the structure's plus one of these is the salt's (T25)
COUNTERIONS: dict[str, float] = {
    "hydrochloride (HCl)": 36.461, "hydrobromide (HBr)": 80.912, "sulfate (H2SO4)": 98.079, "phosphate (H3PO4)": 97.995,
    "mesylate (CH3SO3H)": 96.106, "besylate (C6H5SO3H)": 158.17, "tosylate (C7H8O3S)": 172.20, "maleate (C4H4O4)": 116.07,
    "succinate (C4H6O4)": 118.09, "acetate (C2H4O2)": 60.052, "tartrate (C4H6O6)": 150.09, "citrate (C6H8O7)": 192.12,
    "hydrate (H2O)": 18.015, "sodium (Na - H)": 21.982, "potassium (K - H)": 38.090,
}


def salt_of(stated: float, base: float, *, rel_tol: float = 0.002) -> str | None:
    """The counterion that makes `stated` the salt of a base of MW `base` (one or two of it, as in a dihydrochloride),
    or None."""
    for name, mass in COUNTERIONS.items():
        for k in (1, 2):
            if mw_agrees(stated, base + k * mass, rel_tol=rel_tol):
                return name if k == 1 else f"di-{name}"
    return None


# a salt weighs more than its base, within reason (a dihydrochloride hydrate, a mesylate of a small base): a salt/base
# ratio outside these is no salt and its base (T25's dose card reads an "equivalent to" amount by it)
SALT_PER_BASE = (1.0, 5.0)
_SALT_FILLER = frozenset({"as", "the", "salt", "form", "of", "and", "anhydrous"})


def counterions_named(salt: str) -> tuple[tuple[str, int], ...] | None:
    """The counterions (`COUNTERIONS` keys) a salt form's words state, each with how many ("dihydrochloride", "2HCl":
    2): "HCl", "as HCl", "hydrochloride", "hydrochloride monohydrate". None when any word is not read here: a count
    ("hemihydrate", "sesquihydrate"), a counterion not listed (a pamoate), the drug's name. The base's molecular weight
    is then not computed, never guessed (T14)."""
    names = {key.split(" (", 1)[0].lower(): key for key in COUNTERIONS}
    formulas = {key.split("(", 1)[1].rstrip(")"): key for key in COUNTERIONS if " " not in key.split("(", 1)[1]}
    if re.search(r"[/:.,]\s*\d|\d\s*[/:.,]", salt):
        return None                                  # "1/2 H2O", "sulfate (2:1)", "0.5 H2O": a ratio not read here
    found: dict[str, int] = {}
    pending: int | None = None                       # "2 HCl": a count written before the formula
    for word in re.findall(r"[A-Za-z0-9]+", salt):
        if word.isdigit():
            if pending is not None:
                return None
            pending = int(word)
            continue
        if (m := re.fullmatch(r"(\d*)([A-Z][A-Za-z0-9]*)", word)) and m.group(2) in formulas:
            if m.group(1) and pending is not None:
                return None
            key, count = formulas[m.group(2)], int(m.group(1) or pending or 1)
        elif (name := next((n for n in names if word.lower().endswith(n)), None)) is not None:
            prefix = word.lower()[: -len(name)]
            if prefix not in ("", "mono", "di") or (prefix and pending is not None):
                return None
            key, count = names[name], 2 if prefix == "di" else pending or 1
        elif word.lower() in _SALT_FILLER and pending is None:
            continue
        else:
            return None                              # a word not read here (a pamoate, a drug's name): not guessed
        if count not in (1, 2):
            return None
        if found.get(key, count) != count:
            return None                              # named twice with two counts: not read here
        found[key] = count
        pending = None
    if pending is not None:
        return None                                  # a count after the last counterion ("HCl 2")
    return tuple(sorted(found.items())) or None


def base_of(salt_mw: float, salt: str) -> tuple[float, str] | None:
    """The free base's molecular weight from the salt's and the salt's name (`salt_of`'s inverse), with the arithmetic
    in words ("165.62 − 36.461 (hydrochloride (HCl))"); None when the counterions are not known or the base left is not
    the salt's base (`SALT_PER_BASE`)."""
    named = counterions_named(salt)
    if not named:
        return None
    base = salt_mw - sum(k * COUNTERIONS[key] for key, k in named)
    if base <= 0 or not SALT_PER_BASE[0] < salt_mw / base <= SALT_PER_BASE[1]:
        return None
    return base, f"{salt_mw:g} − " + " − ".join(f"{k} × " * (k > 1) + f"{COUNTERIONS[key]:g} ({key})" for key, k in named)


def salt_mw_of(base_mw: float, salt: str) -> float | None:
    """The salt's molecular weight from the base's and the salt's name; None when the counterions are not known."""
    named = counterions_named(salt)
    return base_mw + sum(k * COUNTERIONS[key] for key, k in named) if named else None


def to_base(amount: float, *, mw_base: float, mw_salt: float) -> float | None:
    """An amount of the salt as the free base's: amount × MW(base) / MW(salt) (T25's dose rule); None when the two
    molecular weights cannot be a salt and its base (the salt not heavier, or beyond `SALT_PER_BASE`).

    T85: the one place the salt rule is written. The dose card (`dataroom.dosecard`), the slot agents' molecular weight
    and dose (`modeler_agents.slots.compound`) and every amount converted by the card's pair go through it, so the room
    and the slots cannot work out two different free-base doses from the same facts."""
    if mw_base <= 0 or not SALT_PER_BASE[0] < mw_salt / mw_base <= SALT_PER_BASE[1]:
        return None
    return amount * mw_base / mw_salt


def to_salt(amount: float, *, mw_base: float, mw_salt: float) -> float | None:
    """An amount of the free base as the salt's: `to_base`'s inverse (its factor, not a second formula); None when
    `to_base` gives none."""
    per = to_base(1.0, mw_base=mw_base, mw_salt=mw_salt)
    return None if per is None else amount / per


class IdentityError(ValueError):
    pass


def from_smiles(smiles: str) -> StructureIdentity:
    """Formula, average molecular weight, InChIKey and halogen counts from a SMILES string (RDKit)."""
    from rdkit import Chem, RDLogger
    from rdkit.Chem import Descriptors, rdMolDescriptors
    from rdkit.Chem.MolStandardize import rdMolStandardize

    RDLogger.DisableLog("rdApp.*")
    whole = Chem.MolFromSmiles(smiles)
    if whole is None:
        raise IdentityError(f"not a valid SMILES: {smiles!r}")
    # the parent: RDKit's salt list removes the known counterions and water; the largest fragment left, neutralised (a
    # sodium salt's carboxylate is the free acid's -COOH), is PK-Sim's compound
    pieces = Chem.GetMolFrags(whole, asMols=True)
    kept = Chem.GetMolFrags(rdMolStandardize.FragmentRemover().remove(whole), asMols=True) or pieces
    largest = max(kept, key=lambda m: (m.GetNumHeavyAtoms(), Descriptors.MolWt(m)))
    mol = rdMolStandardize.Uncharger().uncharge(largest)
    counts = {symbol: 0 for symbol in HALOGENS}
    for atom in mol.GetAtoms():
        if atom.GetSymbol() in counts:
            counts[atom.GetSymbol()] += 1
    parent = Chem.MolToSmiles(largest)
    return StructureIdentity(smiles=smiles, formula=rdMolDescriptors.CalcMolFormula(mol), mw=round(Descriptors.MolWt(mol), 4),
                             inchikey=Chem.MolToInchiKey(mol), halogens=counts,
                             salt_mw=round(Descriptors.MolWt(whole), 4) if len(pieces) > 1 else None,
                             counterions=tuple(c for c in (Chem.MolToSmiles(m) for m in pieces) if c != parent),
                             ambiguous=len(kept) > 1)


def mw_agrees(stated: float, computed: float, *, rel_tol: float = 0.002) -> bool:
    """Stated and structure-derived molecular weights agree within 0.2 % (rounding in papers, not a salt form)."""
    return abs(stated - computed) <= rel_tol * computed


@dataclass(frozen=True)
class PubChemRecord:
    query: str
    text: str            # the response body exactly as returned (stored as the retrieved-record document)
    cid: int
    formula: str
    mw: float
    smiles: str
    inchikey: str
    iupac_name: str


def fetch_pubchem(name: str, *, transport: httpx.BaseTransport | None = None, timeout_s: float = 30.0) -> PubChemRecord:
    url = PUBCHEM_URL.format(name=quote(name.strip()), props=PUBCHEM_PROPERTIES)
    try:
        with httpx.Client(timeout=timeout_s, transport=transport) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        raise IdentityError(f"PubChem is not reachable from this host ({type(exc).__name__}); enter the structure by hand "
                            "or allow outbound access to pubchem.ncbi.nlm.nih.gov") from exc
    if response.status_code == 404:
        raise IdentityError(f"PubChem has no compound named {name!r}")
    if response.status_code != 200:
        raise IdentityError(f"PubChem answered HTTP {response.status_code}")
    text = response.text
    try:
        props = json.loads(text)["PropertyTable"]["Properties"][0]
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise IdentityError("PubChem's answer did not contain a property table") from exc
    smiles = props.get("IsomericSMILES") or props.get("CanonicalSMILES") or props.get("SMILES") or ""
    return PubChemRecord(query=name, text=text, cid=int(props["CID"]), formula=str(props.get("MolecularFormula", "")),
                         mw=float(props.get("MolecularWeight", 0) or 0), smiles=str(smiles), inchikey=str(props.get("InChIKey", "")),
                         iupac_name=str(props.get("IUPACName", "")))
