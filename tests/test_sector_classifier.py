"""The "General" Companies rows: which are businesses, and in what sector."""
from backend.app.services.analytics import sector_summary
from backend.app.services.sector_classifier import (
    CIVIL, COMPANY, NOT_ENTITY, PUBLIC, UNRESOLVED, classify,
)
import pytest


@pytest.mark.parametrize("name,sector", [
    ("Wema Bank", "Banking"),
    ("Stanbic IBTC Bank", "Banking"),
    ("FCMB Group Archives", "Banking"),          # tag-page suffix dropped
    ("Alert Microfinance Bank", "Banking"),
    ("Quidax", "Fintech"),
    ("Lasaco Assurance Plc", "Insurance"),
    ("the Dangote Petroleum Refinery", "Oil & Gas"),
    ("LONDON Seplat Energy Plc", "Oil & Gas"),
    ("Eko Electricity Distribution Company", "Power"),
    ("Transafam Power Limited", "Power"),
    ("Dana Air", "Aviation"),
    ("IHS Towers", "Telecoms"),
    ("Ibotta Inc", "Technology"),
    ("Cadbury Nigeria", "Manufacturing"),
    ("Julius Berger", "Construction"),
    ("Odu'a Investment", "Investment"),
    ("the Nigerian Exchange", "Financial Markets"),
])
def test_businesses_get_a_sector(name, sector):
    assert classify(name) == (COMPANY, sector)


@pytest.mark.parametrize("name,kind", [
    ("CBN", PUBLIC),
    ("the Central Bank of Nigeria", PUBLIC),
    ("the Central Bank of Nigerias No Objection", PUBLIC),  # not a bank to count
    ("The Rivers State House of Assembly", PUBLIC),
    ("Bank of Industry", PUBLIC),
    ("the Nigerian Maritime Administration and Safety Agency", PUBLIC),
    ("Supreme Court", PUBLIC),
    ("the Peoples Democratic Party", CIVIL),
    ("PENGASSAN", CIVIL),
    ("The Manufacturers Association of Nigeria", CIVIL),
    ("Wigwe University", CIVIL),
    ("N20 million", NOT_ENTITY),
    ("N1.93 trillion", NOT_ENTITY),
    ("IMF urges Nigeria", NOT_ENTITY),
    ("Best Digital Bank for Consumers 2026", NOT_ENTITY),   # an award, not a bank
    ("Commonwealth Games 2026:", NOT_ENTITY),
    ("Indigenous Capacity Are Redefining Nigeria’s Energy Industry", NOT_ENTITY),
    ("the Trans-Saharan Gas Pipeline", NOT_ENTITY),          # a project
    ("con la finalidad de canalizar el dinero d", NOT_ENTITY),
    ("Tinubu", NOT_ENTITY),
    ("Kano", NOT_ENTITY),
    ("Akangbe", NOT_ENTITY),                                 # a person in the coverage
    ("Dr Taiwo Afolabi", NOT_ENTITY),                        # a title marks a person
    ("Ajax", CIVIL),                                         # a club, not a Nigerian business
    ("Kano’s", NOT_ENTITY),                                  # a possessive cut from a headline
    ("Okoro Blessing Nkiruka Archives", NOT_ENTITY),         # a tag page for a person
    ("Irabor, Dickson, Others", NOT_ENTITY),                 # a list of names
    ("Chidi Amuta’s ‘Abuja", NOT_ENTITY),
    ("400bn Airtime Credit Market", NOT_ENTITY),
    ("BOA", UNRESOLVED),                                     # nothing says what it is
    ("Westpaq International", UNRESOLVED),
])
def test_what_is_not_a_business_is_kept_out(name, kind):
    assert classify(name)[0] == kind


def test_a_possessive_of_a_known_company_keeps_its_sector():
    assert classify("Aradel’s") == (COMPANY, "Oil & Gas")
    assert classify("FCMB Group Archives") == (COMPANY, "Banking")


def test_a_registered_form_is_a_company_even_with_no_sector():
    assert classify("Calvados Global Services Limited") == (COMPANY, None)


def test_summary_infers_only_for_general_rows_and_counts_the_rest():
    rows = [
        {"Company": "Wema Bank", "Industry": "General", "Mention Count": 3, "Risk Level": "Low"},
        {"Company": "Sterling Bank", "Industry": "", "Mention Count": 1, "Risk Level": "High"},
        {"Company": "Access Bank", "Industry": "Banking", "Mention Count": 5, "Risk Level": "Low"},
        # An extracted industry is never second-guessed.
        {"Company": "Dangote Cement", "Industry": "Conglomerate", "Mention Count": 2, "Risk Level": "Low"},
        {"Company": "CBN", "Industry": "General", "Mention Count": 9, "Risk Level": "Critical"},
        {"Company": "N20 million", "Industry": "General", "Mention Count": 1, "Risk Level": "Critical"},
        {"Company": "PDP", "Industry": "General", "Mention Count": 2, "Risk Level": "Medium"},
        {"Company": "Westpaq International", "Industry": "General", "Mention Count": 1, "Risk Level": "Low"},
    ]
    out = sector_summary(rows)
    assert out["classified"] == {"inferred": 2, "company_no_sector": 0, "public": 1, "civil": 1,
                                 "not_entity": 1, "unresolved": 1}
    by = {s["industry"]: s for s in out["sectors"]}
    assert by["Banking"]["companies"] == 3 and by["Banking"]["inferred"] == 2
    assert by["Banking"]["risk"] == {"Low": 2, "High": 1}
    assert by["Conglomerate"]["inferred"] == 0
    # Only the name nothing could place stays General; CBN's Critical is gone.
    assert by["General"]["companies"] == 1 and by["General"]["risk"] == {"Low": 1}
