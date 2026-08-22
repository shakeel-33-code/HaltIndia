# ADR-0013: PostGIS initial migration

Status: Accepted — Milestone 1

Alembic owns application migration history. Revision `0001` ensures PostGIS exists but its downgrade intentionally does not drop the extension because PostGIS is an infrastructure capability and dropping it can destroy dependent spatial objects. No marketplace tables are introduced in Milestone 1.
