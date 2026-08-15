"""Seed reference data.

Idempotent: safe to re-run on every start. Run with ``python -m app.seed``.

Country names are ISO 3166-1 identities, not customs rules — no tariff, duty, or HS
information is seeded anywhere in Phase 0.

**Supported destinations are declared here, in data.** V1 ships Jordan only. Adding a
destination means adding its code to ``SUPPORTED_DESTINATIONS`` and re-running the
seed; no application code changes.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Country

SUPPORTED_DESTINATIONS: frozenset[str] = frozenset({"JO"})

# (alpha2, alpha3, name_en, name_ar)
COUNTRIES: tuple[tuple[str, str, str, str], ...] = (
    ("JO", "JOR", "Jordan", "الأردن"),
    ("AE", "ARE", "United Arab Emirates", "الإمارات العربية المتحدة"),
    ("SA", "SAU", "Saudi Arabia", "المملكة العربية السعودية"),
    ("EG", "EGY", "Egypt", "مصر"),
    ("IQ", "IRQ", "Iraq", "العراق"),
    ("SY", "SYR", "Syria", "سوريا"),
    ("LB", "LBN", "Lebanon", "لبنان"),
    ("PS", "PSE", "Palestine", "فلسطين"),
    ("KW", "KWT", "Kuwait", "الكويت"),
    ("QA", "QAT", "Qatar", "قطر"),
    ("BH", "BHR", "Bahrain", "البحرين"),
    ("OM", "OMN", "Oman", "عُمان"),
    ("YE", "YEM", "Yemen", "اليمن"),
    ("LY", "LBY", "Libya", "ليبيا"),
    ("TN", "TUN", "Tunisia", "تونس"),
    ("DZ", "DZA", "Algeria", "الجزائر"),
    ("MA", "MAR", "Morocco", "المغرب"),
    ("SD", "SDN", "Sudan", "السودان"),
    ("MR", "MRT", "Mauritania", "موريتانيا"),
    ("SO", "SOM", "Somalia", "الصومال"),
    ("DJ", "DJI", "Djibouti", "جيبوتي"),
    ("KM", "COM", "Comoros", "جزر القمر"),
    ("TR", "TUR", "Türkiye", "تركيا"),
    ("IL", "ISR", "Israel", "إسرائيل"),
    ("IR", "IRN", "Iran", "إيران"),
    ("CN", "CHN", "China", "الصين"),
    ("HK", "HKG", "Hong Kong", "هونغ كونغ"),
    ("TW", "TWN", "Taiwan", "تايوان"),
    ("JP", "JPN", "Japan", "اليابان"),
    ("KR", "KOR", "South Korea", "كوريا الجنوبية"),
    ("IN", "IND", "India", "الهند"),
    ("PK", "PAK", "Pakistan", "باكستان"),
    ("BD", "BGD", "Bangladesh", "بنغلاديش"),
    ("LK", "LKA", "Sri Lanka", "سريلانكا"),
    ("SG", "SGP", "Singapore", "سنغافورة"),
    ("MY", "MYS", "Malaysia", "ماليزيا"),
    ("TH", "THA", "Thailand", "تايلاند"),
    ("VN", "VNM", "Vietnam", "فيتنام"),
    ("ID", "IDN", "Indonesia", "إندونيسيا"),
    ("PH", "PHL", "Philippines", "الفلبين"),
    ("US", "USA", "United States", "الولايات المتحدة"),
    ("CA", "CAN", "Canada", "كندا"),
    ("MX", "MEX", "Mexico", "المكسيك"),
    ("BR", "BRA", "Brazil", "البرازيل"),
    ("AR", "ARG", "Argentina", "الأرجنتين"),
    ("CL", "CHL", "Chile", "تشيلي"),
    ("GB", "GBR", "United Kingdom", "المملكة المتحدة"),
    ("IE", "IRL", "Ireland", "أيرلندا"),
    ("DE", "DEU", "Germany", "ألمانيا"),
    ("FR", "FRA", "France", "فرنسا"),
    ("IT", "ITA", "Italy", "إيطاليا"),
    ("ES", "ESP", "Spain", "إسبانيا"),
    ("PT", "PRT", "Portugal", "البرتغال"),
    ("NL", "NLD", "Netherlands", "هولندا"),
    ("BE", "BEL", "Belgium", "بلجيكا"),
    ("CH", "CHE", "Switzerland", "سويسرا"),
    ("AT", "AUT", "Austria", "النمسا"),
    ("SE", "SWE", "Sweden", "السويد"),
    ("NO", "NOR", "Norway", "النرويج"),
    ("DK", "DNK", "Denmark", "الدنمارك"),
    ("FI", "FIN", "Finland", "فنلندا"),
    ("PL", "POL", "Poland", "بولندا"),
    ("CZ", "CZE", "Czechia", "التشيك"),
    ("SK", "SVK", "Slovakia", "سلوفاكيا"),
    ("SI", "SVN", "Slovenia", "سلوفينيا"),
    ("HR", "HRV", "Croatia", "كرواتيا"),
    ("HU", "HUN", "Hungary", "هنغاريا"),
    ("RO", "ROU", "Romania", "رومانيا"),
    ("BG", "BGR", "Bulgaria", "بلغاريا"),
    ("RS", "SRB", "Serbia", "صربيا"),
    ("GR", "GRC", "Greece", "اليونان"),
    ("RU", "RUS", "Russia", "روسيا"),
    ("UA", "UKR", "Ukraine", "أوكرانيا"),
    ("GE", "GEO", "Georgia", "جورجيا"),
    ("AM", "ARM", "Armenia", "أرمينيا"),
    ("AZ", "AZE", "Azerbaijan", "أذربيجان"),
    ("KZ", "KAZ", "Kazakhstan", "كازاخستان"),
    ("UZ", "UZB", "Uzbekistan", "أوزبكستان"),
    ("AU", "AUS", "Australia", "أستراليا"),
    ("NZ", "NZL", "New Zealand", "نيوزيلندا"),
    ("ZA", "ZAF", "South Africa", "جنوب أفريقيا"),
    ("NG", "NGA", "Nigeria", "نيجيريا"),
    ("KE", "KEN", "Kenya", "كينيا"),
    ("ET", "ETH", "Ethiopia", "إثيوبيا"),
)


def seed_countries(db: Session) -> tuple[int, int]:
    """Insert or refresh country rows. Returns (created, updated)."""
    created = updated = 0
    existing = {
        country.alpha2: country for country in db.execute(select(Country)).scalars().all()
    }

    for alpha2, alpha3, name_en, name_ar in COUNTRIES:
        supported = alpha2 in SUPPORTED_DESTINATIONS
        country = existing.get(alpha2)
        if country is None:
            db.add(
                Country(
                    alpha2=alpha2,
                    alpha3=alpha3,
                    name_en=name_en,
                    name_ar=name_ar,
                    is_supported_destination=supported,
                )
            )
            created += 1
            continue

        if (
            country.alpha3 != alpha3
            or country.name_en != name_en
            or country.name_ar != name_ar
            or country.is_supported_destination != supported
        ):
            country.alpha3 = alpha3
            country.name_en = name_en
            country.name_ar = name_ar
            country.is_supported_destination = supported
            updated += 1

    return created, updated


def main() -> None:
    db = SessionLocal()
    try:
        created, updated = seed_countries(db)
        db.commit()
        print(
            f"Seeded countries: {created} created, {updated} updated, "
            f"{len(COUNTRIES)} total. "
            f"Supported destinations: {', '.join(sorted(SUPPORTED_DESTINATIONS))}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
