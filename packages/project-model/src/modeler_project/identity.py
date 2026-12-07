"""Drug identity for the brief and the CPF: structure-derived values (RDKit) and the PubChem record (plan §6 B).

MS-01 §2.2 cross-checks identity with RDKit: the molecular weight computed from the structure against the stated one,
and the halogen counts PK-Sim needs for its effective molecular weight (`phys.halogens.*`). PubChem is reached over
its public PUG REST API; the answer is stored as a retrieved-record document so every value taken from it is quoted
from exactly what PubChem returned. The HTTP call is injectable (a test transport, or None when the host has no
outbound access: the build container blocks PubChem; the server must allow it, decision D-17).
"""

from __future__ import annotations

import json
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
