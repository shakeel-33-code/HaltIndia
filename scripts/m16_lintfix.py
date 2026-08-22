from pathlib import Path

path = Path("backend/src/nomadgrid/activation/router.py")
value = path.read_text()
value = value.replace(
    '            "AND l.approved_revision=l.verification_revision AND ST_Intersects(p.location::geometry," + envelope + ")"\n',
    '            "AND l.approved_revision=l.verification_revision "\n'
    '            "AND ST_Intersects(p.location::geometry," + envelope + ")"\n',
)
value = value.replace(
    '            "AND s.approved_revision=s.verification_revision AND ST_Intersects(p.location::geometry," + envelope + ")"\n',
    '            "AND s.approved_revision=s.verification_revision "\n'
    '            "AND ST_Intersects(p.location::geometry," + envelope + ")"\n',
)
path.write_text(value)
