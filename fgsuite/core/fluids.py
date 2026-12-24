"""Fluid properties (built-in library + project fluids) and the gas-buoyancy rules that follow from them."""
from __future__ import annotations

from dataclasses import dataclass

AIR_MW = 28.96
HEAVY_RD = 1.10  # relative density above which a release is treated as heavier than air
LIGHT_RD = 0.90  # below which it is treated as lighter than air


@dataclass
class FluidProps:
    name: str
    mw: float
    lel_pct: float | None
    idlh_ppm: float | None
    toxic: bool
    ir_detectable: bool
    note: str = ""
    cold_dense: bool = False  # stored as a cold or pressurised liquid: the cloud of a spill is denser than air at first

    @property
    def rel_density(self) -> float:
        return self.mw / AIR_MW

    @property
    def buoyancy(self) -> str:
        """heavy | light | neutral, or "cold": lighter than air when warm, but a liquid release spreads low first."""
        rd = self.rel_density
        if self.cold_dense and rd <= HEAVY_RD:
            return "cold"
        return "heavy" if rd > HEAVY_RD else ("light" if rd < LIGHT_RD else "neutral")


# name: (MW, LEL %v/v, IDLH ppm, toxic, IR-detectable, note)
BUILTIN = {
    "Methane": (16.04, 5.0, None, False, True, ""),
    "Natural gas": (18.5, 4.4, None, False, True, "Typical sales gas"),
    "Ethane": (30.07, 3.0, None, False, True, ""),
    "Ethylene": (28.05, 2.7, None, False, True, ""),
    "Propane": (44.10, 2.1, None, False, True, ""),
    "Propylene": (42.08, 2.0, None, False, True, ""),
    "LPG": (50.0, 1.9, None, False, True, "Propane/butane mixture"),
    "Butane": (58.12, 1.8, None, False, True, ""),
    "Condensate": (90.0, 1.1, None, False, True, "Vapour of light condensate"),
    "Crude oil": (100.0, 1.0, None, False, True, "Vapour from volatile crude"),
    "Gasoline vapour": (100.0, 1.4, None, False, True, ""),
    "Hydrogen": (2.016, 4.0, None, False, False, "IR detectors cannot detect hydrogen (EGPC A.3)"),
    "Benzene": (78.11, 1.2, 500.0, True, False, "Not detected by standard IR LOS (EGPC A.1)"),
    "H2S": (34.08, 4.0, 100.0, True, False, "Toxic; electrochemical / MOS detectors"),
    "NH3": (17.03, 15.0, 300.0, True, False, "Toxic, lighter than air"),
    "Cl2": (70.90, None, 10.0, True, False, "Toxic, heavier than air"),
    "CO": (28.01, 12.5, 1200.0, True, False, "Toxic, neutral buoyancy"),
    "SO2": (64.07, None, 100.0, True, False, "Toxic, heavier than air"),
    "HCl": (36.46, None, 50.0, True, False, "Toxic, heavier than air"),
    "CO2": (44.01, None, 40000.0, True, False, "Asphyxiant / toxic, heavier than air; NDIR detectors"),
    "Sour gas": (22.0, 4.5, None, False, True, "Natural gas with H2S: enter the H2S content as the toxic component"),
    "LNG": (16.04, 5.0, None, False, True, "Boil-off is colder and heavier than air near the spill, then rises: detect low and high"),
    "Naphtha": (100.0, 1.1, None, False, True, "Vapour of naphtha"),
    "Methanol": (32.04, 6.0, 6000.0, False, True, "Burns with a nearly invisible flame: check the flame detector for alcohols"),
    "Jet fuel / kerosene": (150.0, 0.7, None, False, True, "Vapour only above the flash point"),
    "Diesel": (190.0, 0.6, None, False, True, "Vapour or mist only above the flash point / from a spray"),
    "Fuel oil": (250.0, 0.7, None, False, True, "High flash point"),
    "Lube / thermal oil": (350.0, 0.9, None, False, True, "High flash point; oil mist from a pressurised leak"),
    "Glycol (TEG)": (150.2, 0.9, None, False, True, "High flash point"),
    "Glycol (MEG)": (62.07, 3.2, None, False, True, "High flash point"),
    "Lean amine": (119.2, 1.4, None, False, True, "MDEA solution: the water in it makes it hard to light; the values are of pure MDEA"),
    "Rich amine": (22.0, 4.5, None, False, True, "A leak gives off the gas dissolved in it, so it is taken as that gas: enter its H2S content"),
    "Acid gas": (39.0, 4.0, 100.0, True, False, "H2S + CO2 from the regenerator, heavier than air. Its CO2 makes it harder to light than the values say: enter the H2S content"),
    "NGL": (58.0, 1.6, None, False, True, "Ethane to pentane mixture, flashes when it leaks"),
    "Molten sulphur": (256.5, 3.3, None, False, False, "H2S dissolved in it collects over the liquid: enter its content"),
    "Acetylene": (26.04, 2.5, None, False, False, "Not seen by most hydrocarbon IR heads: use catalytic detectors"),
    "Nitrogen": (28.01, None, None, False, False, "Does not burn: no fire or gas target. Lack of oxygen in a closed place is another check"),
    "Air": (28.96, None, None, False, False, "Does not burn: no fire or gas target"),
    "Water / steam": (18.02, None, None, False, False, "Does not burn: no fire or gas target"),
}

# typical flash point and normal boiling point, deg C (starting values: the MSDS of the project governs, EGPC §9.1-7)
FP_NBP = {
    "Methane": (-188, -161), "Natural gas": (-188, -160), "Sour gas": (-188, -160), "LNG": (-188, -161), "Ethane": (-135, -89),
    "Ethylene": (-136, -104), "Propane": (-104, -42), "Propylene": (-108, -48), "LPG": (-80, -30), "Butane": (-60, -1),
    "Condensate": (-40, 40), "Crude oil": (-20, 60), "Gasoline vapour": (-43, 40), "Naphtha": (-22, 40), "Benzene": (-11, 80),
    "Methanol": (11, 65), "Jet fuel / kerosene": (38, 150), "Diesel": (60, 180), "Fuel oil": (66, 200),
    "Lube / thermal oil": (200, 350), "Glycol (TEG)": (166, 285), "Glycol (MEG)": (111, 197), "Lean amine": (127, 247), "Rich amine": (-188, -160), "Acid gas": (-82, -60),
    "NGL": (-80, -30), "Molten sulphur": (168, 445), "Hydrogen": (-253, -253), "Acetylene": (-18, -84),
    "NH3": (None, -33), "H2S": (-82, -60), "Cl2": (None, -34), "SO2": (None, -10), "CO": (-191, -191), "HCl": (None, -85),
    "CO2": (None, -78), "Nitrogen": (None, -196), "Air": (None, -194), "Water / steam": (None, 100),
}


# streams that carry H2S in a gas plant: its content has to be asked
SOUR = ("Rich amine", "Acid gas", "Sour gas", "Molten sulphur", "H2S")


def flammable(fp: "FluidProps | None") -> bool:
    """No LEL in the data = the fluid does not burn (chlorine, SO2, CO2 ...). An unknown fluid is taken as flammable."""
    return fp is None or fp.lel_pct is not None


def hydrogen_like(fp: "FluidProps | None") -> bool:
    """Burns without the CO2 band that hydrocarbon IR flame heads look for."""
    return bool(fp) and fp.name.lower() in ("hydrogen", "nh3", "h2s", "acid gas", "molten sulphur")


COLD_DENSE = ("LNG", "Ammonia", "NH3")


def get(project, name: str) -> FluidProps | None:
    for f in getattr(project, "fluids", []) or []:
        if f.name.strip().lower() == (name or "").strip().lower():
            return FluidProps(f.name, f.mw, f.lel_pct, f.idlh_ppm, f.toxic, f.ir_detectable, "project fluid", bool(getattr(f, "cold_dense", False)))
    for k, v in BUILTIN.items():
        if k.lower() == (name or "").strip().lower():
            return FluidProps(k, *v, cold_dense=k in COLD_DENSE)
    return None


def names(project) -> list:
    return list(BUILTIN) + [f.name for f in getattr(project, "fluids", []) or [] if f.name not in BUILTIN]


def zone_fluids(project, zone) -> list[FluidProps]:
    out, seen = [], set()
    for n in [e.fluid for e in project.zone_equipment(zone.id)] + [s.fluid for s in project.zone_leak_sources(zone.id)]:
        fp = get(project, n) if n else None
        if fp and (fp.toxic or flammable(fp)) and fp.name not in seen:      # water or nitrogen beside the process says nothing about its gas
            seen.add(fp.name)
            out.append(fp)
    return out
