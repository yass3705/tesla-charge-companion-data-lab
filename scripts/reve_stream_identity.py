"""Resolve REVE stream connector rows to one public EVSE, never to a price."""
from collections import defaultdict


def resolve(tariffs, statuses, sites):
    tariffs = tuple(tariffs)
    by_public = defaultdict(list)
    by_internal = defaultdict(set)
    connector_occurrences = defaultdict(int)
    for station in sites:
        for evse in station[8]:
            if isinstance(evse[0],str) and evse[0]:
                by_public[evse[0]].append(station[0])
    for row in statuses:
        internal, public = row.get("id"), row.get("evse_id")
        if isinstance(internal,str) and internal and isinstance(public,str) and public:
            by_internal[internal].add(public)
    for row in tariffs:
        connector = row.get("connector_id")
        if isinstance(connector, str) and connector:
            connector_occurrences[connector] += 1
    for row in tariffs:
        connector, internal = row.get("connector_id"), row.get("evse_id")
        if not isinstance(connector,str) or not connector or not isinstance(internal,str) or not internal:
            yield connector, "malformed_identity", None
            continue
        if connector_occurrences[connector] != 1:
            yield connector, "ambiguous_connector", None
            continue
        hits = by_internal[internal]
        if len(hits) != 1:
            yield connector, ("ambiguous_internal" if hits else "no_internal_status"), None
            continue
        public = next(iter(hits))
        stations = by_public[public]
        if len(stations) != 1:
            yield connector, ("ambiguous_public_evse" if stations else "no_static_evse"), None
            continue
        yield connector, "unique_public_evse", {"stationId":stations[0],"evseId":public}
