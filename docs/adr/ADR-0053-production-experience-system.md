# ADR-0053 — Production experience system

## Decision

NomadGrid will use one shared production experience system across the public traveller product and operator workspaces while preserving different information density for each context.

The public experience is route-first. Primary navigation exposes journey planning, stays, bookings, safety and membership; operator and pilot controls are not mixed into the traveller's primary navigation. Journey planning progressively discloses vehicle and advanced pilot controls instead of presenting every persona with the full internal control surface.

Visual depth is implemented as progressive enhancement with CSS transforms, SVG route scenes and `motion/react`. Pointer-capable devices receive restrained perspective tilt and parallax; touch devices remain direct-manipulation first. `prefers-reduced-motion` disables non-essential motion. Critical booking, payment, trust and safety facts never depend on animation or 3D state to be readable.

The experience layer keeps the existing semantic HTML and server-owned transaction model. It adds shared visual tokens, responsive navigation, a mobile quick-action dock, global loading/error/not-found states, dimensional cards, route visualization and higher-quality information hierarchy. High-stakes operator surfaces favor legibility over decorative motion.

## Why

NomadGrid spans multiple traveller personas and several marketplace domains. A flat collection of milestone/admin pages creates cognitive overload and exposes implementation vocabulary to travellers. The product proposal calls for adaptive persona/trip-intent behavior with progressive disclosure and layered trust rather than a single generic verification badge.

## Performance and accessibility constraints

- no required WebGL or GPU-heavy 3D engine for core navigation or checkout;
- transform/opacity animation only for the main interactive depth effects;
- reduced-motion support is mandatory;
- route and trust information remains textually available;
- keyboard focus, skip navigation and accessible labels remain first-class;
- mobile actions do not require hover;
- dynamic stay media continues to use API-sanitized URLs rather than arbitrary third-party asset hosts.

## Consequences

The interface can feel dimensional and premium without making route planning, checkout or safety dependent on cinematic effects. Future native 3D assets may be added behind the same progressive-enhancement boundary, but they must not become a prerequisite for completing a journey or transaction.
