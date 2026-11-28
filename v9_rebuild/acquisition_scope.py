"""Historical archive-only jobs with verified replay contracts."""

ARCHIVED_REPLAYS = frozenset({
    "BE:final_gap_archive",
    "CH:ail_emoti",
    "CH:cpi_finalization",
    "CH:ebs_closeout",
    "CH:ebs_ecarup",
    "CH:iwb_basel",
    "CH:plenitude_closeout",
    "FR:canonical",
    "FR:electra_residual_audit",
    "FR:treated_reliability",
    "GB:midhope_verified",
    "MA:kilowatt_reconcile",
    "MA:kilowatt_tariff_overlay",
})

# The job definition at this immutable head pins and verifies both the
# downloaded GitHub ZIP and its uncompressed OICP response before execution.
SWISS_REPLAY_HEAD = "69c7d4a5a87a6ae2f72f454b2e2f2d3ad8e4dfac"
SWISS_NATIONAL_PARENT = {
    "runId": 44909322062,
    "artifactId": 14709390954,
    "zipSha256": "8519deb75ac74e3da6ad2aaf0275184f827a0d0365736761b8cb217f4232d377",
    "responseSha256": "8aa2d9e61412c8d034307617f34dd47119e24ae51eeffc128ea75dbc5635334c",
}
SWISS_REPLAY_SOURCES = frozenset({
    "CH:fastned_official", "CH:ewo_ecarup", "CH:tae_matterhorn",
    "CH:plenitude_official", "CH:shell_evpass", "CH:cci_move", "CH:soc_move", "CH:mmn_move",
})


def pinned_parent(source, head):
    if head == SWISS_REPLAY_HEAD and source in SWISS_REPLAY_SOURCES:
        return SWISS_NATIONAL_PARENT
    if head == "c38e32c6ede4816e2a2d8166b1d0e94ef4cb774e" and source == "CH:ecarup_owner":
        return SWISS_NATIONAL_PARENT
    if head == "ae1c832e06c41b09ca1415bf93a6f2fdc6a741ff" and source == "CH:ecarup_coordinate":
        return SWISS_NATIONAL_PARENT
    if head == "f2bb0409f5bbf3481d89ecd36146f202abf5d1fa" and source == "CH:ecarup_finalization":
        return SWISS_NATIONAL_PARENT
    return None
