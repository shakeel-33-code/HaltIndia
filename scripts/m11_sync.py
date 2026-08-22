from pathlib import Path


def replace_once(text: str, old: str, new: str) -> str:
    if old not in text:
        return text
    return text.replace(old, new, 1)


migration = Path("backend/alembic/versions/0011_inclusive_stays.py")
text = migration.read_text()
text = text.replace(
    '''    op.execute("ALTER TABLE bookings ADD CONSTRAINT ck_bookings_status CHECK (
      status IN ('pending_payment','confirmed','cancelled','expired')
    )")''',
    '''    op.execute(
        "ALTER TABLE bookings ADD CONSTRAINT ck_bookings_status "
        "CHECK (status IN ('pending_payment','confirmed','cancelled','expired'))"
    )''',
)
text = text.replace(
    '''    op.execute("ALTER TABLE inventory_allocations ADD CONSTRAINT ck_allocation_state CHECK (
      state IN ('active','released')
    )")''',
    '''    op.execute(
        "ALTER TABLE inventory_allocations ADD CONSTRAINT ck_allocation_state "
        "CHECK (state IN ('active','released'))"
    )''',
)
marker = (
    "        ALTER TABLE booking_price_snapshots ADD CONSTRAINT "
    "ck_price_snapshot_resource_type\n"
    "          CHECK (resource_type IS NULL OR resource_type IN ('parking','stay'));\n"
)
if "billing_unit IN ('flat','hour','day','night')" not in text:
    addition = marker + (
        "        ALTER TABLE booking_price_snapshots DROP CONSTRAINT "
        "ck_booking_price_billing_unit;\n"
        "        ALTER TABLE booking_price_snapshots ADD CONSTRAINT "
        "ck_booking_price_billing_unit\n"
        "          CHECK (billing_unit IN ('flat','hour','day','night'));\n"
    )
    if marker not in text:
        raise RuntimeError("price snapshot migration marker missing")
    text = text.replace(marker, addition, 1)

outbox_marker = (
    '    op.execute("""\n'
    "        CREATE OR REPLACE FUNCTION nomadgrid_booking_outbox() RETURNS trigger AS $$"
)
if "trg_parking_bookable_resource" not in text:
    trigger_sql = '''    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_register_parking_resource() RETURNS trigger AS $$
        BEGIN
          INSERT INTO bookable_resources (id,resource_type,property_id,created_at)
          VALUES (NEW.id,'parking',NEW.property_id,NEW.created_at)
          ON CONFLICT (id) DO NOTHING;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_parking_bookable_resource
          AFTER INSERT ON parking_listings FOR EACH ROW
          EXECUTE FUNCTION nomadgrid_register_parking_resource();

        CREATE UNIQUE INDEX uq_stay_quality_followups_stay
          ON stay_quality_followups (stay_id);

        CREATE OR REPLACE FUNCTION nomadgrid_stay_cancellation_refund() RETURNS trigger AS $$
        DECLARE allocation uuid;
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status='processed' THEN
            UPDATE booking_cancellations
               SET status='completed', completed_at=now()
             WHERE refund_id=NEW.id AND status<>'completed';
            IF FOUND THEN
              SELECT allocation_id INTO allocation
                FROM bookings WHERE id=NEW.booking_id FOR UPDATE;
              UPDATE bookings
                 SET status='cancelled',
                     cancelled_at=COALESCE(cancelled_at,now()),
                     updated_at=now()
               WHERE id=NEW.booking_id AND status='confirmed';
              UPDATE inventory_allocations SET state='released'
               WHERE id=allocation AND state='active';
            END IF;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_stay_cancellation_refund
          AFTER UPDATE OF status ON refunds FOR EACH ROW
          EXECUTE FUNCTION nomadgrid_stay_cancellation_refund();
    """)

'''
    if outbox_marker not in text:
        raise RuntimeError("booking outbox migration marker missing")
    text = text.replace(outbox_marker, trigger_sql + outbox_marker, 1)

if "DROP TRIGGER IF EXISTS trg_stay_cancellation_refund" not in text:
    text = text.replace(
        "def downgrade() -> None:\n",
        '''def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stay_cancellation_refund ON refunds")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_stay_cancellation_refund()")
    op.execute("DROP TRIGGER IF EXISTS trg_parking_bookable_resource ON parking_listings")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_register_parking_resource()")
''',
        1,
    )
migration.write_text(text)

reviews = Path("backend/src/nomadgrid/reviews/router.py")
reviews.write_text(
    reviews.read_text().replace(
        "ON CONFLICT (first_review_id) DO NOTHING",
        "ON CONFLICT DO NOTHING",
    )
)

bridge = Path("backend/src/nomadgrid/stays/booking_bridge.py")
text = bridge.read_text()
if "from zoneinfo import ZoneInfo" not in text:
    text = text.replace(
        "from uuid import UUID, uuid4\n",
        "from uuid import UUID, uuid4\nfrom zoneinfo import ZoneInfo\n",
        1,
    )
text = text.replace(
    '"p.maximum_nights,s.id FROM stay_inventory_details d "\n'
    '                "JOIN inventory_units i ON i.id=d.inventory_unit_id "\n'
    '                "JOIN stay_listings s ON s.id=i.resource_id JOIN stay_policies p ON p.stay_id=s.id "',
    '"p.maximum_nights,s.id,prop.timezone FROM stay_inventory_details d "\n'
    '                "JOIN inventory_units i ON i.id=d.inventory_unit_id "\n'
    '                "JOIN stay_listings s ON s.id=i.resource_id JOIN stay_policies p ON p.stay_id=s.id "\n'
    '                "JOIN properties prop ON prop.id=s.property_id "',
)
text = text.replace(
    'nights = max(1, (hold["ends_at"].date() - hold["starts_at"].date()).days)',
    'zone = ZoneInfo(str(stay["timezone"]))\n'
    "        nights = max(\n"
    "            1,\n"
    '            (hold["ends_at"].astimezone(zone).date() - '
    'hold["starts_at"].astimezone(zone).date()).days,\n'
    "        )",
)
text = text.replace(
    'amount_minor=quote.refund_minor,\n'
    "            currency=quote.currency,\n"
    '            idempotency_key=f"stay-cancel:{idempotency_key}",\n'
    '            reason="stay_cancellation",',
    'amount_minor=quote.refund_minor,\n'
    '            idempotency_key=f"stay-cancel:{idempotency_key}",\n'
    '            notes={"booking_id": str(booking_id), "reason": "stay_cancellation"},',
)
text = text.replace(
    'if row["hold_id"] != payload.hold_id or row["vehicle_id"] != payload.vehicle_id:',
    "if (\n"
    '            row["hold_id"] != payload.hold_id\n'
    '            or row["vehicle_id"] != payload.vehicle_id\n'
    '            or row["guest_count"] != payload.guest_count\n'
    "        ):",
)
bridge.write_text(text)

stays = Path("backend/src/nomadgrid/stays/router.py")
text = stays.read_text()
old = (
    'failures = [] if facts is None else quality_failures(StayQualityTier(str(row["quality_tier"])), facts)\n'
    "    if approved and (facts is None or failures):"
)
new = '''if (
        facts is not None
        and approved
        and row["quality_tier"] == "managed"
        and payload.business_verified
    ):
        facts = QualityFacts(
            secure_access=facts.secure_access,
            sleeping_area_clean=facts.sleeping_area_clean,
            sanitation_usable=facts.sanitation_usable,
            room_privacy=facts.room_privacy,
            bathroom_privacy=facts.bathroom_privacy,
            climate_comfort=facts.climate_comfort,
            local_support_available=facts.local_support_available,
            limitations=facts.limitations,
            business_verification_state="verified",
            arrival_instructions=facts.arrival_instructions,
        )
    failures = [] if facts is None else quality_failures(
        StayQualityTier(str(row["quality_tier"])), facts
    )
    if approved and (facts is None or failures):'''
if old in text:
    text = text.replace(old, new, 1)
stays.write_text(text)
