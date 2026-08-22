# Database schema

## Milestone 1

PostgreSQL 18 + PostGIS 3.6 is authoritative. The only application migration is revision `0001`, which ensures the PostGIS extension exists. No users, properties, listings, inventory, booking or payment tables exist yet.

The absence of product tables is intentional: each domain adds schema only when its milestone establishes invariants, authorization rules and tests.
