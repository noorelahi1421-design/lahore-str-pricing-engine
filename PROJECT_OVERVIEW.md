# Lahore Short-Term Rental Pricing Engine

## One-Line Summary

This project is a pricing engine for short-term rental apartments in Lahore. It recommends the nightly price that maximizes expected monthly profit after accounting for market demand, occupancy risk, platform fees, utilities, cleaning, rent, and regulatory risk.

## Problem

Short-term rental hosts often price apartments by copying nearby listings or guessing what feels reasonable. That can be misleading because the highest nightly rate is not always the most profitable rate.

A listing needs to answer two questions:

1. What price can I charge, and how will that affect occupancy?
2. Even if I can charge that price, does the apartment still make money after costs?

This engine answers both questions.

## Core Question

For a given apartment in Lahore, what nightly price maximizes expected monthly profit after rent, occupancy risk, platform fees, utilities, cleaning, and regulatory risk?

## Inputs

The engine takes these main inputs:

- Area or neighborhood, such as `DHA phase 5`, `Gulberg`, or `Bahria town`
- Number of bedrooms
- Monthly rent
- Month of the year
- Furnishing/listing quality
- Comparable listing data from Excel
- Cost assumptions such as utilities, internet, cleaning, laundry, consumables, platform fees, and risk penalty

## Outputs

For each apartment, the engine outputs:

- Market anchor nightly price
- Recommended nightly price
- Expected occupied nights
- Expected monthly profit
- Break-even occupancy
- Viability decision: whether the sub-lease makes sense under the assumptions

## Model Design

The engine has two layers.

### 1. Revenue Layer

The revenue layer estimates what the apartment can earn.

It uses comparable listings from the local market and adjusts for:

- neighborhood
- bedroom count
- guest capacity
- rating
- number of reviews
- amenities score
- parking
- self check-in
- listing quality
- seasonality
- price sensitivity

The engine then tests a range of possible nightly prices. For each price, it estimates booking probability. Higher prices generally reduce booking probability, while better quality, better amenities, and stronger demand months increase it.

### 2. Unit Economics Layer

The unit economics layer checks whether the apartment actually makes money.

The main formula is:

```text
Expected Monthly Profit =
  Expected Occupied Nights
  x (Net Revenue per Night - Variable Cost per Booked Night)
  - Fixed Monthly Costs
  - Risk Penalty
```

Where:

```text
Net Revenue per Night =
  Nightly Price
  - Discounts
  - Platform Fees
  - Taxes
```

And:

```text
Break-even Occupancy =
  Fixed Monthly Costs / (Contribution Margin per Occupied Night x Nights in Month)
```

If break-even occupancy is too high, the apartment is risky even if the nightly price looks attractive.

## Why This Is A Pricing Engine, Not Just A Script

The project does not simply predict one price from historical averages. It evaluates many possible prices and chooses the price that produces the highest expected profit.

That means the engine can say:

- charge this nightly price
- expect this many occupied nights
- expect this monthly profit or loss
- avoid this sub-lease if break-even occupancy is unrealistic

This makes it a decision engine, not only a price calculator.

## Example Demo Cases

### Case 1: DHA Phase 5, Two-Bedroom Premium Apartment

Inputs:

```text
Area: DHA phase 5
Bedrooms: 2
Monthly rent: PKR 180,000
Month: November
Quality: Premium
```

Output:

```text
Market anchor: PKR 18,069/night
Best nightly price: PKR 13,250
Expected occupied nights: 20.04
Expected monthly profit: PKR -95,875
Break-even occupancy: 95.1%
Sub-lease viable: NO
```

Interpretation:

The revenue potential exists, but the rent and cost structure are too heavy. The engine recommends not taking this sub-lease under the current assumptions.

### Case 2: Gulberg, One-Bedroom Standard Apartment

Inputs:

```text
Area: Gulberg
Bedrooms: 1
Monthly rent: PKR 120,000
Month: November
Quality: Standard
```

Output:

```text
Market anchor: PKR 13,724/night
Best nightly price: PKR 10,750
Expected occupied nights: 15.51
Expected monthly profit: PKR -98,379
Break-even occupancy: 93.4%
Sub-lease viable: NO
```

Interpretation:

The model suggests a lower price to protect occupancy, but the apartment still does not clear its fixed cost base.

### Case 3: Bahria Town, One-Bedroom Standard Apartment

Inputs:

```text
Area: Bahria town
Bedrooms: 1
Monthly rent: PKR 85,000
Month: November
Quality: Standard
```

Output:

```text
Market anchor: PKR 11,871/night
Best nightly price: PKR 9,750
Expected occupied nights: 14.51
Expected monthly profit: PKR -79,590
Break-even occupancy: 87.0%
Sub-lease viable: NO
```

Interpretation:

The lower rent improves the economics, but the expected occupancy and contribution margin are still not strong enough under the current assumptions.

## How To Demo It

Run the engine in interactive mode:

```bash
python3 pricing_engine.py --comparables "short term rentals data.xlsx" --interactive --config lahore_pricing_config.json
```

Or run a direct example:

```bash
python3 pricing_engine.py \
  --comparables "short term rentals data.xlsx" \
  --area "DHA phase 5" \
  --bedrooms 2 \
  --monthly-rent 180000 \
  --month 11 \
  --quality premium \
  --config lahore_pricing_config.json
```

## Data Source

The engine uses an Excel file of comparable short-term rental listings. The current data includes 150 Lahore listings with fields such as:

- neighborhood
- nightly price
- bedrooms
- guest capacity
- rating
- number of reviews
- minimum-night requirement
- cancellation policy
- parking
- self check-in
- amenities score

## Limitations

The current model uses competitor listed prices, not actual booked nights. Occupancy is modeled through assumptions and a price-response curve. This makes the engine useful for decision support, but it should be improved with real booking, occupancy, and revenue data if available.

## Future Improvements

- Add real occupancy data by neighborhood and bedroom count
- Add Islamabad and Karachi datasets
- Add event calendars for Eid, PSL, weddings, conferences, and holidays
- Add a simple web app or spreadsheet interface
- Add sensitivity tables for rent, occupancy, and platform fee assumptions
- Add automatic recommendations for maximum rent the operator should be willing to pay

## Presentation Script

I built a pricing engine for short-term rentals in Lahore. The goal is not just to estimate what nightly price is possible, but to find the price that maximizes expected monthly profit after costs and risk.

The engine has two layers. The first layer is the revenue layer, which uses comparable listings to estimate a market anchor and then models how different prices affect occupancy. The second layer is the unit economics layer, which subtracts platform fees, variable costs, fixed monthly costs, rent, and a risk penalty.

The key result is that the engine can recommend a nightly price and also tell us whether the apartment should be taken at all. In the sample cases, some apartments have reasonable market prices, but the rent and cost structure make the sub-lease unattractive. That is useful because the model is not just optimizing revenue; it is protecting profit.
