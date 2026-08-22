# Data classification

| Class | Examples | Handling baseline |
| --- | --- | --- |
| Public | published listing description, public resource attributes, visible traveller-to-listing reviews and privacy-reduced author display names | integrity controls, cacheable where appropriate, moderation controls |
| Internal | operational metrics, non-sensitive configuration, moderation workflow metadata, outbox delivery state without private content | authenticated staff/service access |
| Confidential | private profiles, booking metadata, exact non-public trip details, host-to-traveller reviews, booking messages, notification records/read state | least privilege, encryption, retention limits, no default log bodies, participant/owner authorization |
| Highly sensitive | auth tokens, government-ID evidence, payout/bank references, security evidence | strict minimization, isolated access, never log, provider/reference storage preferred |
| Prohibited | raw card PAN/CVV, plaintext passwords, production private keys committed to repo | must not be collected/stored by NomadGrid in ordinary application storage |

Milestone 8 treats booking-message bodies as confidential user communication. Message text is stored only in the booking-message record and is not copied into outbox payloads, notification bodies, audit metadata or structured application logs. In-app notifications use generic event summaries and safe resource identifiers.

Public listing reviews expose a privacy-reduced author display projection. Host-to-traveller reviews are not public in Milestone 8. Moderator visibility changes do not rewrite the original review content.

Classification is refined per field when concrete domain schemas are introduced.
