# FastAPI transport

Own route models and the HTTP mapping for the route families in specs/Spec.md. Map validated requests into application commands and queries. Keep session cookies, CSRF and public error translation at this boundary. Delegate storage, scoring and outbound chat operations.

Before adding a route, specify method, path, input and output types, authentication, invalid-input response, and effects on current clients. Pair API-01 and API-02 with a successful round trip. Include thread ownership, expiry, or credential changes where relevant.
