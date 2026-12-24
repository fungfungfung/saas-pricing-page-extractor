# SaaS Pricing-Page & Competitor Offer Extractor (Diff-Ready)

Fast, zero-browser extractor for public SaaS `/pricing` pages — ideal for recurring competitor monitoring in **n8n, Make, Zapier, and CI/CD**.

## Extracted Fields
- `currencyDetected` (`USD`, `EUR`, `GBP`, etc.)
- `pricesFound`: structured price points (`raw`, `amount`, `currency`, `interval`)
- `minPrice` & `maxPrice` (paid base amounts)
- `hasFreeTier`, `hasEnterpriseCustom`, `hasAnnualToggle`, `annualDiscountPct`
- `planHeadings` & `planCount`
- **`pricingHash`** (deterministic 16-char SHA-256 of normalized offers & tiers — compare against yesterday's hash to trigger Slack/email alerts on any price change!)

Built by **F Labs** · Free single-URL checker: `https://eu-compliance-suite-api-w9d7.vercel.app/pricing-diff`
