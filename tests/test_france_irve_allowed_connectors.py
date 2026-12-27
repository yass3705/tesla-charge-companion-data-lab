#!/usr/bin/env python3
"""Regression: only normal domestic E/F, Type 2 and CCS may enter TCC IRVE."""
import importlib.util
from pathlib import Path

file = Path("scripts/france/build_france_irve_static_v9.py")
spec = importlib.util.spec_from_file_location("fr_irve", file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
get = mod.supported_connectors

assert get({"prisetypechademo": "true"}) == [], "CHAdeMO-only EVSE excluded"
assert get({"prisetypeautre": "Type 3C"}) == [], "Type3C-only EVSE excluded"
assert get({"prisetypeautre": "CCS"}) == [], "Unknown/unverified other field excluded"
assert get({}) == [], "unknown connector excluded"
assert get({"prisetypecomboccs": "true", "prisetypechademo": "true"}) == ["CCS"], "dual CHAdeMO+CCS retains CCS only"
assert get({"prisetypeef": "1", "prisetype2": "Oui"}) == ["EF", "Type 2"], "domestic and Type2 retained"
assert get({"prisetypeef": "true", "prisetype2": "true", "prisetypecomboccs": "true", "prisetypechademo": "true"}) == ["EF", "Type 2", "CCS"], "only supported plugs retained"
assert get({"prisetype2": "non", "prisetypechademo": "true"}) == [], "unsupported-only row must disappear"
place = lambda lat, lon: mod.coordinates({"latitude": str(lat), "longitude": str(lon)})
assert place(-61.29056, 16.29719) == (16.29719, -61.29056), "Guadeloupe declared the wrong way round"
assert place(55.65939, -20.96342) == (-20.96342, 55.65939), "Réunion declared the wrong way round"
assert place(48.8, 2.3) == (48.8, 2.3) and place(16.3, -61.3) == (16.3, -61.3), "right places are kept"
assert place(40.02566, -4.42512) == (40.02566, -4.42512) and place(4.64961, 3.8419) == (4.64961, 3.8419), "abroad or unknown: as declared"
print("PASS TCC national IRVE connector scope: EF, Type2, CCS only")
