# ADR-0033 — Household location and media privacy

Status: accepted

## Context

A household or remote-host stay has a different privacy risk from a public roadside service or commercial parking facility. Publishing precise residential coordinates, arrival instructions or verification-only evidence before a legitimate booking can create stalking, burglary and personal-safety risks.

## Decision

Public household-style stay discovery returns city/region/country plus neighbourhood-scale coarsened coordinates. Exact property address, exact coordinates and arrival instructions are available only through an authenticated confirmed-booking arrival projection.

Stay media uses the existing private quarantine/decode/re-encode pipeline. Media is explicitly `public` or `verification_only`; verification-only evidence is never returned by public APIs. EXIF and embedded metadata are stripped by canonical re-encoding.

Arrival details, exact household locations and verification-only media references are excluded from notification payloads, audit metadata and telemetry by default.

## Consequences

Public discovery remains useful without unnecessarily disclosing residential location. Future route planning must preserve this boundary and cannot treat private stays like public route-service POIs.
