# Page-view ownership

`analytics.js` sends one explicit Google page view for a visible document visit
and one for a visible Back/Forward cache return. Visibility and online callbacks
must not replay a recorded visit. Consent changes update consent without adding
a new page view. The independent first-party counter follows the same visit
lifecycle; its totals and Google visitor estimates are different metrics.

The Google stream must have **Page changes based on browser history events**
turned **off** under Enhanced measurement → Page views → Advanced settings.
`send_page_view: false` disables the initial config event only; it does not
suppress enhanced history events, including Google's cached-return feature.
Keep the other existing enhanced measurements and consent controls unchanged.

Verified and saved 5 December 2026 on property `549530905`, web stream
`15420299703`, measurement `G-QC9205V7V7` (shared with the Brief). Before the
repair the history setting was enabled. Reopening its editor after saving
confirmed it was unchecked. No billing, account, permission, API secret or paid
service was created or changed.

The incident was reproduced with the real Google tag: the explicit `/edu/`
cached-return event was followed by an automatic `/edu/index` event marked
`navigation_type=back_forward_cache`. Merely removing the explicit event was
rejected during testing because automatic cached-return delivery depends on
the tag's feature rollout. The repair retains explicit ownership and disables
the competing history trigger in the stream. Index aliases are normalised
before the tag loads while preserving the query, fragment and history state.

Repository Integrity and consent-only publication run the consent/lifecycle
regression tests. The Brief's daily **Verify live page-view tracking** workflow
also intercepts actual outgoing requests for all four sites and requires one
canonical Google view and one applicable first-party view on first load and
cached return. It writes no test traffic. A failure is an actionable tracking
regression; do not make duplicate events pass or infer historical totals from
one intercepted test.

Official contract: <https://developers.google.com/analytics/devguides/collection/ga4/views>
