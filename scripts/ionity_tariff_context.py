"""Preserve only public direct-charge business fields from already-read IONITY details."""
import math,re
FIELD=re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
BUSINESS=re.compile(r"fee|price|pricing|tariff|cost|grace|blocking|parking|idle|occupancy|^status$|^availability$|^isAvailable$|^isOperational$",re.I)
PRIVATE=re.compile(r"token|secret|credential|password|account|customer|email|telephone|sessionId|authorization|subscription|subscriber|roaming|personal",re.I)
# Multiple-price arrays may contain non-direct or personalised offers. Record their
# presence but do not copy them into the direct evidence channel.
MIXED={"prices","tariffs","pricing","tariff","price","priceList","tariffList","paymentMethods"}
def exact_business_value(v,depth=0):
    if depth>6:raise ValueError("depth")
    if v is None or type(v) is bool:return v
    if isinstance(v,(float,int)) and math.isfinite(v):return v
    if isinstance(v,str) and len(v)<=120 and re.fullmatch(r"[A-Za-zÀ-ÿ0-9 €£$.,:()/+%_\-]*",v):return v
    if isinstance(v,list) and len(v)<=100:return [exact_business_value(x,depth+1) for x in v]
    if isinstance(v,dict) and len(v)<=80:
        if not all(isinstance(k,str) and FIELD.fullmatch(k) and not PRIVATE.search(k) for k in v):raise ValueError("unknown_or_nonpublic_key")
        return {k:exact_business_value(x,depth+1) for k,x in v.items()}
    raise ValueError("unsupported_or_nonpublic_value")
def capture(raw):
    observed={};held=[]
    for key,value in raw.items():
        if not isinstance(key,str) or not FIELD.fullmatch(key) or not BUSINESS.search(key) or PRIVATE.search(key):continue
        if key in MIXED or (key!="adhocPrice" and "price" in key.lower() and "adhoc" not in key.lower() and "fee" not in key.lower()):
            held.append(key);continue
        try:observed[key]=exact_business_value(value)
        except (ValueError,TypeError,OverflowError):held.append(key)
    result={"observedFields":observed,"heldFields":sorted(held),"missingIsZero":False,"completeFeeScopeVerified":False}
    return result
def connector_context(raw):
    context=capture(raw)
    result={"directTariffObservation":context}
    # Explicit native null is retained; missing, mixed or rejected never generates
    # a null/default. Downstream must independently determine applicability.
    for key in ("blockingFee","idleFee","parkingFee","occupancyFee","startFee","sessionFee"):
        if key in context["observedFields"]:result[key]=context["observedFields"][key]
    return result
