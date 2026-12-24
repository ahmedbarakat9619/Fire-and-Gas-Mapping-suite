"""Standard piping sizes (metres): steel pipe OD of ASME B36.10M, fitting and flange dimensions of ASME B16.9 / B16.5,
valve face-to-face of ASME B16.10. Rounded catalogue values used as starting dimensions - every one can be typed over.
"""
from __future__ import annotations

# DN: (NPS, OD)
OD = {15: ('1/2"', .0213), 20: ('3/4"', .0267), 25: ('1"', .0334), 32: ('1-1/4"', .0422), 40: ('1-1/2"', .0483),
      50: ('2"', .0603), 65: ('2-1/2"', .073), 80: ('3"', .0889), 90: ('3-1/2"', .1016), 100: ('4"', .1143),
      125: ('5"', .1413), 150: ('6"', .1683), 200: ('8"', .2191), 250: ('10"', .2731), 300: ('12"', .3239),
      350: ('14"', .3556), 400: ('16"', .4064), 450: ('18"', .4572), 500: ('20"', .508), 550: ('22"', .5588),
      600: ('24"', .6096), 650: ('26"', .6604), 700: ('28"', .7112), 750: ('30"', .762), 800: ('32"', .8128),
      850: ('34"', .8636), 900: ('36"', .9144), 1000: ('40"', 1.016), 1050: ('42"', 1.0668), 1200: ('48"', 1.2192)}
DN = list(OD)
CHOICES = [[d, f"DN{d} ({OD[d][0]})"] for d in DN]

_FLANGE = {  # DN: OD of the flange in class 150 / 300 / 600
    15: (89, 95, 95), 20: (98, 117, 117), 25: (108, 124, 124), 40: (127, 156, 156), 50: (152, 165, 165), 80: (190, 210, 210),
    100: (229, 254, 273), 150: (279, 318, 356), 200: (343, 381, 419), 250: (406, 444, 508), 300: (483, 521, 559),
    350: (533, 584, 603), 400: (597, 648, 686), 450: (635, 711, 743), 500: (698, 775, 813), 600: (813, 914, 940)}
_TEE = {25: 38, 40: 57, 50: 64, 80: 86, 100: 105, 150: 143, 200: 178, 250: 216, 300: 254, 350: 279, 400: 305, 450: 343,
        500: 381, 600: 432}
_RED = {25: 51, 40: 64, 50: 76, 80: 89, 100: 102, 150: 140, 200: 152, 250: 178, 300: 203, 350: 330, 400: 356, 450: 381,
        500: 508, 600: 508}
_VALVE = {25: 165, 40: 190, 50: 216, 80: 283, 100: 305, 150: 403, 200: 419, 250: 457, 300: 502, 350: 762, 400: 838, 450: 914,
          500: 991, 600: 1143}   # class 300 raised-face gate valve


def od(dn) -> float:
    return OD[near(dn)][1]


def nps(dn) -> str:
    return OD[near(dn)][0]


def near(dn) -> int:
    return min(DN, key=lambda d: abs(d - float(dn)))


def dn_of_od(v, tol=0.012):
    """Standard size of a measured diameter, None when no size is that close (tolerance grows for big pipes)."""
    d = min(DN, key=lambda k: abs(OD[k][1] - v))
    return d if abs(OD[d][1] - v) <= max(tol, 0.03 * OD[d][1]) else None


def _at(tab, dn):
    """Table value, linear in between and proportional outside."""
    dn, k = float(dn), sorted(tab)
    if dn <= k[0]:
        return tab[k[0]] * dn / k[0]
    if dn >= k[-1]:
        return tab[k[-1]] * dn / k[-1]
    for a, b in zip(k, k[1:]):
        if a <= dn <= b:
            return tab[a] + (tab[b] - tab[a]) * (dn - a) / (b - a)


def flange_od(dn, cls=300):
    i = {150: 0, 300: 1, 600: 2}.get(int(cls), 1)
    return round(_at({k: v[i] for k, v in _FLANGE.items()}, dn) / 1000, 4)


def flange_t(dn, cls=300):
    return round(max(0.014, flange_od(dn, cls) * {150: .06, 300: .085, 600: .12}.get(int(cls), .085)), 4)


def tee_c(dn):
    return round(_at(_TEE, dn) / 1000, 4)


def reducer_l(dn):
    return round(_at(_RED, dn) / 1000, 4)


def valve_l(dn):
    return round(_at(_VALVE, dn) / 1000, 4)


def elbow_r(dn, kind="long"):
    """Centre-line radius: long radius 1.5 DN, short radius 1.0 DN."""
    return round(near(dn) / 1000 * (1.0 if kind == "short" else 1.5), 4)
