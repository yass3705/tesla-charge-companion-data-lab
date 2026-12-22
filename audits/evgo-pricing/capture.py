"""Offline-only field census and explicit-schema tariff qualifier.

This is NOT a source connector. It cannot issue HTTP requests or emit offers.
An EVGO native tariff schema/access contract has not been verified. Capture
candidate business fields without assigning them a semantic interpretation.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import math
import re

# These names identify candidate pricing metadata, not EVGO field mappings.
# Unknown candidate field names may be reported; their values are never copied.
AMOUNTS = {
    "price", "prices", "amount", "rate", "rates", "pricePerMinute",
    "pricePerKwh", "pricePerHour", "chargePrice", "chargingPrice",
    "idlePrice", "parkingPrice", "connectionFee", "sessionFee",
    "minimumPrice", "maximumPrice", "fee", "fees", "feeAmount",
    "chargingTimePrice", "parkingTimePrice", "idleFee", "flatFee",
    "value", "vat", "tax", "vatRate", "taxRate", "priceInclVat",
    "priceExclVat", "min_price", "max_price", "excl_vat", "incl_vat"
}
CONTAINERS = {
    "tariff", "tariffs", "pricing", "priceComponents", "price_components",
    "components", "elements", "restrictions", "pricingRules", "rules",
    "chargingRate", "parkingRate", "idleRate", "timeRates",
}
REFERENCES = {"tariffId", "tariffIds", "tariff_id", "tariff_ids"}
DIMENSIONS = {
    "currency", "currencyCode", "unit", "billingUnit", "type", "dimension",
    "billing", "step_size", "stepSize", "billingIncrement",
    "idleGraceMinutes", "gracePeriod", "graceMinutes", "freeMinutes",
    "start_date_time", "end_date_time", "start_time", "end_time",
    "start_date", "end_date", "last_updated", "validFrom", "validTo",
    "min_duration", "max_duration", "min_kwh", "max_kwh", "min_current",
    "max_current", "min_power", "max_power", "day_of_week", "taxIncluded",
    "vatIncluded", "isFree", "startsAt", "appliesAfter", "durationUnit",
    "rounding", "tax_included", "chargingTimeStepSeconds", "parkingTimeStepSeconds"
}
CANDIDATE = re.compile(
    r"price|tariff|pricing|billing|currency|fee|tax|vat|grace|idle|parking|round|rate", re.I
)
SENSITIVE = re.compile(
    r"secret|token|key|auth|pass|sessionId|email|phone|card|user|account|payment|customer|contact|profile|credential|private|header|cookie|ipAddress", re.I
)
KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,62}$")
BUSINESS_STRING = re.compile(r"^[0-9A-Za-z+.:_ /,%\-]{1,80}$")
ID = re.compile(r"^[A-Za-z0-9*_.:\-]{1,80}$")
ENUMS = {
    "MAD", "EUR", "USD", "GBP", "CHF", "TIME", "PARKING_TIME", "ENERGY", "FLAT",
    "minute", "minutes", "hour", "hours", "second", "seconds", "session",
    "kWh", "KWH", "per_minute", "per_hour", "per_kwh", "per_session",
    "charging_time", "post_charge_idle", "charging", "idle", "parking",
    "end_of_charge", "after_charge_end", "none", "ceil", "floor", "nearest",
    "STARTED_MINUTE", "STARTED_STEP", "MONDAY", "TUESDAY", "WEDNESDAY",
    "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY", "AD_HOC_PAYMENT", "REGULAR",
    "PROFILE_CHEAP", "PROFILE_FAST", "PROFILE_GREEN"
}
DATE = re.compile(r"^\d{2}:\d{2}(?::\d{2})?$|^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2}))?$")
MONEY_STRING = re.compile(r"^[0-9]+(?:[.,][0-9]+)?$")
MAX_CHILDREN = 256
MAX_DEPTH = 10

def safe_id(value):
    if type(value) is int and value >= 0:
        return str(value)
    return value if isinstance(value, str) and ID.fullmatch(value) else None

def scalar(key, value):
    """Retain numeric and recognized business scalars, never free text."""
    if value is None:
        return None, True
    if isinstance(value, bool):
        return (value, True) if key in {"isFree","taxIncluded","vatIncluded","tax_included"} else (None,False)
    if type(value) in {int,float}:
        try:
            ok = math.isfinite(value) and abs(value) <= 1e12
        except OverflowError:
            ok = False
        return (value, True) if ok else (None, False)
    if isinstance(value,str):
        if key in REFERENCES or key == "id":
            ident = safe_id(value)
            return ident, ident is not None
        if key in AMOUNTS and MONEY_STRING.fullmatch(value) and len(value)<=30:
            return value, True
        if key in {"currency","currencyCode"} and re.fullmatch(r"[A-Z]{3}",value):
            return value, True
        if value in ENUMS or DATE.fullmatch(value):
            return value, True
    return None,False

def _copy(value, key, depth, rejected):
    if depth > MAX_DEPTH:
        rejected.add("depth_limit")
        return None,False
    if isinstance(value,dict):
        if len(value)>MAX_CHILDREN:
            rejected.add("object_limit")
            return None,False
        out={}
        for name,val in value.items():
            if not isinstance(name,str) or not KEY.fullmatch(name) or SENSITIVE.search(name):
                continue
            if name in AMOUNTS|CONTAINERS|DIMENSIONS|REFERENCES|{"id"}:
                result,keep=_copy(val,name,depth+1,rejected)
                if keep: out[name]=result
            elif CANDIDATE.search(name):
                rejected.add(name)
        return out, True
    if isinstance(value,list):
        if len(value)>MAX_CHILDREN:
            rejected.add("list_limit")
            return None,False
        out=[]
        for item in value:
            result,keep=_copy(item,key,depth+1,rejected)
            if not keep:
                # Do not silently drop members of a tariff grid.
                rejected.add(key)
                return None,False
            out.append(result)
        return out,True
    result,keep=scalar(key,value)
    if not keep:
        rejected.add(key)
    return result,keep

def _scan(node, scope):
    if not isinstance(node,dict):
        return None
    data={}
    rejected=set()
    # Generic scalar names (e.g. value/type/unit) are only business evidence
    # if their same object also has a specifically pricing-related field.
    specific=REFERENCES|CONTAINERS|(AMOUNTS-{"value","amount","rate","rates"})
    has_pricing=bool(set(node)&specific)
    for name,val in node.items():
        if not isinstance(name,str) or not KEY.fullmatch(name) or SENSITIVE.search(name):
            continue
        if name in AMOUNTS|CONTAINERS|DIMENSIONS|REFERENCES:
            if not has_pricing and name not in specific:
                continue
            safe,keep=_copy(val,name,0,rejected)
            if keep: data[name]=safe
        elif CANDIDATE.search(name):
            rejected.add(name)
    if not data and not rejected:
        return None
    return {"scope":scope,"fields":data,"uninterpreted_field_names":sorted(rejected)}

def capture_location(location):
    """Census only the existing location/zone/EVSE/connector response shape.

    Caller must independently authorize acquisition; this has no network
    code and is not installed into the scheduled collector. Scope IDs are
    provider IDs, not customer account or transaction IDs.
    """
    if not isinstance(location,dict) or not safe_id(location.get("id")):
        raise ValueError("location identity missing")
    loc=safe_id(location["id"])
    found=[]
    def add(node,scope):
        row=_scan(node,scope)
        if row: found.append(row)
    add(location,{"locationId":loc})
    zones=location.get("zones",[])
    if not isinstance(zones,list) or len(zones)>20:
        raise ValueError("unsupported location zones")
    evse_ids=set()
    for zone in zones:
        if not isinstance(zone,dict) or not safe_id(zone.get("id")):
            raise ValueError("zone identity missing")
        zone_id=safe_id(zone["id"])
        zscope={"locationId":loc,"zoneId":zone_id}
        add(zone,zscope)
        evses=zone.get("evses",[])
        if not isinstance(evses,list) or len(evses)>40:
            raise ValueError("unsupported EVSE list")
        for evse in evses:
            if not isinstance(evse,dict) or not safe_id(evse.get("id")):
                raise ValueError("EVSE identity missing")
            eid=safe_id(evse["id"])
            if eid in evse_ids:
                raise ValueError("duplicate EVSE")
            evse_ids.add(eid)
            escope={**zscope,"evseId":eid}
            add(evse,escope)
            connectors=evse.get("connectors",[])
            if not isinstance(connectors,list) or len(connectors)>12:
                raise ValueError("unsupported connector list")
            seen=set()
            for connector in connectors:
                if not isinstance(connector,dict) or not safe_id(connector.get("id")):
                    raise ValueError("connector identity missing")
                cid=safe_id(connector["id"])
                if cid in seen:
                    raise ValueError("duplicate connector")
                seen.add(cid)
                add(connector,{**escope,"connectorId":cid})
    return {"schema":"evgo-price-field-census/v1","publication":False,
            "sourceSchemaVerified":False,"rows":found}

def decimal_amount(value):
    if type(value) not in {int,float,str}:
        raise ValueError("monetary field not numeric")
    try:
        d=Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("invalid monetary field") from error
    if not d.is_finite() or d<0 or d>Decimal("1000000"):
        raise ValueError("invalid monetary field")
    return d

def qualify_documented_ocpi_fixture(tariff, *, documented_format):
    """Reference arithmetic for a *declared* OCPI 2.2.1 source, NOT EVGO.

    Native EVGO is not proven OCPI, so never call this on native payloads.
    Restrict to a simple tariff with explicit VAT, both dimensions and steps.
    Unrecognized extra components/restrictions are held, not ignored.
    No publication/admission result is ever emitted by this prototype.
    """
    if documented_format != "OCPI 2.2.1 Tariff":
        raise ValueError("unverified native tariff schema")
    if not isinstance(tariff,dict) or not safe_id(tariff.get("id")):
        raise ValueError("missing tariff identity")
    if not re.fullmatch(r"[A-Z]{3}",str(tariff.get("currency",""))):
        raise ValueError("missing currency")
    supported={"id","country_code","party_id","currency","elements","last_updated","type"}
    if set(tariff)-supported:
        raise ValueError("unreviewed tariff fields")
    if not isinstance(tariff.get("elements"),list) or len(tariff["elements"])!=1:
        raise ValueError("ambiguous rate elements")
    element=tariff["elements"][0]
    if not isinstance(element,dict) or set(element)!={"price_components"}:
        raise ValueError("unreviewed rate limits or restrictions")
    rows=element["price_components"]
    if not isinstance(rows,list) or len(rows)!=2:
        raise ValueError("missing or extra price component")
    out={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"type","price","vat","step_size"}:
            raise ValueError("incomplete or unreviewed component")
        dimension=row["type"]
        if dimension not in {"TIME","PARKING_TIME"} or dimension in out:
            raise ValueError("unexpected/duplicate dimension")
        price=decimal_amount(row["price"]); vat=decimal_amount(row["vat"])
        step=row["step_size"]
        if type(step) is not int or not 1<=step<=86400 or vat>100:
            raise ValueError("invalid rounding step/VAT")
        gross=price*(Decimal(1)+vat/100)/60
        out[dimension]={"perMinute":str(gross),"gross":True,"stepSeconds":step}
    return {"currency":tariff["currency"],"tariffId":safe_id(tariff["id"]),
            "components":out,"publication":False,"admissible":False}
