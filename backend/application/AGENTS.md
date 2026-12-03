# Application use cases

Define typed commands, results and the ports used to read batches, score, persist, send digests, query details and call chat. Depend on domain rules and port interfaces. Implement import, reporting, settings, chat and retention orchestration here.

For each writing use case specify its transaction, allowed prior states, duplicate call behavior and observable failures. Stage external I/O outside short write transactions. Commit counts, inputs, batch checkpoint, incidents and pending digest together. Check APP-01, APP-02 and CHAT-01 with port doubles.
