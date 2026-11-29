# Bounded learning planner tick

Objective: select one unprocessed terminal experiment, even while another product
awaits human review. Reuse experiment_learning (unique event and task), the
scheduler transaction lock, existing inference gates, rest policy, queue limits
and the existing three-per-day learning cap. No new persistent queue or schema.

State flow: explicit Maker confirmation -> gate and busy checks -> current UTC
hour has no learning request -> oldest unlinked terminal event -> existing
learning admission -> normal inference -> quarantined candidate -> manual review.
No automatic approval, retry, external research, spend, or publication.

Trusted local operator command:
```sh
python -m penny.runtime.learning_cli --config PRIVATE_CONFIG next --reviewer-id REVIEWER_UUID --confirm
```

This is an operator tick only, not a provisioned unattended service. A future
service needs a dedicated restricted database identity, durable revocable
permission, tested audit and Maker-approved deployment; do not put operator
credentials in a timer. An empty queue or review backlog is not invented work.
