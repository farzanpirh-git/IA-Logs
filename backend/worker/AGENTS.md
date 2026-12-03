# Batch worker entry points

Map archive discovery and SQS notification envelopes to the same import command. Keep queue receipt and acknowledgement here. Delegate overlap decisions, incident updates and transaction management to the application use case. Run pending digest delivery independently.

Specify handling of bad envelopes, transient reads, rollback, a durable held outcome, and redelivery after a lost acknowledgement. Use WORKER-01 and APP-01. Exercise local import through the normal command with ACCEPT-01.
