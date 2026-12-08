"""Audit exact REVE connector matches; never create or publish a tariff."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def offer_index(offers):
    exact = defaultdict(list)
    for offer in offers:
        meta, evses = offer.get("metadata") or {}, offer.get("evseIds")
        cid, station = meta.get("reveConnectorId"), meta.get("reveLocationId")
        if (meta.get("channel")=="operator_direct" and isinstance(cid,str) and cid
                and isinstance(station,str) and station and isinstance(evses,list)
                and len(evses)==1 and isinstance(evses[0],str) and evses[0]):
            exact[cid].append((station,evses[0]))
    return exact


def connector_binding(exact, connector, location):
    if location is None:
        return "missing_public_evse_binding"
    bindings = exact.get(connector, [])
    if not bindings:
        return "missing_reference_connector"
    if len(bindings)!=1:
        return "ambiguous_reference_connector"
    if bindings[0] != (location["stationId"],location["evseId"]):
        return "reference_station_or_evse_conflict"
    return "exact_reference_connector"


def inspect_energy(tariffs, *, source_contract_price_excludes_vat):
    """Recognize only one unconditioned EUR ENERGY component, with explicit VAT."""
    if not source_contract_price_excludes_vat:
        return "price_tax_contract_unverified", None
    if not isinstance(tariffs,list) or len(tariffs)!=1 or not isinstance(tariffs[0],dict):
        return "missing_or_multiple_tariffs", None
    t=tariffs[0]
    if t.get("currency")!="EUR":
        return "unsupported_currency", None
    if t.get("start_date_time") is not None or t.get("end_date_time") is not None:
        return "dated_rule_requires_validation", None
    elements=t.get("elements")
    if not isinstance(elements,list) or len(elements)!=1 or not isinstance(elements[0],dict):
        return "multiple_or_missing_elements", None
    e=elements[0]
    if e.get("restrictions") not in (None,{}):
        return "restriction_requires_validation", None
    components=e.get("price_components")
    if not isinstance(components,list) or len(components)!=1 or not isinstance(components[0],dict):
        return "multiple_or_missing_components", None
    c=components[0]
    if c.get("type")!="ENERGY":
        return "component_requires_validation", None
    if type(c.get("step_size")) is not int or c["step_size"]<=0:
        return "energy_step_unproven", None
    if c.get("vat") is None:
        return "vat_unproven", None
    if isinstance(c.get("price"),bool) or isinstance(c.get("vat"),bool):
        return "invalid_numeric_value", None
    try:
        price,vat=Decimal(str(c.get("price"))),Decimal(str(c["vat"]))
    except (InvalidOperation, ValueError):
        return "invalid_numeric_value", None
    if not price.is_finite() or not vat.is_finite() or price<0 or not 0<=vat<=100:
        return "invalid_numeric_value", None
    return "simple_energy_validated", {"pricePerKwhIncludingVat":str(price*(Decimal(1)+vat/100)),
                                        "energyStepWh":c["step_size"],"currency":"EUR"}
