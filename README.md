# Lahore Short-Term Rental Pricing Engine

This is a Lahore-first pricing and unit-economics engine for Airbnb-style sub-lease decisions.

It answers:

> For a given apartment, what nightly price maximizes expected monthly profit after rent, occupancy risk, platform fees, utilities, cleaning, and regulatory risk?

## Model Structure

The engine has two layers.

### 1. Revenue Layer

Uses your comparable listing data to estimate a market anchor price for the apartment, then tests a grid of possible nightly prices.

For each candidate price:

```text
Booking Probability = Base Occupancy
  x Month Seasonality
  x Lead-Time Multiplier
  x Event Multiplier
  x Listing Quality Multiplier
  x Price Response
```

Price response falls as the candidate nightly price rises above the comparable market anchor.

### 2. Unit Economics Layer

For every price scenario:

```text
Expected Monthly Profit =
  Sum over all nights of:
    Booking Probability x (Net Nightly Revenue - Variable Cost per Booked Night)
  - Fixed Monthly Costs
  - Risk Penalty
```

Break-even occupancy is also calculated:

```text
Break-even Occupancy =
  Fixed Monthly Costs / (Contribution Margin per Occupied Night x Nights in Month)
```

If break-even occupancy is above 100%, the apartment is structurally unattractive under those assumptions.

## Files

- `pricing_engine.py` - core optimizer and CLI
- `subject_apartment.json` - example Lahore apartment
- `unit_economics.json` - example rent, fees, costs, and risk inputs
- `demand_context.json` - month, season, event, and occupancy assumptions
- `lahore_pricing_config.json` - model tuning assumptions
- `test_pricing_engine.py` - focused tests

## Your Data

The engine reads your workbook directly:

```text
/Users/noor/Desktop/short term rentals data.xlsx
```

The current workbook has 150 Lahore comparable listings with neighborhood, nightly price, bedroom count, guest capacity, rating, review count, minimum nights, cancellation policy, parking, self check-in, and amenities score.

## Run

Easy mode:

```bash
/Users/noor/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 pricing_engine.py \
  --area "DHA phase 5" \
  --bedrooms 2 \
  --monthly-rent 180000 \
  --month 11 \
  --quality premium \
  --config lahore_pricing_config.json
```

Interactive mode:

```bash
/Users/noor/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 pricing_engine.py --interactive --config lahore_pricing_config.json
```

Detailed JSON mode:

```bash
/Users/noor/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 pricing_engine.py \
  --area "DHA phase 5" \
  --bedrooms 2 \
  --monthly-rent 180000 \
  --month 11 \
  --quality premium \
  --config lahore_pricing_config.json \
  --json
```

Run tests:

```bash
/Users/noor/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m unittest
```

Old detailed-input mode still works:

```bash
/Users/noor/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 pricing_engine.py \
  --comparables /Users/noor/Desktop/short\ term\ rentals\ data.xlsx \
  --subject subject_apartment.json \
  --economics unit_economics.json \
  --demand demand_context.json \
  --config lahore_pricing_config.json
```

## Current Sample Result

Using the example DHA Phase 5 two-bedroom apartment and placeholder costs:

- Recommended nightly price: `PKR 13,500`
- Estimated market anchor: `PKR 18,607`
- Expected occupied nights in November: `23.43`
- Expected monthly profit: `-PKR 96,088`
- Break-even occupancy: `105.0%`

That means the example sub-lease does not work under the current rent/cost assumptions, even though the revenue layer finds a best price.

## Important Calibration Notes

- The workbook contains competitor listed prices, not actual booked occupancy. The occupancy curve is therefore an assumption, not learned from historical bookings yet.
- Replace `unit_economics.json` with real rent, utilities, cleaning, furnishing depreciation, staff, platform fee, tax, and risk assumptions before trusting decisions.
- Use `base_occupancy` in `demand_context.json` as the market-level occupancy assumption for the month. For Lahore, recent public benchmarks are roughly 24% to 30%, but better operators and premium units may exceed that.
- Add Islamabad and Karachi by feeding city-specific comparable data and city-specific seasonality/risk assumptions.
