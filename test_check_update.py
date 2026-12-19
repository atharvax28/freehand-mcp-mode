from freehand_mcp.check_update import newest, notice

PINNED = 'FreeHand@' + "a" * 40 + '"\nLABEL freehand.version="0.1.5"\n'


def test_reports_only_a_release_newer_than_the_pinned_one() -> None:
    assert notice(PINNED, "0.1.5") is None
    assert notice(PINNED, None) is None
    assert "0.1.10 is out" in (notice(PINNED, "0.1.10") or "")


def test_picks_the_highest_tag_by_number_and_skips_peeled_refs() -> None:
    listing = "x\trefs/tags/v0.1.9\nx\trefs/tags/v0.1.10\nx\trefs/tags/v0.2.0^{}\nx\trefs/tags/nightly\n"
    assert newest(listing) == "0.1.10"
