"""Unit tests for cross-source deduplication and lowest-fee canonical selection."""

from aggregator.dedup import deduplicate_listings
from aggregator.models import Listing, SourceAttribution


def test_dedup_by_bbf_id_prefers_lowest_buyer_fee():
    axial_copy = Listing(
        canonical_id="ax-1",
        title="Profitable Commercial HVAC Contractor BBF-1253-13283",
        asset_class="main_street",
        sector="Building & Construction",
        sub_industry="HVAC Businesses",
        state="FL",
        asking_price=1_500_000,
        cash_flow=500_000,
        primary_source="axial",
        primary_url="https://axial.net/deal/999",
        sources=[
            SourceAttribution(
                source_id="axial",
                source_name="Axial",
                source_listing_id="999",
                url="https://axial.net/deal/999",
                buyer_fee_model="lehman_success_fee",
                buyer_fee_pct_est=4.5,
            )
        ],
    )
    broker_direct = Listing(
        canonical_id="dl-101",
        title="Commercial HVAC Contractor in Miami",
        asset_class="main_street",
        sector="Building & Construction",
        sub_industry="HVAC Businesses",
        state="FL",
        asking_price=1_500_000,
        cash_flow=500_000,
        primary_source="dealledger",
        primary_url="https://bizmls.com/cgi-bin/a-bus-d.asp?LIST_NUMBER=BBF-1253-13283",
        sources=[
            SourceAttribution(
                source_id="dealledger",
                source_name="Broker Direct (bizmls.com)",
                source_listing_id="101",
                url="https://bizmls.com/cgi-bin/a-bus-d.asp?LIST_NUMBER=BBF-1253-13283",
                buyer_fee_model="free_to_buyer",
                buyer_fee_pct_est=0.0,
            )
        ],
    )

    deduped, merged = deduplicate_listings([axial_copy, broker_direct])
    assert merged == 1
    assert len(deduped) == 1
    assert deduped[0].primary_source == "dealledger"
    assert len(deduped[0].sources) == 2
    assert deduped[0].sources[0].buyer_fee_pct_est == 0.0


def test_fuzzy_dedup_merges_same_state_price_and_title():
    a = Listing(
        canonical_id="a",
        title="High-Margin Laundromat with New Speed Queen Washers in Austin",
        asset_class="main_street",
        sector="Service Businesses",
        sub_industry="Laundromats & Coin Laundry",
        state="TX",
        asking_price=420_000,
        cash_flow=130_000,
        primary_source="s1",
        primary_url="https://broker1.example/1",
        sources=[SourceAttribution("s1", "Broker 1", "1", "https://broker1.example/1")],
    )
    b = Listing(
        canonical_id="b",
        title="High Margin Laundromat with New Speed Queen Washers Austin TX",
        asset_class="main_street",
        sector="Service Businesses",
        sub_industry="Laundromats & Coin Laundry",
        state="TX",
        asking_price=425_000,
        cash_flow=None,
        gross_revenue=310_000,
        primary_source="s2",
        primary_url="https://broker2.example/2",
        sources=[SourceAttribution("s2", "Broker 2", "2", "https://broker2.example/2")],
    )

    deduped, merged = deduplicate_listings([a, b])
    assert merged == 1
    assert len(deduped) == 1
    assert deduped[0].cash_flow == 130_000
    assert deduped[0].gross_revenue == 310_000
