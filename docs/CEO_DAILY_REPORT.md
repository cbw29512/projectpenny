# Daily CEO report — completed business day

Part of the open-book CEO journal. Show what actually happened yesterday
in America/New_York, including 23/25-hour daylight-saving days. A report
covers recorded Penny operations only, not every action outside the system.

## Data and review contract
Schema penny-ceo-daily-v1: day (ISO calendar date), start/end UTC epoch,
metrics: plans_requested, plans_delegated, plans_held, listings_saved,
internal_tasks_succeeded, internal_tasks_failed, internal_tasks_expired,
internal_tasks_canceled, suggestions_reviewed. Counts are recorded events,
not profit, sales or evidence that every successful inference delivered a
useful product. A plan and its delegated task can appear in separate counts;
never sum them into a total of accomplishments. No visitor text, identifiers,
raw results or finances. Financial reporting remains the existing independently
reviewed Vault projection.

Derive exact completed-day counts under the scheduler lock. Preview returns
a digest of the bounded report. The trusted operator confirms the digest
against current records and stores one immutable review per day. Cached
reads verify the schema, digest and current source; changed or invalid
evidence suppresses the report. A terminal withdrawal hides it. The next day
requires a new review; do not imply the report is current if not reviewed.
No automatic publication, inference, release authority or external transport.
The local candidate can be delivered by the existing outbound-only projection
architecture after hosting, freshness and privacy certification.
