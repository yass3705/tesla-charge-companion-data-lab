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
hours = mod.hours_value
week = lambda days, *spans: [[d, a, b] for d in days for a, b in spans]
whole = week(range(7), ("00:00", "24:00"))
assert hours("Mo-Sa 08:30-20:00,Su 08:30-12:15") == [[0, "08:30", "12:15"], *week(range(1, 7), ("08:30", "20:00"))], "Lidl"
assert hours("Mo 08:00-12:00, Mo 14:00-19:00, Sa 09:00-12:00") == [*week([1], ("08:00", "12:00"), ("14:00", "19:00")), [6, "09:00", "12:00"]], "car dealer"
assert hours(" 24/7") == hours("Mo-Su 00:00-23:57") == hours("Lu- Di 00:00-24:00") == hours("Mo 00:00-23:59,Tu 00:00-23:59,We 00:00-23:59,Th 00:00-23:59,Fr 00:00-23:59,Sa 00:00-23:59,Su 00:00-23:59") == whole
assert hours("Lun-Ven 07:00-19:00, Sam 09:00-18:00") == [*week(range(1, 6), ("07:00", "19:00")), [6, "09:00", "18:00"]]
assert hours("Lu- Sa 09:00-12:00,Me 09:00-17:00")[2:4] == [[3, "09:00", "17:00"], [4, "09:00", "12:00"]]
assert hours("08:00-23:59") == week(range(7), ("08:00", "24:00")) and hours("06:00-00:00") == week(range(7), ("06:00", "24:00"))
assert hours("Fr 22:00-02:00") == [[5, "22:00", "24:00"], [6, "00:00", "02:00"]], "past midnight"
assert hours("Sa 20:00-01:00") == [[0, "00:00", "01:00"], [6, "20:00", "24:00"]] and hours("Fr-Mo 10:00-12:00") == week([0, 1, 5, 6], ("10:00", "12:00"))
assert hours("Mo,We 08:00-12:00,14:00-18:00; PH off; Su off") == week([1, 3], ("08:00", "12:00"), ("14:00", "18:00"))
right = hours("Mo-Sa 08:30-20:00,Su 08:30-12:15")
late = hours("Mo 08:30-12:15,Tu-Su 08:30-20:00")
assert mod.lidl_week("FRLDLPLFR3148EVCP", late) == right == mod.lidl_week("FRLDLPLFR3239EVCP", right), "Lidl writes its days one day late"
assert mod.lidl_week("FRLDLX", hours("Tu-Su 08:30-19:30")) == hours("Mo-Sa 08:30-19:30"), "closed Sunday"
for kept in (late, hours("Tu-Su 08:30-19:30")):
    assert mod.lidl_week("FRABCP1", kept) == kept, "nobody else"
for kept in (whole, 0, hours("08:30-20:00"), hours("Mo 08:30-12:15,Tu-Sa 08:30-20:00"), hours("Mo 14:00-20:00,Tu-Su 08:30-20:00")):
    assert mod.lidl_week("FRLDLX", kept) == kept, "another shape is left alone"
for unclear in ("", None, "Mo 07:00-19:00, Su 00:00-00:00", "horaires du magasin", "Mo-Fr", "Mo-Fr 8-19", "Mo 25:00-26:00", "Mo 08:00-12:00 sur rendez-vous", "week 1-10 Mo 08:00-12:00"):
    assert hours(unclear) == 0, unclear
print("PASS TCC national IRVE connector scope: EF, Type2, CCS only")
