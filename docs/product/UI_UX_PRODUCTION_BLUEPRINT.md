# NomadGrid UI/UX Production Blueprint

**Document status:** Proposed implementation specification  
**Product:** NomadGrid road-travel marketplace operating system  
**Audience:** Product, design, frontend, backend, QA, trust and operations  
**Last updated:** 2026-08-23

---

## 1. Executive direction

NomadGrid should not look like a generic accommodation marketplace or a dashboard template. Its strongest product idea is the **journey**: one trusted route connecting parking, stays, water, sanitation, fuel, mechanics, safety intelligence, communities and programs.

The interface should feel like **an Indian road atlas interpreted as premium spatial software from the modern AI era**. It combines the confidence and utility of highway signage, the warmth of travel editorial, cinematic 3D depth, fluid route intelligence and the clarity of a professional operations product. The result should be visually striking on first contact while remaining fast, legible and trustworthy during booking, payment and safety decisions.

### Product promise

> Plan the road ahead, know what fits your vehicle, and travel with verified support along the way.

### Experience principles

1. **Journey before inventory.** Start with where the traveller is going, then reveal useful resources along that route.
2. **Trust must be visible and explainable.** Never reduce trust to a vague badge. Show what was checked, when it was checked, and what is still unknown.
3. **Complexity appears only when needed.** New travellers see plain-language tasks; dimensions, provenance, policies and operational evidence are progressively disclosed.
4. **Maps and lists work together.** Every geographic result has synchronized map and list views, with a usable list-only fallback.
5. **The vehicle is part of the traveller profile.** Compatibility is a first-class decision signal, not a filter hidden deep in search.
6. **Privacy is communicated, not merely enforced.** Approximate residential locations and post-booking address access are explained at the moment they matter.
7. **One identity, clear workspaces.** Traveller, host, operator and moderator capabilities share an account but use distinct navigation and mental models.
8. **Calm in critical moments.** Payment, cancellation, safety and incident interfaces prioritize certainty over visual drama.
9. **Depth communicates meaning.** 3D, parallax, light and motion explain geography, progress, hierarchy and state; they are never random decoration.
10. **Spectacle scales to the device.** High-capability devices receive the complete spatial experience, while low-power, reduced-motion and no-WebGL modes retain the same information and premium composition.

### Primary success outcomes

- A first-time traveller can create a profile, add a vehicle and build a route in under 4 minutes.
- A traveller can understand why a place is compatible or incompatible without opening technical documentation.
- A user can distinguish verified facts, community evidence and stale information at a glance.
- A host can publish valid supply through a guided checklist without learning backend domain language.
- An operator can identify critical cases and their owner within 30 seconds.

---

## 2. Product audiences and jobs

### Traveller

**Primary job:** “Help me travel this route safely and confidently in my specific vehicle.”

Needs route planning, compatible parking, inclusive stays, route services, transparent pricing, bookings, trip packs, messages and useful local community information.

### Host

**Primary job:** “Help me publish and operate trustworthy parking or accommodation with minimal mistakes.”

Needs property setup, listing quality guidance, media, inventory, calendar, pricing, booking requests, guest communication, earnings summaries and verification status.

### Program operator

**Primary job:** “Help me publish a trustworthy travel program and clearly manage leads, referrals or marketplace bookings.”

Needs operator verification, program/departure management, capacity, responsibility labels, participant records and incident handling.

### Trust and operations staff

**Primary job:** “Show me what requires action, why it matters, and the safest next action.”

Needs verification queues, evidence comparison, safety moderation, incidents, refunds, pilot health, corridor readiness and auditable decisions.

---

## 3. Experience architecture

NomadGrid should have one public brand surface and three authenticated workspaces.

```text
Public web
  Home / Explore / Stays / Parking / Programs / Trust / Help
                        |
                   Sign in
                        |
       +----------------+----------------+
       |                |                |
Traveller app       Host studio      Operations console
Trips               Properties       Action queue
Explore             Listings         Verification
Bookings            Calendar         Safety & incidents
Messages            Reservations     Payments & refunds
Community           Messages         Corridor health
Profile & vehicles  Performance       Audit detail
```

Role switching belongs in the account menu. It must change the entire workspace shell rather than adding every role’s navigation into one crowded sidebar.

### Global route plan

| Surface | Route | Purpose |
| --- | --- | --- |
| Public | `/` | Brand, journey search and product explanation |
| Public | `/explore` | Map/list discovery around a place or route |
| Public | `/stays` | Inclusive stay discovery |
| Public | `/parking` | Vehicle-compatible parking discovery |
| Public | `/programs` | Tours, adventures, retreats and expeditions |
| Public | `/trust` | Verification, privacy and safety model |
| Auth | `/auth/*` | Sign in, callback and account recovery handoff |
| Traveller | `/app` | Contextual home and upcoming trip |
| Traveller | `/app/trips` | Saved and active trips |
| Traveller | `/app/trips/new` | Route creation |
| Traveller | `/app/trips/[id]` | Route workspace and corridor resources |
| Traveller | `/app/bookings` | Booking timeline and actions |
| Traveller | `/app/messages` | Booking and direct conversations, visibly separated |
| Traveller | `/app/community` | Task-oriented route/destination communities |
| Traveller | `/app/vehicles` | Vehicle profiles and measurements |
| Host | `/host` | Today view, tasks and business health |
| Host | `/host/properties` | Properties and listing setup |
| Host | `/host/listings/[id]` | Guided listing editor |
| Host | `/host/calendar` | Availability and pricing calendar |
| Host | `/host/reservations` | Requests, active stays and history |
| Host | `/host/messages` | Guest communication |
| Operator | `/operator/*` | Programs, departures, leads and participants |
| Operations | `/ops` | Prioritized action queue |
| Operations | `/ops/verification` | Revision/evidence review |
| Operations | `/ops/safety` | Alerts, reports and incidents |
| Operations | `/ops/finance` | Payment/refund exceptions |
| Operations | `/ops/corridors` | Activation evidence and stage gates |

---

## 4. Navigation model

### Public header

- Left: NomadGrid wordmark.
- Center: `Explore`, `Stays`, `Parking`, `Programs`, `How trust works`.
- Right: language selector, `List your place`, `Sign in`, and primary `Plan a trip` action.
- Mobile: compact wordmark, persistent `Plan` button and menu sheet.

### Traveller shell

- Desktop left rail: `Home`, `Trips`, `Explore`, `Bookings`, `Messages`, `Community`.
- Desktop utility area: notifications, help, workspace/account switcher.
- Mobile bottom bar: `Home`, `Trips`, center `Plan`, `Bookings`, `Inbox`.
- Route detail uses a temporary contextual rail for itinerary, saved resources and trip settings.

### Host shell

- Desktop left rail: `Today`, `Properties`, `Calendar`, `Reservations`, `Inbox`, `Performance`.
- A persistent setup-progress module appears until the first listing is published.
- Mobile prioritizes `Today`, `Calendar`, `Reservations` and `Inbox`.

### Operations shell

- Dense but calm left navigation with queue counts.
- Global search supports booking ID, listing ID, user ID, case ID and payment reference.
- Environment and role are always visible; irreversible actions require reason entry and confirmation.

---

## 5. Signature traveller experience

### 5.1 Public home

The first viewport is a **route composer**, not a marketing-only hero.

**Layout:**

- Full-width editorial landscape with subtle topographic line texture.
- Strong headline: “The road ahead, made knowable.”
- Origin, destination, dates and vehicle controls appear as one tactile route strip.
- Primary action: `Build my route`.
- Secondary action: `Explore nearby`.
- Below the fold: a horizontal “What your journey can include” route visualization connecting sleep, park, refill, repair and explore.

**Required content:** real trust explanations, featured corridor or destinations, inclusive-stay story, host proposition, and clear footer. Avoid fake booking counts, fake reviews or unsupported coverage claims.

### 5.2 Onboarding

Use a resumable 4-step flow with one question group per screen:

1. Identity essentials: display name and locale.
2. Travel mode: motorcycle, car, SUV, van, campervan or motorhome.
3. Vehicle fit: guided measurements with illustrated measurement points and examples.
4. Priorities: accessibility, pet travel, family, climate comfort and stay preferences. Optional and editable.

Never show “pilot subject,” authentication headers, raw latitude/longitude or backend role names. Show a clear explanation for every required vehicle measurement.

### 5.3 New trip composer

Desktop uses a 5/7 split: controls on the left and live route preview on the right. Mobile uses a full-screen step flow followed by the map.

Inputs support place autocomplete, current location with permission, recent places and map pin selection. Route options show distance, expected duration, route freshness and vehicle profile. The final action is `Create trip`, not “submit.”

### 5.4 Trip workspace

This is the product’s signature screen.

```text
+-------------------------------------------------------------------+
| Route title | Dates | Vehicle | Share | Download trip pack | ...  |
+------------------------+------------------------------------------+
| Journey timeline       | Interactive route map                    |
|                        |                                          |
| Start: Pune            |     [stay]       [fuel]                  |
|  82 km  Water          |  ======= route ========                  |
| 143 km  Verified stay  |         [safety]      [parking]          |
| 201 km  Fuel           |                                          |
| End: Goa               |                                          |
+------------------------+------------------------------------------+
| Filter chips: All | Stay | Park | Refill | Repair | Safety       |
+-------------------------------------------------------------------+
```

- Selecting a map marker highlights its timeline card and vice versa.
- Results are grouped by progress along the route, not arbitrary distance from one point.
- Each resource card explains route detour, status, freshness and compatibility.
- Safety alerts use restrained severity styling and explicit timestamps.
- `Save to trip` opens a stop-position chooser; it does not imply a booking.
- A stale route displays a non-blocking recalculation banner.

### 5.5 Search and discovery

Search uses a synchronized result list and map. Users can toggle `Along route` and `Near a place` modes. Filters use understandable labels: vehicle fit, dates, price, stay style, room/privacy, amenities, verified status, booking type and maximum detour.

Sorting defaults to `Best for this trip`, using deterministic explained factors. Offer `Lowest price`, `Shortest detour`, `Highest rated` and `Recently verified`. Never imply opaque AI ranking.

### 5.6 Listing detail

The page order must answer decisions in this sequence:

1. What is it and where approximately is it?
2. Does it fit my vehicle or guest needs?
3. What has been verified and how recently?
4. What will the experience be like?
5. What is available and what will it cost?
6. What are the rules, cancellation terms and booking mode?

Desktop has a media mosaic, a 2/3 content column and a sticky booking card. Mobile has a sticky bottom price/action bar. Residential stays show neighbourhood-scale location with a privacy callout: “Exact directions unlock after confirmation.”

The trust panel uses three layers:

- **Verified facts:** current approved revision and date.
- **Host declarations:** facts supplied by the host but not independently checked.
- **Traveller reports:** booking-backed review themes and current public evidence.

### 5.7 Checkout and booking

Use a short, distraction-free flow: review trip details, traveller/vehicle fit, price breakdown, cancellation policy, payment, confirmation. Server-authoritative totals must be refetched before payment.

Request-to-book and instant booking must look different:

- Instant: `Reserve` with immediate payment expectation.
- Request: `Send request`; explain the host response window and that payment/confirmation is not yet complete.

Confirmation should show one primary next action based on state: pay, wait for host, view arrival details, message host or add to trip.

### 5.8 Booking detail

Use a human-readable status timeline: requested, accepted, payment confirmed, upcoming, checked in, completed. Show exact address and arrival instructions only when backend authorization permits it. Group actions by urgency; destructive cancellation shows the server-generated refund quote before confirmation.

### 5.9 Messages and notifications

Booking conversations and community direct messages are separate tabs with different context banners. Booking chat always shows booking state and dates. Notification items link to the exact object and action, not merely a generic page.

### 5.10 Community and safety

Community is task-led, not an engagement feed. Entry points are `Ask for destination advice`, `Verify a local detail`, `Discuss a route alert`, `Plan a meetup`, and `Safety discussion`.

Safety submissions show a clear moderation state. Pending evidence must never visually resemble an approved public alert. Emergency UI must state that NomadGrid is not an emergency-dispatch service and present local emergency-call options where supported.

---

## 6. Host studio

### Host home

The default screen answers: what requires attention today, what is happening next, and what prevents the listing from earning.

- Priority task stack: booking requests, unread guest messages, verification changes and calendar gaps.
- Today/next seven days reservation timeline.
- Listing health: completeness, current verification, media processing and publication status.
- Business snapshot: confirmed value and occupancy trends, clearly labelled if payouts are not implemented.

### Guided listing editor

Replace large technical forms with a saved checklist:

1. Property and location.
2. Listing type and guest/vehicle capacity.
3. Access, privacy, sanitation and climate facts.
4. Photos with upload/processing states.
5. Availability and inventory.
6. Price and cancellation.
7. Verification review.
8. Publish.

Every section has `Not started`, `Needs attention`, `Ready`, or `Under review` status. Material changes explicitly warn that verification will be invalidated before the user saves.

### Calendar

Desktop supports month and multi-property views; mobile uses agenda/week views. Availability, price, pending requests, confirmed bookings and blocks use shape/icon differences as well as color. Batch editing shows a preview before applying.

### Reservation requests

Acceptance screens show dates, guest count, capacity conflict, price and response deadline. Do not expose unnecessary identity data. If another tentative request overlaps, explain that acceptance is subject to availability and transactional confirmation.

---

## 7. Operations console

Operations should use the same design tokens but a denser information language. It is a workbench, not a marketing surface.

### Action queue

- Default ordering: critical severity, SLA risk, then oldest.
- Saved views for verification, safety, payment, incident and corridor cases.
- Every row shows object, reason, age, severity, assignee and next action.
- Bulk actions are allowed only where policy permits identical decisions and audit reasons.

### Case detail

Use a three-column desktop layout: object summary, evidence/current-vs-proposed comparison, and decision panel. The decision panel remains sticky and requires a reason. Sensitive values are masked by default. Every mutation shows the expected downstream effect before confirmation.

### Corridor readiness

Present six production attestations as a readiness matrix with owner, evidence age and blocking status. Stage-gate metrics show definitions and time windows. Never turn metrics into an automatic activation button; activation remains a deliberate audited action.

---

## 8. Visual design system

### Design concept: Road Atlas Modernism

The visual identity should feel rooted in travel across India without using decorative clichés. Inspiration comes from road markings, survey maps, monsoon landscapes, laterite earth, highway wayfinding and printed field guides.

The digital expression is **cinematic but disciplined**: layered topography, dimensional route ribbons, atmospheric light, glass used only for floating navigation, tactile controls and editorial typography. It must not resemble a crypto landing page, a gaming HUD or a collection of generic glass cards.

### Colour tokens

| Token | Value | Purpose |
| --- | --- | --- |
| `--canvas` | `#F4F0E8` | Warm atlas-paper background |
| `--surface` | `#FFFCF6` | Primary cards and sheets |
| `--ink` | `#13201D` | Main text and dark controls |
| `--muted` | `#61706A` | Secondary text |
| `--line` | `#D9D5C9` | Dividers and borders |
| `--forest` | `#175C4C` | Primary brand/action |
| `--forest-hover` | `#10463A` | Primary hover |
| `--saffron` | `#E78324` | Route highlights and emphasis |
| `--lake` | `#2C7283` | Water, information and links |
| `--laterite` | `#A9442D` | Critical/destructive states |
| `--mustard` | `#D4A72C` | Warning and stale evidence |
| `--success` | `#287A54` | Confirmed/available states |

Colour is never the only state indicator. Map categories also use distinct marker shapes and icons.

### Typography

- **Display:** `Bricolage Grotesque`, variable, for headlines and expressive numerical moments.
- **UI/body:** `DM Sans`, variable, for controls, text and data.
- **Map/data:** `IBM Plex Mono`, sparingly, for route distances, coordinates in operations, IDs and timestamps.
- Load through `next/font` with Latin and required Indian-script subsets as localization expands.
- Body minimum 16 px; form controls minimum 16 px on mobile; line length 60–75 characters.

### Shape and depth

- Base radii: 8 px controls, 16 px cards, 24 px feature panels, full-pill only for tags/status.
- Borders carry information hierarchy; physically consistent ambient and key-light shadows establish spatial hierarchy for floating/sticky layers.
- Avoid a page full of identical rounded rectangles. Use open sections, dividers, route lines and editorial image crops to establish rhythm.
- Use a 4 px spacing base with primary steps at 8, 12, 16, 24, 32, 48, 64 and 96 px.
- Use a documented elevation scale from `0` to `5`; every level has one shadow, blur, border and z-index recipe.
- Perspective tilt is reserved for hero objects and selected discovery cards. Inputs, dense tables and critical actions remain geometrically stable.

### Spatial and 3D system

3D is a product layer with defined jobs, not a universal visual effect.

| Spatial element | Product purpose | Interaction | Fallback |
| --- | --- | --- | --- |
| 3D route terrain hero | Establish NomadGrid's route-first identity | Slow pointer/gyroscope response with bounded camera movement | Rendered poster with CSS route trace |
| Dimensional route ribbon | Show trip direction, elevation and progress | Camera follows selected journey segment | Standard 2D map polyline |
| Vehicle fit model | Explain height, width, length and clearance | Rotate, zoom and highlight the measured axis | Annotated SVG vehicle diagram |
| Stay/parking preview | Communicate access geometry where verified data exists | Toggle approach, entrance and parking views | Photo gallery plus measurements |
| Layered destination cards | Create depth between route stops | Small perspective response and light sweep on deliberate hover | Static elevated card |
| Booking success scene | Reinforce completion and next step | One short route-arrival animation | Static confirmation illustration |
| Operations network view | Explain corridor health only when spatial context helps | Select corridor or evidence node | Accessible table and 2D map |

#### 3D art direction

- Use stylized, low-poly terrain and route geometry rather than photorealistic worlds. This creates a distinct identity and controls GPU cost.
- Lighting follows a warm sunrise/sunset palette with forest shadows and saffron route highlights. Avoid neon-purple cyberpunk styling.
- Materials use restrained roughness, subtle paper grain and selective glass/transmission. Text is always rendered in semantic HTML, never embedded in WebGL.
- All 3D scenes have fixed camera bounds. Users cannot become lost in free-orbit controls.
- Scene assets use glTF/GLB, Draco or Meshopt geometry compression, KTX2/Basis textures, instancing and baked lighting where possible.
- One page may have one primary live canvas. Secondary dimensional visuals should use CSS transforms, video/poster assets or pre-rendered imagery.
- Never invent 3D property geometry that could mislead a booking decision. Access and clearance visuals must be based on host data or clearly labelled conceptual diagrams.

#### Progressive enhancement levels

- **Level A, cinematic:** WebGL available, capable GPU, full motion preference, adequate viewport and no data-saver signal. Enable live terrain, route ribbon, ambient particles and high-quality transitions.
- **Level B, balanced:** Reduce pixel ratio, shadows, particles, texture resolution and camera effects. Keep the route scene and core depth.
- **Level C, essential:** Use poster frames, SVG route animation and CSS elevation. No live 3D canvas.
- **Reduced motion:** No parallax, continuous camera movement, auto-rotation, particle drift or path-drawing dependency. Use short opacity changes or instant state updates.

The capability choice happens before loading heavy 3D modules. It must not use invasive device fingerprinting and should not change the product information available.

### Iconography and imagery

- Use one consistent outlined icon set with custom category icons for stay, parking, water, sanitation, repair, fuel, safety and programs.
- Photography should show real road contexts, diverse travellers, hosts and accommodations. Avoid overly polished resort-only imagery.
- Listing photos use truthful crops; never overlay text that hides material details.
- Topographic lines and route traces may create atmosphere at low contrast, but never interfere with legibility.

### Motion and transition language

The application should feel continuous: the route persists while the user moves from planning to discovery to booking. Transitions explain where an object came from and where it went.

- Route calculation: terrain settles, the route line draws once, and resource markers arrive in route order with a maximum 600 ms stagger window.
- Search-to-detail: the selected image, title and route-distance context visually carry into the detail page using a shared-element transition where browser support and accessibility allow it.
- Page navigation: major workspace regions use 240–420 ms directional transitions. Avoid full-page fade-to-white flashes.
- Sheets and dialogs: 180–240 ms spring movement with opacity and scale; focus moves only after the surface is interactive.
- Cards: hover may lift 4–8 px with at most 1.5 degrees of tilt and a light response. Touch uses no fake hover effect.
- Buttons: tactile press depth of 1–2 px; loading transitions preserve width and label context.
- Map/list selection: camera and list scroll coordinate without fighting user input.
- Success: one concise 700–1,200 ms signature animation, then the interface becomes still.
- Loading transitions preserve layout and use skeletons that resemble the final content.
- Continuous ambient loops are limited to one low-energy hero scene and pause when off-screen or when the tab is hidden.

#### Motion tokens

| Token | Duration | Use |
| --- | --- | --- |
| `--motion-instant` | 100 ms | Press, focus and tiny state response |
| `--motion-fast` | 180 ms | Tooltip, chip and simple control |
| `--motion-standard` | 280 ms | Card, panel and local layout change |
| `--motion-scene` | 420 ms | Page region and map/detail transition |
| `--motion-signature` | 900 ms | Route reveal and completion moment |

Use transform and opacity for high-frequency motion. Layout, filter and clip-path animation must be measured. Respect `prefers-reduced-motion` everywhere; no flow may depend on animation finishing.

---

## 9. Component system

Build primitives before pages. Components must support keyboard, touch, loading, error, disabled, selected and read-only states.

### Foundations

`Button`, `IconButton`, `Link`, `Input`, `Textarea`, `Select`, `Combobox`, `Checkbox`, `RadioGroup`, `Switch`, `DateRangePicker`, `FormField`, `Tooltip`, `Popover`, `Dialog`, `Drawer`, `Tabs`, `Toast`, `Skeleton`, `EmptyState`, `ErrorState` and `Pagination`.

### Product components

`RouteComposer`, `RouteMap`, `JourneyTimeline`, `CorridorMarker`, `ResourceCard`, `CompatibilityBadge`, `CompatibilityExplanation`, `TrustPanel`, `FreshnessLabel`, `PriceBreakdown`, `BookingStateTimeline`, `VehicleCard`, `ListingChecklist`, `MediaUploader`, `AvailabilityCalendar`, `CaseQueue`, `EvidenceDiff`, `DecisionPanel`, `SafetyAlert` and `OfflinePackStatus`.

### State language

- `Verified`: check-shield icon + verification date.
- `Host provided`: profile/document icon + plain-language qualifier.
- `Community evidence`: people icon + accepted observation count/date.
- `Fresh`: timestamp plus neutral status.
- `Stale`: clock-warning icon and exact last-confirmed date.
- `Compatible`: vehicle-check icon and explanation.
- `Unknown fit`: question icon and missing measurements.
- `Not compatible`: vehicle-x icon and specific blocking dimension or rule.

Avoid using “success” green for publication approval, payment success, compatible fit and operational freshness without accompanying labels; they are different concepts.

---

## 10. Responsive behaviour

Design mobile-first at 360 px and verify 390, 768, 1024, 1280 and 1440 px widths.

- Navigation becomes bottom navigation or a drawer, never a horizontally squeezed desktop header.
- Map/list desktop split becomes a view toggle on mobile; selected result opens a draggable bottom sheet.
- Sticky booking cards become bottom action bars with price and action.
- Tables become task cards or horizontal data regions only where comparison must be preserved.
- Multi-column forms become one field group per step.
- Touch targets are at least 44 × 44 px with 8 px separation.
- Critical actions remain reachable with one thumb but are separated from destructive actions.

---

## 11. Accessibility and inclusive design

Target **WCAG 2.2 AA** as a release requirement.

- Semantic landmarks, logical heading hierarchy and a working skip link on every shell.
- Full keyboard support with visible, high-contrast focus indication.
- Contrast: 4.5:1 normal text, 3:1 large text and meaningful UI boundaries.
- Inputs have persistent labels, descriptions and inline error association; placeholders are examples only.
- Validation summary receives focus after failed submission.
- Maps have an equivalent ordered result list and text route summary.
- Status changes use restrained `aria-live`; no repeated announcements during map movement.
- Dialog focus is trapped and restored correctly.
- Dates, currency and units use locale-aware formatting. Measurement entry supports metric first and conversion where useful.
- Avoid idiomatic English in critical flows. Prepare content keys for Hindi and regional-language expansion without concatenated phrases.
- Accessibility preferences and needs are private user data; request only what is needed for matching.

---

## 12. Content and UX writing

Voice is informed, warm and direct. Use verbs and outcomes rather than platform terminology.

| Avoid | Use |
| --- | --- |
| Submit query | Search this route |
| Create allocation | Reserve |
| Resource unavailable | These dates are no longer available |
| Verification invalidated | This change requires a new review |
| Compatibility unknown | Add your vehicle height to check fit |
| Error 409 | Another booking took these dates. Choose new dates. |
| Request pending_host | Waiting for the host, usually within 12 hours |

Every empty state explains why it is empty and offers one useful next action. Every error preserves entered data and gives a recovery path. Never blame the user.

---

## 13. Frontend production architecture

### Recommended stack

- Keep Next.js App Router, React, strict TypeScript and Tailwind CSS.
- Use Server Components by default; add Client Components only around interaction boundaries.
- Use the generated OpenAPI client as the typed network contract. Do not maintain parallel handwritten API response types.
- Add a schema-backed form layer for multi-step workflows and client validation while preserving server validation as authoritative.
- Add an accessible headless component foundation rather than hand-implementing dialog, popover and combobox behaviour.
- Use a provider-neutral map adapter so product components do not depend directly on one map vendor.
- Add Storybook or an equivalent isolated component workshop with accessibility checks and visual regression snapshots.

### Package strategy

Packages are added only with pinned versions, lockfile review, bundle measurement, licence review and a demonstrated product use. The implementation phase should validate current React and Next.js compatibility before installation.

| Concern | Preferred package | Boundary |
| --- | --- | --- |
| UI motion and layout transitions | `motion` | Default animation system; lazy-load advanced features |
| WebGL renderer | `three` | Direct low-level dependency used behind spatial components |
| React 3D scenes | `@react-three/fiber` | Client-only, dynamically imported, never in the critical server-render path |
| 3D helpers and asset loading | `@react-three/drei` | Import helpers individually; avoid broad convenience imports |
| Post-processing | `@react-three/postprocessing` | Optional hero-only enhancement; no effect without measured value |
| Map rendering | `maplibre-gl` through a provider-neutral React adapter | Lazy-loaded and replaceable; map does not own marketplace truth |
| Accessible primitives | `@radix-ui/react-*` primitives | Behaviour foundation styled entirely with NomadGrid tokens |
| Forms and validation | `react-hook-form` plus `zod` | Multi-step draft UX; backend remains authoritative |
| Icons | `lucide-react` plus custom NomadGrid SVGs | Tree-shaken imports; category system remains custom |
| Component development | `storybook` with accessibility addon | Required states and responsive stories |
| Automated accessibility | `axe-core` integration | CI support, supplemented by manual screen-reader testing |
| Runtime monitoring | approved web observability SDK | Scrubbed configuration; no private messages, exact sensitive locations or secrets |

Do not combine multiple full animation engines by default. `motion` owns interface animation; React Three Fiber owns canvas animation. Add GSAP only if a proven timeline requirement cannot be met cleanly, and document the bundle and licensing decision first. Smooth-scroll libraries are not a default dependency because they can damage native scrolling and accessibility.

### Proposed frontend structure

```text
apps/web/src/
  app/
    (public)/
    (traveller)/app/
    (host)/host/
    (operator)/operator/
    (operations)/ops/
    auth/
  components/
    ui/                 # accessible primitives
    navigation/         # workspace shells
    maps/               # provider-neutral map layer
    spatial/            # capability gate, canvas shell and 3D scenes
    motion/             # transitions, tokens and reduced-motion policy
    journey/
    marketplace/
    booking/
    host/
    operations/
  features/
    auth/
    trips/
    search/
    stays/
    parking/
    programs/
    community/
  lib/
    api/                # generated client wrapper and auth transport
    analytics/          # privacy-minimal typed events
    formatting/
    validation/
    capability/         # progressive enhancement without fingerprinting
  assets/
    models/             # optimized GLB assets and poster fallbacks
    textures/           # compressed textures with attribution metadata
  styles/
    tokens.css
    utilities.css
```

### Data and state rules

- URL search params own shareable filters, dates, map bounds and selected categories.
- Server state comes from the typed API; do not duplicate it into broad global client stores.
- Local component state owns temporary UI state such as drawers and draft selections.
- Mutations use idempotency keys where the API supports them and disable duplicate submission.
- Refetch server-authoritative prices, availability, route freshness and status before consequential actions.
- Route and search views should stream or progressively render shell, route and corridor resources.
- Authentication uses secure managed OIDC flows; production UI must never expose development subject controls.
- 3D components are dynamically imported after capability checks and viewport intent; server-rendered HTML and primary actions never wait for WebGL.
- Cross-route animation state contains presentation identifiers only. It must not become a second source of booking, route or payment truth.

### Spatial component architecture

`SpatialExperienceProvider` determines enhancement level and motion preference. `SpatialCanvas` owns renderer setup, pixel-ratio limits, visibility pausing, error recovery and context-loss handling. Individual scenes such as `RouteTerrainScene`, `VehicleFitScene` and `BookingArrivalScene` receive small serializable view models rather than raw domain objects.

Every live scene ships with a `poster` or semantic HTML/SVG equivalent in the same component contract. If WebGL initialization, model loading or rendering fails, the fallback replaces it without losing actions, copy or layout stability. Scene errors must never trigger the page-level error boundary.

### Error boundaries

Create route-level `loading.tsx`, `error.tsx` and `not-found.tsx`. Distinguish offline, timeout, unauthorized, forbidden, not found, conflict, rate limit and server failure. A correlation/request ID may appear under “Technical details” for support, never as the primary message.

---

## 14. Performance budgets

Measure on representative mid-range Android hardware and constrained mobile networks.

- Public landing and listing pages: LCP ≤ 2.5 s at p75.
- Interaction to Next Paint: ≤ 200 ms at p75.
- Cumulative Layout Shift: ≤ 0.1.
- Initial JavaScript for public marketing/listing routes: target ≤ 170 KB compressed, excluding a map loaded only on intent/visibility.
- The initial route must not include Three.js, React Three Fiber, map rendering or 3D model code. Load the spatial chunk after meaningful HTML is visible and the capability gate passes.
- First live hero scene: target ≤ 250 KB compressed JavaScript beyond the base route and ≤ 1.5 MB total initial scene assets on desktop. Mobile balanced mode targets ≤ 800 KB scene assets.
- Sustained live scene target: 50–60 FPS on reference desktop and ≥ 30 FPS on reference mid-range Android. Automatically step down quality after sustained frame degradation.
- Limit device pixel ratio to a measured maximum, pause the render loop when static/off-screen, dispose GPU resources on unmount and recover gracefully from WebGL context loss.
- Responsive listing images use modern formats, explicit dimensions and CDN transformations.
- Map SDK is lazy-loaded; list content remains useful before the map initializes.
- Fonts are subset, self-hosted through the framework and limited to necessary weights.
- Search inputs debounce network calls and cancel obsolete requests.
- Long result sets, calendars and queues use pagination or virtualization where measured need exists.

Performance budgets should fail CI when they regress beyond an agreed tolerance.

---

## 15. Privacy, security and safety UX

- Never expose exact residential coordinates, arrival instructions or private media before booking authorization allows it.
- Never render access tokens, provider secrets, webhook values or raw identity evidence in browser logs or telemetry.
- Mask sensitive operations data by default and log authorized reveal actions.
- Payment UI uses the provider’s secure collection boundary; NomadGrid does not collect raw card data.
- Server responses remain authoritative for roles and object ownership; hidden buttons are not authorization.
- External program responsibilities are explicit: “Paid to operator,” “Affiliate booking,” or “Protected by NomadGrid checkout.”
- Destructive and financial actions use a two-stage pattern: explain impact, then confirm with reason/details.
- Messages and incident descriptions are excluded from analytics payloads.
- Location permission is requested in context with a fallback to manual place search.

---

## 16. Analytics and product evidence

Track a small typed event vocabulary with no arbitrary payloads.

### Traveller funnel

`route_started`, `route_created`, `corridor_results_viewed`, `resource_saved`, `listing_viewed`, `availability_checked`, `checkout_started`, `booking_requested`, `payment_confirmed`, `trip_pack_created`.

### Host funnel

`host_setup_started`, `property_created`, `listing_section_completed`, `verification_submitted`, `listing_published`, `booking_request_responded`.

### Quality signals

- Route creation completion rate.
- Search zero-result rate by coarse corridor, never private exact location.
- Compatibility unknown rate and missing reason.
- Listing-to-availability-check rate.
- Checkout completion and conflict recovery.
- Host time to publish and verification rework rate.
- Operations case age, SLA risk and reopen rate.

Do not use vanity engagement metrics as the primary product score. The north-star candidate is **successful supported journeys**: trips with at least one useful verified route interaction or fulfilled booking, measured with a carefully reviewed definition.

---

## 17. Testing strategy

### Automated

- Unit tests for formatting, state mapping, compatibility explanations and reducers.
- Component tests for all interaction states and keyboard behaviour.
- Contract tests against generated API types and representative error payloads.
- Playwright coverage for onboarding, trip creation, search/filter, booking request, instant checkout handoff, cancellation quote, host publishing and case resolution.
- Automated accessibility checks on every key route, supplemented by manual testing.
- Visual regression at mobile, tablet and desktop widths for all major states.
- Spatial tests for enhancement-level selection, no-WebGL fallback, context loss, asset failure, tab visibility pausing and reduced-motion behaviour.
- Screenshot baselines for deterministic 3D scenes with fixed camera, seed, animation time and pixel ratio.
- Performance checks for home, search, listing detail and trip workspace.

### Manual release matrix

- Chrome, Edge, Firefox and Safari current major versions.
- iOS Safari and Android Chrome on real devices.
- Keyboard-only, screen reader, 200% zoom, reduced motion and high-contrast checks.
- WebGL enabled/disabled, low-end integrated GPU, data-saver mode, battery-conscious mobile mode and browser context-loss recovery.
- Slow network, offline recovery, expired auth, stale route, no results, payment failure and concurrent booking conflict.
- Long names, Indian address formats, INR formatting, translated expansion and missing media.

No feature is complete with only the happy path implemented.

---

## 18. Delivery plan

### Phase 0: Product and design foundation (1–2 weeks)

- Confirm brand direction and core traveller/host assumptions.
- Establish tokens, typography, icons, grid, shell and component workshop.
- Build a spatial proof of concept for route terrain and vehicle fit, including poster, reduced-motion and no-WebGL fallbacks.
- Benchmark the proposed motion/3D packages on reference devices before accepting them into the production bundle.
- Define API-to-UI state dictionaries and analytics contract.
- Prototype and test route composer, trip workspace and listing detail with 5–8 target users.

**Exit gate:** approved responsive prototypes, WCAG colour checks, component conventions, measured usability findings and a spatial performance prototype that meets Level A/B/C fallback requirements.

### Phase 1: Public discovery (2–3 weeks)

- Build public shell, home, trust page, map/list discovery and stay/parking detail.
- Replace latitude/longitude fields with place search and map interactions.
- Implement loading, empty, error and privacy states.
- Deliver the 3D route hero, cinematic public-page transitions and deterministic static fallbacks.

**Exit gate:** search and detail tasks pass usability tests; public performance budgets pass.

### Phase 2: Traveller core (3–4 weeks)

- Managed sign-in UI, onboarding and vehicles.
- Trip creation, trip workspace, corridor filters and offline-pack state.
- Deliver route-ribbon transitions, map/timeline continuity and the interactive vehicle-fit scene.
- Bookings, checkout states, messages and notifications.

**Exit gate:** end-to-end trip-to-booking journeys pass across mobile and desktop; no critical accessibility defects.

### Phase 3: Host studio (3–4 weeks)

- Host home, property/listing checklist, media, verification, calendar, pricing, requests and messages.
- Explicit revision invalidation and media-processing UX.

**Exit gate:** a new host can create compliant supply without assistance; concurrent and review states are tested.

### Phase 4: Community, programs and operations (3–5 weeks)

- Task-oriented communities, safety-alert states and direct messages.
- Program discovery and commerce-responsibility experiences.
- Operations queue, evidence review, incidents, finance exceptions and corridor readiness.

**Exit gate:** authorization/privacy review complete; operator workflows produce auditable decisions.

### Phase 5: Hardening and controlled launch (2 weeks)

- Real-device QA, performance optimization, observability, SEO, localization readiness and support content.
- Complete GPU profiling, asset compression, quality auto-scaling and WebGL recovery testing.
- Resolve all severity 1/2 defects and accessibility blockers.
- Run corridor-pilot evidence gates before enabling production geography.

The schedule assumes a focused team with one product designer, two frontend engineers, backend support and shared QA. A smaller team should preserve the sequence and reduce parallel scope rather than compressing quality gates.

---

## 19. Definition of production-grade UI

A screen is production-ready only when all applicable conditions are true:

- Real API integration uses generated types; no fixture-only paths remain.
- Loading, empty, partial, stale, unauthorized, forbidden, conflict and failure states are designed.
- Keyboard, screen-reader, zoom and mobile operation are verified.
- Privacy rules are visible in UX and enforced by the server.
- Actions are idempotent or protected against duplicate submission.
- Consequential values are server-authoritative and refreshed before mutation.
- Analytics is typed, minimal and free of sensitive content.
- Responsive visual regression and end-to-end tests pass.
- Performance stays within route budgets.
- Spatial effects pass capability, reduced-motion, context-loss and static-fallback requirements.
- Animation communicates hierarchy or state and never blocks task completion.
- Content is understandable without internal domain knowledge.
- Support and operations can identify failed requests using safe diagnostic references.

---

## 20. First implementation backlog

1. Replace Arial and the current minimal variables with the token, elevation, typography and motion foundations.
2. Prototype the spatial capability gate, `SpatialCanvas`, 3D route terrain and complete fallback path before scaling 3D usage.
3. Benchmark and then install the approved motion, 3D, accessible primitive, form and mapping packages with pinned versions.
4. Build public, traveller, host and operations shells with responsive animated navigation.
5. Build accessible primitives and product status components in isolation.
6. Replace raw coordinate search with a provider-neutral place/route composer.
7. Build the synchronized route map, dimensional route ribbon, journey timeline and corridor resource cards.
8. Build the interactive vehicle-fit explainer and its annotated SVG fallback.
9. Redesign stay detail around fit, trust, privacy, availability and booking.
10. Replace pilot development identity fields with managed sign-in and profile onboarding.
11. Build traveller trip and booking state timelines with continuity transitions.
12. Convert host supply forms into the guided listing checklist.
13. Convert operations pages into prioritized queues and evidence-based case details.
14. Add Storybook, accessibility automation, deterministic spatial snapshots, visual regression and performance budgets.
15. Validate the high-motion and reduced-motion experiences with target users before polishing secondary pages.

---

## 21. Final design decision

NomadGrid’s defensible UI is not a prettier grid of accommodation cards. It is the **living route workspace**: a spatial, cinematic view that explains what is available, what fits, what is trusted, what is stale and what action the traveller can safely take next. The visual system should create an immediate sense of technological ambition and travel possibility, while the interaction system remains precise enough for bookings, money, trust and safety.

This blueprint is the implementation baseline. Individual mockups may evolve through user testing, but the journey-first architecture, explicit trust model, privacy boundaries, workspace separation, accessibility requirements and production quality gates should remain stable unless evidence justifies a documented change.
