#!/usr/bin/env python3
import json,re,urllib.request,html
from pathlib import Path
from datetime import datetime,timezone

UA="TeslaChargeCompanion/9 fixed-tariff-refresh"
ROOT=Path(".")
HIST=ROOT/"data"/"tariff_history"
REPORT=ROOT/"reports"/"fixed-tariff-refresh-spain-latest.json"
HIST.mkdir(parents=True,exist_ok=True)
REPORT.parent.mkdir(parents=True,exist_ok=True)

def fetch(url):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,*/*"})
    with urllib.request.urlopen(req,timeout=30) as r:
        raw=r.read().decode("utf-8","ignore")
    txt=re.sub(r"<script[^>]*>.*?</script>"," ",raw,flags=re.I|re.S)
    txt=re.sub(r"<style[^>]*>.*?</style>"," ",txt,flags=re.I|re.S)
    txt=re.sub(r"<[^>]+>"," ",txt)
    txt=html.unescape(txt).replace("\xa0"," ")
    txt=re.sub(r"\s+"," ",txt)
    return txt

def num(s):
    return float(s.replace(",", "."))

def find_one(text,patterns,label):
    vals=[]
    for p in patterns:
        for m in re.finditer(p,text,re.I|re.S):
            try: vals.append(num(m.group(1)))
            except: pass
    vals=sorted(set(round(x,4) for x in vals))
    if len(vals)!=1:
        raise ValueError(f"{label}: expected one value, got {vals}")
    return vals[0]

def sanity(v,lo=0.05,hi=2.0):
    if not (lo <= v <= hi): raise ValueError(f"value out of range: {v}")
    return v

def section(text,start,end):
    m=re.search(start+r"(.*?)"+end,text,re.I|re.S)
    if not m:
        raise ValueError(f"section not found: {start} -> {end}")
    return m.group(1)

def eranovum_flat(t):
    s=section(t,r"España",r"Bélgica")
    return {
      "upTo22KwEurPerKwh":sanity(find_one(s,[r"Hasta\s*22\s*kW\s*([0-9]+[,.][0-9]+)\s*€"],"eranovum 22")),
      "30KwEurPerKwh":sanity(find_one(s,[r"30\s*kW\s*([0-9]+[,.][0-9]+)\s*€"],"eranovum 30")),
      "60KwEurPerKwh":sanity(find_one(s,[r"60\s*kW\s*([0-9]+[,.][0-9]+)\s*€"],"eranovum 60")),
      "120KwEurPerKwh":sanity(find_one(s,[r"120\s*kW\s*([0-9]+[,.][0-9]+)\s*€"],"eranovum 120")),
      "from150KwEurPerKwh":sanity(find_one(s,[r"partir\s+de\s+150\s*kW\s*([0-9]+[,.][0-9]+)\s*€"],"eranovum 150"))
    }

def eranovum_extract(t):
    s=section(t,r"España",r"Bélgica")
    if "Horario solar" not in s and "Horario nocturno" not in s:
        return eranovum_flat(t)
    if not all(token in s for token in ("Horario solar (09:00 - 16:00)", "Horario nocturno (16:00 - 09:00)", "0,12€/min", "0,25€/min", "30min de cortesía", "90min de cortesía", "Sin penalización de 12:00 de la noche a 8:00 de la mañana")):
        raise ValueError("Eranovum time bands or occupancy terms changed")
    bands = {}
    for label in ("AC ≤ 22 kW", "DC 30 kW", "DC 50 - 90 kW", "DC 100 - 149 kW", "DC ≥ 150 kW"):
        prices = re.findall(re.escape(label) + r"\s+([0-9]+[,.][0-9]+) €/kWh\s+([0-9]+[,.][0-9]+) €/kWh", s)
        if len(prices) != 1:
            raise ValueError("Eranovum missing or ambiguous price pair")
        day, night = prices[0]
        bands[label] = {"09:00-16:00": sanity(num(day)), "16:00-09:00": sanity(num(night))}
    return {"schemaVersion":"2.0.0","publicTariffs":{},"timeBandTariffs":bands,"rule":"Spain only. Match station local time and documented power band. Preserve station-specific exceptions and apply occupancy fees separately.","runtimeAdmission":"requires_cli_qualification"}

def wenea_current(t):
    if not re.search(r"estaciones propias de Wenea ofrecen tarifas uniformes",t,re.I) or not re.search(r"colaboraci[oó]n con otras compa[nñ][ií]as pueden tener variaciones",t,re.I):
        raise ValueError("Wenea own-network scope not confirmed")
    labels=(r"AC\s*·\s*hasta\s*43\s*kW",r"DC\s*·\s*hasta\s*149\s*kW",r"HPC\s*·\s*desde\s*150\s*kW")
    amount=r"([0-9]+[,.][0-9]+)\s*€\s*/\s*kWh"
    blocks=re.split(r"("+ "|".join(labels)+r")",t,flags=re.I)
    observed={}
    for label,body in zip(blocks[1::2],blocks[2::2]):
        i=next(i for i,pat in enumerate(labels) if re.fullmatch(pat,label,re.I))
        # Two cards (desktop and mobile) are permitted only if identical.
        m=re.search(amount+r"\s*Con Wenea Everyday\s*"+amount,body,re.I)
        if not m:
            raise ValueError("Wenea current band lacks scoped prices")
        pair=[sanity(num(v)) for v in m.groups()]
        if i in observed and observed[i]!=pair:
            raise ValueError("Wenea duplicate band conflict")
        observed[i]=pair
    if set(observed)!={0,1,2}:
        raise ValueError("Wenea power classes incomplete")
    subs=fetch("https://wenea.com/suscripciones/")
    for marker in (r"25\s*%\s*de descuento",r"puntos adheridos",r"estaci[oó]n compatible"):
        if not re.search(marker,subs,re.I):
            raise ValueError("Wenea subscription eligibility missing")
    everyday=section(subs,r"Wenea Everyday\s+Carg[oa]",r"Wenea MyStation")
    mystation=section(subs,r"Wenea MyStation\s+Suelo",r"Cuotas habituales")
    def fee(body,unit):
        return sanity(find_one(body,[r"([0-9]+[,.][0-9]+)\s*€\s*/\s*"+unit],"Wenea subscription"),0.01,500)
    p={"acUpTo43KwEurPerKwh":observed[0][0],"dcUpTo149KwEurPerKwh":observed[1][0],"hpcFrom150KwEurPerKwh":observed[2][0]}
    return {"schemaVersion":"2.0.0","sourceType":"official_cpo_country_power_band_tariff","publicTariffs":p,
        "subscriptionTariffs":{"weneaEverydayMonthlyEur":fee(everyday,"mes"),"weneaEverydayAnnualEur":fee(everyday,"año"),
          "discountPercent":25,"eligibleStationsOnly":True,"displayedRoundedEurPerKwh":dict(zip(("ac","dc","hpc"),[observed[i][1] for i in range(3)])),
          "myStation":{"monthlyEur":fee(mystation,"mes"),"annualEur":fee(mystation,"año"),"chosenEligibleStationEurPerKwh":sanity(find_one(mystation,[amount],"MyStation energy")),"otherEligibleStationsDiscountPercent":25}},
        "exceptions":{"partnerOperatedStationsMayVary":True},
        "rule":"Own-network Spain EVSE only with positive class and ownership evidence. AC <=43 kW, DC <=149 kW, HPC >=150 kW; do not infer missing class or partner price. Subscription requires selected plan and confirmed eligible station, use exact applicable price, not rounded marketing example. No automatic runtime admission.",
        "runtimeAdmission":"requires_cli_qualification"}

def zunder_hourly(text):
    if not re.search(r"sea cual sea la potencia del cargador",text,re.I):
        raise ValueError("Zunder power-independent scope missing")
    body=section(text,r"Horario\s+Sin plan\s+Easy\s+Pro\s+Laborables",r"€\s*/\s*kWh\s*,?\s*IVA incluido")
    price=r"([0-9]+[,.][0-9]+)"
    row=re.compile(r"(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})\s+"+price+r"\s+"+price+r"\s+"+price)
    weekdays=[{"start":m[0],"end":m[1],**dict(zip(("direct","easy","pro"),[sanity(num(v)) for v in m[2:]]))} for m in row.findall(body)]
    if not weekdays or weekdays[0]["start"]!="00:00" or weekdays[-1]["end"]!="24:00" or any(x["end"]!=y["start"] for x,y in zip(weekdays,weekdays[1:])):
        raise ValueError("Zunder time coverage incomplete")
    def minute(v):
        h,m=map(int,v.split(":"))
        if not (0<=h<=24 and 0<=m<60 and (h!=24 or m==0)):
            raise ValueError("Zunder invalid time")
        return h*60+m
    if any(minute(x["start"])>=minute(x["end"]) for x in weekdays):
        raise ValueError("Zunder time coverage overlap")
    weekend=re.findall(r"Fines de semana y festivos\s+Todo el d[ií]a\s+"+price+r"\s+"+price+r"\s+"+price,body,re.I)
    if len(weekend)!=1:
        raise ValueError("Zunder weekend tariff missing or ambiguous")
    return {"timeBasis":"station_local","effectiveDates":None,"powerIndependent":True,"weekday":weekdays,
        "weekendAndHoliday":dict(zip(("direct","easy","pro"),[sanity(num(v)) for v in weekend[0]])),
        "holidayJurisdiction":"not_specified","sessionBoundaryBilling":"not_specified"}

def zunder_current(t):
    if "En España el precio depende de la estación y de la hora" in t and "El precio exacto de cada punto se muestra siempre en la app antes de cargar" in t:
        return {"schemaVersion":"2.0.0","sourceType":"official_station_specific_tariff","publicTariffs":{},"timeBandTariffs":{},"subscriptionTariffs":{},"exceptions":{"exactStationPriceRequired":True},"rule":"Spain requires a station-specific and time-specific offer confirmed before charging.","runtimeAdmission":"requires_cli_qualification"}
    body=section(t,r"Ver todas las tarifas por pa[ií]s\s*\(potencia, ubicaci[oó]n e impuestos\)",r"Francia\s+IVA\s+20")
    if not re.search(r"Espa[nñ]a\s+IVA\s+21",body,re.I) or not re.search(r"convenio municipal o acuerdos con socios",body,re.I):
        raise ValueError("Zunder Spain tariff scope missing")
    schedule=zunder_hourly(body)
    subs=fetch("https://www.zunder.com/suscripciones/")
    subbody=section(subs,r"Ver precios por hora\s*\(Espa[nñ]a\)",r"Sin permanencia")
    if zunder_hourly(subbody)!=schedule:
        raise ValueError("Zunder driver/subscription schedule disagreement")
    for marker in (r"1[,.]99\s*€\s*/\s*mes",r"11[,.]99\s*€\s*/\s*mes",r"1\s*%\s*de saldo",r"3\s*%\s*de saldo",r"5\s*%\s*de saldo"):
        if not re.search(marker,subs,re.I):
            raise ValueError("Zunder subscription terms missing")
    municipal=sanity(find_one(body,[r"Convenios municipales.*?desde\s+([0-9]+[,.][0-9]+)\s*€\s*/\s*kWh"],"Zunder municipal from"))
    return {"schemaVersion":"2.0.0","sourceType":"official_cpo_country_time_band_tariff","publicTariffs":{},
        "timeBandTariffs":schedule,"subscriptionTariffs":{"easyMonthlyEur":1.99,"proMonthlyEur":11.99,"futureChargeCreditPercent":{"none":1,"easy":3,"pro":5}},
        "exceptions":{"municipalAgreementFromEurPerKwh":municipal,"municipalOrPartnerSpecificTariff":True,"exactStationPriceRequired":True},
        "rule":"Published Spain own-network reference only, independent of charger power. Require confirmed station applicability, station-local time, holiday scope and session-boundary billing. Exclude municipal/partner exceptions unless exact station price is proven. Never substitute historic fixed prices or infer effective dates. Loyalty separate. No automatic runtime admission.",
        "runtimeAdmission":"requires_cli_qualification"}

configs=[
  {
    "name":"Repsol","path":"data/operator_direct/repsol_official_spain.json",
    "url":"https://www.repsol.es/particulares/vehiculos/movilidad-electrica/pago-por-recarga/",
    "extract":lambda t:{
      "motorcyclesEurPerKwh":sanity(find_one(t,[r"Motos\s*[:\-]?\s*([0-9]+[,.][0-9]+)\s*€/kWh"],"repsol motorcycles")),
      "normalCarChargeEurPerKwh":sanity(find_one(t,[r"coches?\s+normal\s*[:\-]?\s*([0-9]+[,.][0-9]+)\s*€/kWh",r"Recarga\s+normal\s*[:\-]?\s*([0-9]+[,.][0-9]+)\s*€/kWh"],"repsol normal")),
      "ultraFastCarChargeEurPerKwh":sanity(find_one(t,[r"ultrarr[aá]pida\s*[:\-]?\s*([0-9]+[,.][0-9]+)\s*€/kWh"],"repsol ultra"))
    },
    "apply":lambda d,v:d["publicTariffs"].update(v)
  },
  {
    "name":"Eranovum","path":"data/operator_direct/eranovum_official_spain.json",
    "url":"https://eranovum.energy/es/nuestras-tarifas/",
    "extract":eranovum_extract,
    "apply":lambda d,v:d.update(v) if "timeBandTariffs" in v else d["publicTariffs"].update(v)
  },
  {"name":"Wenea","path":"data/operator_direct/wenea_official_spain.json",
    "url":"https://wenea.com/tarifas-de-carga/","extract":wenea_current,"apply":lambda d,v:d.update(v)},
  {"name":"Zunder","path":"data/operator_direct/zunder_official_spain.json",
    "url":"https://www.zunder.com/usuario-ve/","extract":zunder_current,"apply":lambda d,v:d.update(v)},
  {
    "name":"ACCIONA","path":"data/operator_direct/acciona_official_spain.json",
    "url":"https://recarga.acciona.com/es",
    "extract":lambda t:{
      "upTo22KwEurPerKwh":sanity(find_one(t,[r"hasta\s*22\s*kW.*?([0-9]+[,.][0-9]+)\s*€/kWh"],"acciona <=22")),
      "over22KwEurPerKwh":sanity(find_one(t,[r"m[aá]s\s+de\s+22\s*kW.*?([0-9]+[,.][0-9]+)\s*€/kWh"],"acciona >22"))
    },
    "apply":lambda d,v:d["publicTariffs"].update(v)
  }
]

now=datetime.now(timezone.utc).isoformat()
results=[]
for cfg in configs:
    p=ROOT/cfg["path"]
    data=json.loads(p.read_text())
    before=json.loads(json.dumps(data))
    try:
        text=fetch(cfg["url"])
        vals=cfg["extract"](text)
        cfg["apply"](data,vals)
        changed=(data!=before)
        data["verifiedAt"]=now
        data["refresh"]={
            "mode":"automatic_official_page_parser",
            "source":cfg["url"],
            "refreshedAt":now,
            "lastResult":"changed" if changed else "unchanged"
        }
        if changed:
            hist=HIST/(p.stem+".jsonl")
            with hist.open("a",encoding="utf-8") as h:
                h.write(json.dumps({"archivedAt":now,"previous":before},ensure_ascii=False)+"\n")
        p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
        results.append({"operator":cfg["name"],"path":cfg["path"],"status":"changed" if changed else "unchanged","values":vals})
    except Exception as e:
        results.append({"operator":cfg["name"],"path":cfg["path"],"status":"failed_keep_last_valid","error":str(e)})

REPORT.write_text(json.dumps({"generatedAt":now,"results":results},ensure_ascii=False,indent=2)+"\n")
print(json.dumps({"generatedAt":now,"results":results},ensure_ascii=False,indent=2))
if any(r["status"]=="failed_keep_last_valid" for r in results):
    raise SystemExit(2)
