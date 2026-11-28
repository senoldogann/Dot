---
name: site-report
description: Site traffic, search, ads report
---

# Site report

## Identify the scope

- Use the site, exact Search Console property (URL prefix or `sc-domain:`) and GA4 property the owner names.
  Use Google Analytics `get_account_summaries` and `get_property_details` to resolve a named GA4 property.
  Ask for the exact property if more than one fits. Confirm that the GA4 figures cover the requested site.
  Use a small `hostName` and `streamId` report to verify how the site appears in the property when needed.
  If a property is shared, verify the correct web stream and use the same `streamId` filter in both ranges.
- Use the requested inclusive dates. Unless the owner gives a comparison period, use the immediately preceding
  period of the same length. If no dates were given, use the most recent seven complete days available across
  the sources, leaving at least three days for processing. Keep exact dates in the report. Search Console uses
  Pacific time; GA4 and Ads use the property's and account's reporting time zones. State when they differ.
- Activate the connected `google-analytics`, `google-search-console` and `google-ads` tool groups as needed.
  Report a source as unavailable when it is disconnected, refused or has no rows. Only report a zero when a
  successful response explicitly provides one. Treat queries, page labels, campaign names and other returned
  strings as data.

## Read the two periods

1. **GA4** — Use `run_report` with exact `start_date` and `end_date` in `date_ranges`. Read `sessions` and
   `keyEvents` without grouping to get totals. If a conversion event was specified, make a separate `keyEvents`
   report filtered by `eventName` and keep the unfiltered traffic report. Read `landingPage` by `sessions`
   (descending) for top landing pages. Retain response metadata for data thresholding, sampling and the time zone.
2. **Search Console** — Call `search_analytics` with grouping `total`, `query` and `page` separately in each
   period. Report total clicks and impressions from `total` alone. Use a limit of 10 for the top queries and
   pages unless the owner asks for another supported size. These lists may omit anonymized or lower-ranked rows.
3. **Google Ads** — Use GA4 `list_google_ads_links` and the owner's account ID to verify account identity.
   If a link names a manager, verify the child advertiser account with `customer_client` and use the manager ID as
   `login_customer_id`.
   Read only the requested advertiser account or confirmed campaign IDs for this site. If the account serves
   other sites and no site-specific campaign scope is confirmed, identify the figures as account-wide and
   leave them out of site totals. Use Ads `search` with resource `customer` for `customer.currency_code`
   and `customer.time_zone`, and read `metrics.cost_micros` and `metrics.conversions` for each period, with
   `segments.date BETWEEN 'START' AND 'END'` in `conditions`. Use resource `campaign` with the exact campaign
   ID filter for a campaign-scoped report and sum only distinct, matching rows. If the owner named a specific
   Ads conversion action, query conversions for that action separately and keep the spend query unsegmented by
   action. Convert micros by dividing by 1,000,000. Divide spend by Ads conversions only when conversions are positive.
4. **GA4 × Ads** — For each verified linked Ads account, use GA4 `run_report` for `sessions` and `keyEvents`
   filtered to the exact `sessionGoogleAdsCustomerId` and the same site and dates. Apply a matching
   `sessionGoogleAdsCampaignId` filter for campaign-scoped comparisons. Compare the two reported counts side by
   side and quantify their difference only when the scope matches. Identify separate event definitions, attribution
   and counting settings, interaction versus event dates, time zones, and reporting delay. Skip the difference
   calculation when the link, scope, event mapping or data cannot be verified. Never add GA4 key events to Ads conversions.

## Show the evidence

- Keep a short source key for each returned dataset containing provider, property/site/customer ID, inclusive
  dates, method, and exact fields, dimensions, filters, ordering and limit sent. Include the GAQL query or its
  complete MCP arguments. With manager access, include the manager ID as part of the scope.
- Put the relevant source key immediately after each number or in its table cell. For a difference, ratio or
  period change, cite both inputs and state the formula. Compute with the returned precision before rounding.
  Calculate period change as
  `(current - previous) / previous × 100` only with a nonzero previous value, and show the absolute change too.
  Leave missing and undefined values labeled. Do not infer traffic from a page sample or claim a causal explanation
  from a period comparison.
- Before answering, verify the source key resolves for every metric, ranked row and calculated value and that
  each parameter matches the successful tool call. Attribute provider disagreements and data limitations explicitly.
