import unittest

from pricing_engine import (
    ComparableListing,
    DEFAULT_CONFIG,
    DemandContext,
    SubjectApartment,
    UnitEconomics,
    estimate_market_anchor,
    estimate_occupancy_probability,
    optimize_monthly_price,
    optimize_simple_listing,
    variable_cost_per_booked_night,
)


class PricingEngineTest(unittest.TestCase):
    def setUp(self):
        self.subject = SubjectApartment(
            city="Lahore",
            neighborhood="DHA phase 5",
            bedrooms=2,
            bathrooms=2,
            guest_capacity=4,
            furnishing_quality="premium",
            parking=True,
            self_check_in=True,
            amenities_score=32,
            rating=4.85,
            reviews=12,
        )
        self.comparables = [
            ComparableListing("DHA phase 5", 6000, 1, 2, 5.0, 3, 1, "non refundable", True, False, 20),
            ComparableListing("DHA phase 5", 10000, 2, 4, 4.9, 20, 1, "flexible", True, True, 30),
            ComparableListing("Gulberg", 13000, 2, 4, 4.8, 40, 1, "flexible", True, True, 34),
            ComparableListing("Bahria town", 5600, 1, 3, 5.0, 10, 1, "flexible", True, True, 27),
        ]
        self.economics = UnitEconomics(
            monthly_rent_pkr=180000,
            internet_pkr=8000,
            utilities_pkr=35000,
            maintenance_reserve_pkr=12000,
            furnishing_depreciation_pkr=25000,
            cleaning_pkr_per_turnover=2500,
            laundry_pkr_per_turnover=1200,
            consumables_pkr_per_booked_night=650,
            platform_fee_rate=0.15,
            discount_rate=0.05,
            avg_stay_nights=2,
            regulatory_risk_score=0.2,
            risk_penalty_pkr=10000,
        )

    def test_market_anchor_uses_relevant_comps(self):
        anchor = estimate_market_anchor(self.subject, self.comparables, DEFAULT_CONFIG)

        self.assertGreater(anchor, 9000)
        self.assertLess(anchor, 15000)

    def test_higher_price_lowers_booking_probability(self):
        demand = DemandContext(month=11, base_occupancy=0.30)
        low = estimate_occupancy_probability(9000, self.subject, demand, 11000, {
            "seasonality": {"11": 1.0},
            "lead_time": [{"max_days": 999, "multiplier": 1.0}],
            "quality_multiplier": {"premium": 1.14},
            "price_elasticity": 1.75,
            "min_occupancy_probability": 0.04,
            "max_occupancy_probability": 0.85,
        })
        high = estimate_occupancy_probability(15000, self.subject, demand, 11000, {
            "seasonality": {"11": 1.0},
            "lead_time": [{"max_days": 999, "multiplier": 1.0}],
            "quality_multiplier": {"premium": 1.14},
            "price_elasticity": 1.75,
            "min_occupancy_probability": 0.04,
            "max_occupancy_probability": 0.85,
        })

        self.assertGreater(low, high)

    def test_variable_cost_spreads_turnover_over_average_stay(self):
        self.assertEqual(variable_cost_per_booked_night(self.economics), 2500)

    def test_optimizer_returns_best_scenario_and_break_even(self):
        result = optimize_monthly_price(
            self.subject,
            self.economics,
            DemandContext(year=2026, month=11, base_occupancy=0.35, event_multiplier=1.1),
            self.comparables,
        )

        recommended = result["recommended"]
        self.assertIn("expected_monthly_profit_pkr", recommended)
        self.assertIn("break_even_occupancy", recommended)
        self.assertEqual(
            recommended["expected_monthly_profit_pkr"],
            max(row["expected_monthly_profit_pkr"] for row in result["scenarios"]),
        )

    def test_simple_listing_mode_builds_inputs_from_area_rooms_and_rent(self):
        result = optimize_simple_listing(
            area="DHA phase 5",
            bedrooms=2,
            monthly_rent_pkr=180000,
            comparables=self.comparables,
            month=11,
            furnishing_quality="standard",
        )

        self.assertEqual(result["market_summary"]["subject_neighborhood"], "DHA phase 5")
        self.assertGreater(result["recommended"]["nightly_price_pkr"], 0)
        self.assertIn("expected_monthly_profit_pkr", result["recommended"])


if __name__ == "__main__":
    unittest.main()
